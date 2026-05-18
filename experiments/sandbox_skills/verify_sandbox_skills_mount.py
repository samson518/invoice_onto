"""
验证2（正稿）：使用修改后的沙箱镜像验证 Skills 挂载

修改内容：
  1. entrypoint.sh — 添加第二个 rclone mount（挂载 skills/ 前缀到 /sandbox_skills）
  2. entrypoint.sh — bwrap 添加 --ro-bind /sandbox_skills /skills
  3. handlers.py — _ALLOWED_PREFIXES 加上 /skills

验证项：
  A. 容器正常启动（双 rclone mount 都就绪）
  B. /workspace 读写正常
  C. /skills 只读访问正常（ls、read）
  D. 通过 sandbox-agent API 访问 /skills 路径正常
  E. /skills 路径只读（写入应失败）
  F. SkillsMiddleware 原生兼容性（backend.ls / backend.download_files）
"""

import asyncio
import sys

sys.path.insert(0, "src")

from config import minio_config, sandbox_config


async def create_sandbox():
    from agent.sandbox.docker_client import SandboxDockerClient
    from agent.sandbox.sts import issue_sts_credentials

    print("  创建沙箱容器（使用修改后的镜像）...")
    docker_client = SandboxDockerClient(
        image=sandbox_config.docker_image,
        workspace_dir=sandbox_config.workspace_dir,
        timeout_seconds=300,
        infra_network=sandbox_config.infra_network,
    )

    sts_creds = issue_sts_credentials(
        endpoint=minio_config.endpoint,
        access_key=minio_config.access_key,
        secret_key=minio_config.secret_key,
        bucket=minio_config.bucket,
        user_id="skills-verify",
    )

    secret = docker_client.generate_secret()
    network_name = docker_client.create_isolated_network("skills-verify")

    container_s3_config = {
        "endpoint": getattr(minio_config, "internal_endpoint", minio_config.endpoint),
        "bucket": minio_config.bucket,
        "provider": "Minio",
    }

    info = docker_client.create_sandbox_container(
        thread_id="skills-verify-001",
        user_id="skills-verify",
        secret=secret,
        sts_credentials=sts_creds,
        s3_config=container_s3_config,
        network_name=network_name,
    )

    print(f"  容器: {info.container_id[:12]}, 地址: {info.addr}")
    return docker_client, info, secret, network_name


async def wait_for_sandbox(addr, secret, max_wait=20):
    """等待 sandbox-agent 就绪"""
    import httpx
    base_url = f"http://{addr}" if ":" in addr else f"http://{addr}:8080"
    headers = {"Authorization": f"Bearer {secret}"}

    async with httpx.AsyncClient(timeout=5.0) as client:
        for i in range(max_wait):
            try:
                resp = await client.post(f"{base_url}/ls", headers=headers, json={"path": "/workspace"})
                if resp.status_code == 200:
                    print(f"  sandbox-agent 就绪（{i+1}秒）")
                    return True
            except Exception:
                pass
            await asyncio.sleep(1)
    return False


async def test_a_workspace(addr, secret):
    """测试 A: /workspace 读写"""
    import httpx
    base_url = f"http://{addr}" if ":" in addr else f"http://{addr}:8080"
    headers = {"Authorization": f"Bearer {secret}", "Content-Type": "application/json"}

    print("\n--- 测试 A: /workspace 读写 ---")
    async with httpx.AsyncClient(timeout=30.0) as client:
        # 写入
        resp = await client.post(f"{base_url}/write", headers=headers,
            json={"file_path": "/workspace/test_a.txt", "content": "workspace OK"})
        assert resp.status_code == 200, f"写入失败: {resp.text}"
        print("  ✅ 写入成功")

        # 读取
        resp = await client.post(f"{base_url}/read", headers=headers,
            json={"file_path": "/workspace/test_a.txt"})
        assert resp.status_code == 200
        assert "workspace OK" in resp.json().get("content", "")
        print("  ✅ 读取成功")
    return True


