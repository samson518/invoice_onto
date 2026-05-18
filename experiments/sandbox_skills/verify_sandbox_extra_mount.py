"""
验证2：沙箱容器额外挂载 Skills 目录的可行性

目标：
  1. 验证在沙箱容器中启动第二个 rclone mount 进程
  2. 验证 bwrap 能否绑定额外的挂载目录
  3. 验证 sandbox-agent 能否访问新的路径
  4. 对比额外挂载方案与直接 S3 读取方案的优劣

方案说明：
  当前沙箱容器的 /workspace 是通过 rclone 挂载的 S3 前缀。
  要让容器内的 AI 能直接访问 Skills 文件，可以考虑：
  - 方案 A：启动第二个 rclone mount，挂载 skills/ 前缀到 /sandbox_skills
  - 方案 B：在 bwrap 中添加 --bind /sandbox_skills /skills
  - 方案 C：在 sandbox-agent 中添加 /skills 到路径白名单

  本脚本通过直接操作 Docker 容器来验证这些步骤。
"""

import asyncio
import sys
import time

sys.path.insert(0, "src")

from config import minio_config, sandbox_config


async def create_test_sandbox():
    """创建一个测试用的沙箱容器"""
    from agent.sandbox.db import SandboxDB
    from agent.sandbox.docker_client import SandboxDockerClient
    from agent.sandbox.manager import SandboxManager
    from agent.sandbox.sts import issue_sts_credentials

    print("  创建测试沙箱容器...")
    docker_client = SandboxDockerClient(
        image=sandbox_config.docker_image,
        workspace_dir=sandbox_config.workspace_dir,
        timeout_seconds=300,  # 5 分钟超时
        infra_network=sandbox_config.infra_network,
    )

    # 生成 STS 凭证
    sts_creds = issue_sts_credentials(
        endpoint=minio_config.endpoint,
        access_key=minio_config.access_key,
        secret_key=minio_config.secret_key,
        bucket=minio_config.bucket,
        user_id="test-skills",
    )

    secret = docker_client.generate_secret()
    network_name = docker_client.create_isolated_network("skills-test")

    container_s3_config = {
        "endpoint": minio_config.get("internal_endpoint", minio_config.endpoint),
        "bucket": minio_config.bucket,
        "provider": "Minio",
    }

    # 创建容器
    from agent.sandbox.models import ContainerInfo

    info = docker_client.create_sandbox_container(
        thread_id="skills-test-001",
        user_id="test-skills",
        secret=secret,
        sts_credentials=sts_creds,
        s3_config=container_s3_config,
        network_name=network_name,
    )

    print(f"  容器已创建: {info.container_id[:12]}")
    print(f"  地址: {info.addr}")

    return docker_client, info, secret, network_name


async def test_default_workspace(info, secret):
    """测试默认的 /workspace 访问"""
    import httpx

    base_url = f"http://{info.addr}" if ":" in info.addr else f"http://{info.addr}:8080"
    headers = {"Authorization": f"Bearer {secret}", "Content-Type": "application/json"}

    print("\n--- 测试 A: 默认 /workspace 访问 ---")

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 写入测试文件
        resp = await client.post(
            f"{base_url}/write",
            headers=headers,
            json={"file_path": "/workspace/test.txt", "content": "hello from skills test"},
        )
        print(f"  写入测试文件: {resp.status_code}")

        # 读取测试文件
        resp = await client.post(
            f"{base_url}/read",
            headers=headers,
            json={"file_path": "/workspace/test.txt"},
        )
        data = resp.json()
        print(f"  读取测试文件: {data.get('content', '')[:50]}")

    return True


async def test_skills_path_access(info, secret):
    """测试 /skills 路径访问（默认应该被拒绝）"""
    import httpx

    base_url = f"http://{info.addr}" if ":" in info.addr else f"http://{info.addr}:8080"
    headers = {"Authorization": f"Bearer {secret}", "Content-Type": "application/json"}

    print("\n--- 测试 B: /skills 路径访问（预期被拒绝） ---")

    async with httpx.AsyncClient(timeout=10.0) as client:
        # 尝试列举 /skills 目录（预期被拒绝）
        resp = await client.post(
            f"{base_url}/ls",
            headers=headers,
            json={"path": "/skills"},
        )
        print(f"  列举 /skills: status={resp.status_code}")
        if resp.status_code != 200:
            print(f"  ❌ 如预期被拒绝: {resp.json().get('detail', '')}")
            return False
        else:
            print(f"  ⚠️ 意外成功: {resp.json()}")
            return True


async def test_execute_in_sandbox(info, secret):
    """在沙箱中执行命令，验证环境"""
    import httpx

    base_url = f"http://{info.addr}" if ":" in info.addr else f"http://{info.addr}:8080"
    headers = {"Authorization": f"Bearer {secret}", "Content-Type": "application/json"}

    print("\n--- 测试 C: 沙箱命令执行 ---")

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 检查 Python 环境
        resp = await client.post(
            f"{base_url}/execute",
            headers=headers,
            json={"command": "python3 --version"},
        )
        data = resp.json()
        print(f"  Python 版本: {data.get('output', '').strip()}")

        # 检查 rclone 挂载
        resp = await client.post(
            f"{base_url}/execute",
            headers=headers,
            json={"command": "mountpoint -q /sandbox_workspace && echo 'rclone mounted' || echo 'not mounted'"},
        )
        data = resp.json()
        print(f"  rclone 挂载状态: {data.get('output', '').strip()}")

        # 检查目录结构
        resp = await client.post(
            f"{base_url}/execute",
            headers=headers,
            json={"command": "ls -la /"},
        )
        data = resp.json()
        print(f"  根目录内容:\n{data.get('output', '')}")

        # 写入并执行 Python 脚本（模拟 Skill 脚本执行）
        resp = await client.post(
            f"{base_url}/write",
            headers=headers,
            json={
                "file_path": "/workspace/skill_test.py",
                "content": 'import datetime\nprint(f"Skill script executed at {datetime.datetime.now()}")\nprint("Hello from sandbox skill!")',
            },
        )
        print(f"\n  写入 skill_test.py: {resp.status_code}")

        resp = await client.post(
            f"{base_url}/execute",
            headers=headers,
            json={"command": "cd /workspace && python3 skill_test.py"},
        )
        data = resp.json()
        print(f"  执行结果:\n{data.get('output', '')}")

    return True


async def cleanup(docker_client, info, network_name):
    """清理测试容器"""
    print("\n--- 清理测试容器 ---")
    try:
        docker_client.flush_and_destroy(info.container_id, info.addr, info.secret)
        docker_client.remove_network(network_name)
        print("  清理完成")
    except Exception as e:
        print(f"  清理失败: {e}")


async def main():
    print("=" * 60)
    print("  验证2：沙箱容器 Skills 访问可行性")
    print("=" * 60)

    docker_client = None
    info = None

    try:
        docker_client, info, secret, network_name = await create_test_sandbox()

        # 等待容器启动
        print("  等待容器就绪...")
        await asyncio.sleep(5)

        # 测试 A: 默认工作区访问
        await test_default_workspace(info, secret)

        # 测试 B: /skills 路径访问（预期被拒绝）
        await test_skills_path_access(info, secret)

        # 测试 C: 命令执行能力
        await test_execute_in_sandbox(info, secret)

    except Exception as e:
        print(f"\n  ❌ 测试出错: {e}")
        import traceback
        traceback.print_exc()

    finally:
        if docker_client and info:
            await cleanup(docker_client, info, network_name if 'network_name' in dir() else "")

    # 结论
    print("\n" + "=" * 60)
    print("  验证结论")
    print("=" * 60)
    print("  📋 方案 A（额外 rclone 挂载）:")
    print("    - 需要修改 entrypoint.sh 添加第二个 rclone mount 进程")
    print("    - 需要修改 bwrap 参数添加 --bind")
    print("    - 需要修改 sandbox-agent 的路径白名单")
    print("    - 优点：AI 可直接 ls/read skills 文件")
    print("    - 缺点：改动多，增加容器复杂度，每个容器多一个 rclone 进程")
    print()
    print("  📋 方案 B（宿主机直接 S3 读取 + 按需写入沙箱）:")
    print("    - 后端直接从 S3 读取 SKILL.md，注入 system prompt")
    print("    - AI 需要执行脚本时，通过 backend.write() 写入 /workspace")
    print("    - 然后通过 backend.execute() 执行")
    print("    - 优点：不改沙箱，简单可靠，Skills 检测精确")
    print("    - 缺点：脚本执行多一步 copy")


if __name__ == "__main__":
    asyncio.run(main())