async def test_b_skills_ls(addr, secret):
    """测试 B: /skills 目录列举"""
    import httpx
    base_url = f"http://{addr}" if ":" in addr else f"http://{addr}:8080"
    headers = {"Authorization": f"Bearer {secret}", "Content-Type": "application/json"}

    print("\n--- 测试 B: /skills 目录列举 ---")
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(f"{base_url}/ls", headers=headers,
            json={"path": "/skills"})
        if resp.status_code != 200:
            print(f"  ❌ 列举失败: {resp.status_code} {resp.text}")
            return False

        data = resp.json()
        entries = data.get("entries", [])
        print(f"  ✅ 列举成功，共 {len(entries)} 个条目:")
        for e in entries:
            # sandbox-agent 返回 {"path": "/skills/hello-skill", "is_dir": true}，无 name 字段
            name = e.get("name", "") or e.get("path", "").rstrip("/").split("/")[-1]
            print(f"    - {name} ({'目录' if e.get('is_dir') else '文件'})")

        # 验证有 hello-skill 和 web-research
        names = [e.get("name", "") or e.get("path", "").rstrip("/").split("/")[-1] for e in entries]
        assert "hello-skill" in names, f"缺少 hello-skill 目录，实际: {names}"
        assert "web-research" in names, f"缺少 web-research 目录，实际: {names}"
        print("  ✅ 包含预期的 Skill 目录")
    return True


async def test_c_skills_read(addr, secret):
    """测试 C: /skills 读取 SKILL.md"""
    import httpx
    base_url = f"http://{addr}" if ":" in addr else f"http://{addr}:8080"
    headers = {"Authorization": f"Bearer {secret}", "Content-Type": "application/json"}

    print("\n--- 测试 C: /skills 读取 SKILL.md ---")
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(f"{base_url}/read", headers=headers,
            json={"file_path": "/skills/hello-skill/SKILL.md"})
        if resp.status_code != 200:
            print(f"  ❌ 读取失败: {resp.status_code} {resp.text}")
            return False

        content = resp.json().get("content", "")
        assert "hello-skill" in content, f"SKILL.md 内容异常: {content[:100]}"
        print(f"  ✅ 读取成功，内容长度: {len(content)} 字符")
        print(f"  内容前100字: {content[:100]}...")
    return True


async def test_d_skills_readonly(addr, secret):
    """测试 D: /skills 应该只读"""
    import httpx
    base_url = f"http://{addr}" if ":" in addr else f"http://{addr}:8080"
    headers = {"Authorization": f"Bearer {secret}", "Content-Type": "application/json"}

    print("\n--- 测试 D: /skills 只读验证 ---")
    async with httpx.AsyncClient(timeout=10.0) as client:
        # 尝试写入（应该失败 — rclone --vfs-read-only）
        resp = await client.post(f"{base_url}/write", headers=headers,
            json={"file_path": "/skills/test_write.txt", "content": "should fail"})
        if resp.status_code != 200:
            print(f"  ✅ 写入被拒绝（只读挂载生效）: {resp.status_code}")
            return True
        else:
            print(f"  ⚠️ 写入成功（可能不是只读挂载），需要注意")
            return False


async def test_e_skills_script_execute(addr, secret):
    """测试 E: 执行 /skills 中的脚本"""
    import httpx
    base_url = f"http://{addr}" if ":" in addr else f"http://{addr}:8080"
    headers = {"Authorization": f"Bearer {secret}", "Content-Type": "application/json"}

    print("\n--- 测试 E: 执行 Skills 脚本 ---")
    async with httpx.AsyncClient(timeout=30.0) as client:
        # 尝试直接执行 /skills 下的脚本
        resp = await client.post(f"{base_url}/execute", headers=headers,
            json={"command": "python3 /skills/hello-skill/hello.py"})
        data = resp.json()
        output = data.get("output", "")
        exit_code = data.get("exit_code")

        if exit_code == 0 and "Hello" in output:
            print(f"  ✅ 脚本执行成功")
            print(f"  输出: {output.strip()}")
            return True
        else:
            print(f"  ⚠️ 脚本执行结果: exit={exit_code}")
            print(f"  输出: {output}")
            # 如果因为只读不能执行，需要 copy 到 /workspace
            print("  尝试复制到 /workspace 后执行...")
            # 读取脚本内容
            resp2 = await client.post(f"{base_url}/read", headers=headers,
                json={"file_path": "/skills/hello-skill/hello.py"})
            if resp2.status_code == 200:
                script = resp2.json().get("content", "")
                # 写入 /workspace
                await client.post(f"{base_url}/write", headers=headers,
                    json={"file_path": "/workspace/hello_skill.py", "content": script})
                # 执行
                resp3 = await client.post(f"{base_url}/execute", headers=headers,
                    json={"command": "cd /workspace && python3 hello_skill.py"})
                data3 = resp3.json()
                if data3.get("exit_code") == 0:
                    print(f"  ✅ 复制后执行成功: {data3.get('output', '').strip()}")
                    return True
            print("  ❌ 脚本执行失败")
            return False


async def test_f_download_files(addr, secret):
    """测试 F: backend.download_files 兼容性（SkillsMiddleware 依赖此接口）"""
    import httpx
    base_url = f"http://{addr}" if ":" in addr else f"http://{addr}:8080"
    headers = {"Authorization": f"Bearer {secret}"}

    print("\n--- 测试 F: download_files 兼容性 ---")
    async with httpx.AsyncClient(timeout=30.0) as client:
        # 模拟 SkillsMiddleware 的 download_files 调用
        paths = [
            "/skills/hello-skill/SKILL.md",
            "/skills/web-research/SKILL.md",
            "/skills/not-exist/SKILL.md",
        ]

        results = []
        for p in paths:
            resp = await client.get(f"{base_url}/download-file",
                params={"path": p}, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                import base64
                content = base64.b64decode(data["content_b64"]).decode("utf-8") if data.get("content_b64") else None
                results.append({"path": p, "ok": content is not None, "len": len(content) if content else 0})
            else:
                results.append({"path": p, "ok": False, "error": resp.status_code})

        for r in results:
            status = "✅" if r["ok"] else "❌"
            detail = f"长度={r['len']}" if r["ok"] else f"错误={r.get('error')}"
            print(f"  {status} {r['path']}: {detail}")

        ok_count = sum(1 for r in results if r["ok"])
        print(f"  成功 {ok_count}/{len(paths)}")
        return ok_count >= 2


async def main():
    print("=" * 60)
    print("  验证2：沙箱 Skills 挂载（使用修改后的镜像）")
    print("=" * 60)

    docker_client = None
    info = None
    network_name = ""

    try:
        docker_client, info, secret, network_name = await create_sandbox()

        # 等待 sandbox-agent 就绪
        print("  等待容器启动...")
        await asyncio.sleep(8)
        ready = await wait_for_sandbox(info.addr, secret)
        if not ready:
            print("  ❌ sandbox-agent 未就绪，终止测试")
            return

        results = {}

        # 测试 A-F
        results["A"] = await test_a_workspace(info.addr, secret)
        results["B"] = await test_b_skills_ls(info.addr, secret)
        results["C"] = await test_c_skills_read(info.addr, secret)
        results["D"] = await test_d_skills_readonly(info.addr, secret)
        results["E"] = await test_e_skills_script_execute(info.addr, secret)
        results["F"] = await test_f_download_files(info.addr, secret)

        # 汇总
        print("\n" + "=" * 60)
        print("  验证结果汇总")
        print("=" * 60)
        all_pass = True
        for name, ok in results.items():
            status = "✅ PASS" if ok else "❌ FAIL"
            print(f"  测试 {name}: {status}")
            if not ok:
                all_pass = False

        if all_pass:
            print("\n  🎉 全部通过！Skills 挂载方案完全可行！")
        else:
            print("\n  部分测试未通过，见上方详情")

    except Exception as e:
        print(f"\n  ❌ 出错: {e}")
        import traceback
        traceback.print_exc()

    finally:
        if docker_client and info:
            print("\n--- 清理容器 ---")
            try:
                docker_client.flush_and_destroy(info.container_id, info.addr, info.secret)
                docker_client.remove_network(network_name)
                print("  清理完成")
            except Exception as e:
                print(f"  清理失败: {e}")


if __name__ == "__main__":
    asyncio.run(main())
