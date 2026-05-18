"""
Agent 侧沙箱管理器验证脚本（bwrap 方案）。
通过 SandboxManager 创建真实容器，从 Agent 侧逐项验证端点，
重点验证 bwrap 带来的路径一致性：tool 写入的文件和 execute 子进程看到的路径完全统一。

用法: PYTHONPATH=src uv run python scripts/test_agent_sandbox.py
"""

import asyncio
import os
import sys
import time

# 屏蔽代理配置，避免 httpx SOCKS 代理报错
for _proxy_key in ("http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
    os.environ.pop(_proxy_key, None)

from psycopg_pool import AsyncConnectionPool

from config import minio_config, sandbox_config
from agent.sandbox.db import SandboxMappingDB
from agent.sandbox.docker_client import SandboxDockerClient
from agent.sandbox.manager import SandboxManager

PASS = 0
FAIL = 0
ISSUES: list[str] = []


def pass_(msg: str):
    global PASS
    PASS += 1
    print(f"  ✅ PASS: {msg}")


def fail(msg: str):
    global FAIL
    FAIL += 1
    ISSUES.append(msg)
    print(f"  ❌ FAIL: {msg}")


async def wait_for_health(addr: str, secret: str, timeout: int = 30):
    import httpx

    base = f"http://{addr}" if ":" in addr else f"http://{addr}:8080"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(connect=3, read=3, write=3, pool=3)) as c:
                r = await c.get(
                    f"{base}/health",
                    headers={"Authorization": f"Bearer {secret}"},
                )
                if r.status_code == 200:
                    return True
        except Exception:
            pass
        await asyncio.sleep(1)
    return False


async def main():
    global PASS, FAIL

    print("=" * 60)
    print("Agent 侧沙箱管理器验证 (bwrap 方案)")
    print("=" * 60)

    # 1. 初始化组件（和 agent.py 一致）
    print("\n初始化 SandboxManager...")
    pool = AsyncConnectionPool(
        "postgresql://myuser:mypostgrespwd@localhost:5432/agent_demo",
        open=False,
        kwargs={"autocommit": True},
    )
    await pool.open()

    db = SandboxMappingDB(pool)
    await db.setup()

    docker_client = SandboxDockerClient(
        image=sandbox_config.docker_image,
        workspace_dir=sandbox_config.workspace_dir,
        timeout_seconds=sandbox_config.timeout_seconds,
        infra_network=sandbox_config.infra_network,
    )
    s3_config = {
        "endpoint": minio_config.endpoint,
        "internal_endpoint": minio_config.internal_endpoint,
        "access_key": minio_config.access_key,
        "secret_key": minio_config.secret_key,
        "bucket": minio_config.bucket,
    }
    manager = SandboxManager(
        docker_client=docker_client,
        db=db,
        s3_config=s3_config,
    )
    print("  SandboxManager 初始化完成")
    print(f"  workspace_dir = {sandbox_config.workspace_dir!r}")

    # 2. 创建沙箱
    thread_id = f"test-{int(time.time())}"
    print(f"\n创建沙箱 (thread={thread_id})...")
    backend = await manager.get_or_create(thread_id, user_id="test-user")
    print(f"  沙箱ID: {backend.id}")

    # 3. 等待服务就绪
    addr = backend._addr
    base = f"http://{addr}" if ":" in addr else f"http://{addr}:8080"
    print(f"  访问地址: {base}")

    print("  等待 HTTP 服务就绪...")
    ready = await wait_for_health(addr, backend._secret)
    if not ready:
        fail("服务未就绪（超时30s）")
        await manager.destroy(thread_id)
        await pool.close()
        sys.exit(1)
    pass_("服务就绪")

    # 4. 辅助函数
    import httpx
    _TO = httpx.Timeout(connect=5, read=15, write=10, pool=5)

    async def post(path: str, data: dict) -> dict:
        async with httpx.AsyncClient(timeout=_TO) as c:
            r = await c.post(
                f"{base}{path}",
                headers={"Authorization": f"Bearer {backend._secret}"},
                json=data,
            )
            return r.json()

    async def get(path: str) -> dict:
        async with httpx.AsyncClient(timeout=_TO) as c:
            r = await c.get(
                f"{base}{path}",
                headers={"Authorization": f"Bearer {backend._secret}"},
            )
            return r.json()

    # ======== 基础功能测试 ========

    print("\n--- 1. Health Check ---")
    resp = await get("/health")
    if resp.get("status") == "ok":
        pass_("/health 正常")
    else:
        fail(f"/health 异常: {resp}")

    print("\n--- 2. Write File ---")
    resp = await post("/write", {"file_path": "hello.txt", "content": "Hello Sandbox!"})
    if "hello.txt" in str(resp):
        pass_("写入 hello.txt 成功")
    else:
        fail(f"写入 hello.txt 失败: {resp}")

    print("\n--- 3. Read File ---")
    resp = await post("/read", {"file_path": "hello.txt"})
    if "Hello Sandbox" in str(resp):
        pass_("读取 hello.txt 成功")
    else:
        fail(f"读取 hello.txt 失败: {resp}")

    print("\n--- 4. Edit File ---")
    resp = await post("/edit", {"file_path": "hello.txt", "old_string": "Hello", "new_string": "Hi"})
    if "count" in str(resp):
        pass_("编辑 hello.txt 成功")
    else:
        fail(f"编辑 hello.txt 失败: {resp}")

    resp = await post("/read", {"file_path": "hello.txt"})
    if "Hi Sandbox" in str(resp):
        pass_("编辑内容验证通过")
    else:
        fail(f"编辑内容验证失败: {resp}")

    print("\n--- 5. List Directory ---")
    resp = await post("/ls", {"path": "/"})
    if "hello.txt" in str(resp):
        pass_("列目录包含 hello.txt")
    else:
        fail(f"列目录未找到 hello.txt: {resp}")

    # 验证 ls 返回路径是绝对路径格式
    entries = resp.get("entries", [])
    paths = [e["path"] for e in entries]
    ws_path = f"/workspace/hello.txt"
    if ws_path in paths or any(p.endswith("/hello.txt") for p in paths):
        pass_("ls 返回路径为绝对路径格式")
    else:
        fail(f"ls 路径格式异常: {paths}")

    print("\n--- 6. Execute Command ---")
    resp = await post("/execute", {"command": "echo test-output && whoami && pwd"})
    output = resp.get("output", "")
    if "test-output" in output and "agent" in output:
        pass_("命令执行成功 (whoami=agent)")
    else:
        fail(f"命令执行失败: {resp}")

    print("\n--- 7. Grep ---")
    resp = await post("/grep", {"pattern": "Sandbox", "path": "/"})
    matches = resp.get("matches", [])
    if any("hello.txt" in m.get("path", "") for m in matches):
        pass_("grep 搜索到 hello.txt")
    else:
        fail(f"grep 未搜到结果: {resp}")

    print("\n--- 8. Glob ---")
    resp = await post("/glob", {"pattern": "*.txt", "path": "/"})
    globs = resp.get("matches", [])
    if any("hello.txt" in m.get("path", "") for m in globs):
        pass_("glob 匹配到 hello.txt")
    else:
        fail(f"glob 未匹配: {resp}")

    print("\n--- 9. Write + Execute Python ---")
    await post("/write", {"file_path": "calc.py", "content": "print(2+3)\n"})
    resp = await post("/execute", {"command": "python3 /workspace/calc.py"})
    if "5" in str(resp):
        pass_("Python 代码执行成功 (2+3=5)")
    else:
        fail(f"Python 代码执行失败: {resp}")

    print("\n--- 10. Auth 验证 ---")
    async with httpx.AsyncClient(timeout=_TO) as c:
        r = await c.post(
            f"{base}/ls",
            headers={"Authorization": "Bearer wrong-secret"},
            json={"path": "/"},
        )
        if r.status_code == 403:
            pass_("错误 Secret 被拒绝 (HTTP 403)")
        else:
            fail(f"错误 Secret 未被拒绝 (HTTP {r.status_code})")

    # ======== bwrap 路径一致性验证（核心） ========

    print("\n--- 11. bwrap 路径一致性 (核心验证) ---")

    # 11a. execute 中 ls /workspace — 应看到通过 API 写入的文件
    resp = await post("/execute", {"command": "ls /workspace"})
    output = resp.get("output", "")
    if "hello.txt" in output:
        pass_("execute ls /workspace 看到 API 写入的 hello.txt")
    else:
        fail(f"execute ls /workspace 未看到 hello.txt: {output[:200]}")

    # 11b. tool 写文件 + execute 绝对路径访问
    await post("/write", {"file_path": "data.csv", "content": "name,age\nAlice,30\nBob,25\n"})
    resp = await post("/execute", {"command": "cat /workspace/data.csv"})
    if "Alice" in resp.get("output", ""):
        pass_("tool 写入 + execute 绝对路径 /workspace/data.csv 访问一致")
    else:
        fail(f"execute 绝对路径访问失败: {resp}")

    # 11c. Python 脚本用绝对路径读文件
    await post("/write", {
        "file_path": "read_csv.py",
        "content": 'import csv\nwith open("/workspace/data.csv") as f:\n    for row in csv.reader(f):\n        print(",".join(row))\n',
    })
    resp = await post("/execute", {"command": "python3 /workspace/read_csv.py"})
    if "Alice,30" in resp.get("output", ""):
        pass_("Python 脚本从 /workspace/data.csv 读取成功")
    else:
        fail(f"Python 脚本读取 /workspace/data.csv 失败: {resp}")

    # 11d. 相对路径执行（cwd 为 /workspace）
    resp = await post("/execute", {"command": "python3 calc.py"})
    if "5" in resp.get("output", ""):
        pass_("相对路径 python3 calc.py 执行成功")
    else:
        fail(f"相对路径执行失败: {resp}")

    # 11e. find 验证
    resp = await post("/execute", {"command": "find /workspace -maxdepth 1 -name '*.csv' -type f"})
    if "data.csv" in resp.get("output", ""):
        pass_("find 定位到 /workspace/data.csv")
    else:
        fail(f"find 未找到 data.csv: {resp}")

    print("\n--- 12. 系统目录隔离验证 ---")

    # 12a. 试图写入系统目录 — _resolve 白名单应拒绝
    resp = await post("/write", {"file_path": "/usr/tmp_test.txt", "content": "hack"})
    if "error" in str(resp).lower() or "denied" in str(resp).lower():
        pass_("写入 /usr/ 被 _resolve 白名单拦截")
    else:
        fail(f"写入 /usr/ 未被拦截: {resp}")

    # 12a2. 试图写入 /home — 白名单应拒绝
    resp = await post("/write", {"file_path": "/home/data/test.txt", "content": "hack"})
    if "error" in str(resp).lower() or "denied" in str(resp).lower():
        pass_("写入 /home/ 被白名单拦截")
    else:
        fail(f"写入 /home/ 未被拦截: {resp}")

    # 12a3. 试图 ls /home — 白名单应拒绝
    async with httpx.AsyncClient(timeout=_TO) as c:
        r = await c.post(
            f"{base}/ls",
            headers={"Authorization": f"Bearer {backend._secret}"},
            json={"path": "/home"},
        )
        if r.status_code == 400 or "denied" in r.text.lower():
            pass_("ls /home 被白名单拦截")
        else:
            fail(f"ls /home 未被拦截: {r.status_code} {r.text[:200]}")

    # 12b. execute 试图修改系统目录 — bwrap 只读挂载应拒绝
    resp = await post("/execute", {"command": "touch /usr/tmp_test.txt 2>&1"})
    if "Read-only" in resp.get("output", "") or "Permission denied" in resp.get("output", ""):
        pass_("execute 写入 /usr 被 bwrap 只读挂载拒绝")
    else:
        exit_code = resp.get("exit_code", 0)
        if exit_code != 0:
            pass_(f"execute 写入 /usr 失败 (exit_code={exit_code})")
        else:
            fail(f"execute 成功写入 /usr: {resp}")

    # 12c. 路径遍历防护
    async with httpx.AsyncClient(timeout=_TO) as c:
        r = await c.post(
            f"{base}/read",
            headers={"Authorization": f"Bearer {backend._secret}"},
            json={"file_path": "../../../etc/passwd"},
        )
        if r.status_code == 400 or "error" in r.text.lower():
            pass_("路径遍历被拦截")
        else:
            fail(f"路径遍历未被拦截: {r.status_code} {r.text[:200]}")

    # ======== Pandas 数据分析测试 ========

    print("\n--- 13. Pandas 数据分析 (端到端) ---")

    # 13a. 生成 CSV 数据文件
    csv_content = "name,department,salary,years\n"
    csv_content += "Alice,Engineering,12000,5\n"
    csv_content += "Bob,Marketing,9000,3\n"
    csv_content += "Carol,Engineering,15000,8\n"
    csv_content += "Dave,Marketing,8500,2\n"
    csv_content += "Eve,Engineering,11000,4\n"
    resp = await post("/write", {"file_path": "employees.csv", "content": csv_content})
    if "error" not in str(resp).lower():
        pass_("写入 employees.csv 成功")
    else:
        fail(f"写入 employees.csv 失败: {resp}")

    # 13b. 生成 pandas 分析脚本
    analysis_code = '''import pandas as pd

df = pd.read_csv("/workspace/employees.csv")
print(f"总人数: {len(df)}")
print(f"平均薪资: {df['salary'].mean():.0f}")
print(f"最高薪资: {df['salary'].max()}")

dept_stats = df.groupby('department').agg(
    count=('name', 'count'),
    avg_salary=('salary', 'mean'),
    total_years=('years', 'sum')
).reset_index()
print("\\n部门统计:")
print(dept_stats.to_string(index=False))

top_earner = df.loc[df['salary'].idxmax()]
print(f"\\n最高薪员工: {top_earner['name']} ({top_earner['salary']})")
'''
    resp = await post("/write", {"file_path": "analysis.py", "content": analysis_code})
    if "error" not in str(resp).lower():
        pass_("写入 analysis.py 成功")
    else:
        fail(f"写入 analysis.py 失败: {resp}")

    # 13c. 执行分析脚本
    resp = await post("/execute", {"command": "python3 /workspace/analysis.py"})
    output = resp.get("output", "")
    exit_code = resp.get("exit_code", -1)

    if exit_code == 0 and "总人数: 5" in output:
        pass_(f"pandas 分析执行成功 (exit_code={exit_code})")
    else:
        fail(f"pandas 分析执行失败: exit={exit_code}, output={output[:300]}")

    if "平均薪资: 11100" in output:
        pass_("薪资计算结果正确 (avg=11100)")
    else:
        fail(f"薪资计算结果异常: {output[:300]}")

    if "Engineering" in output and "Marketing" in output:
        pass_("部门分组统计正确")
    else:
        fail(f"部门分组统计异常: {output[:300]}")

    if "Carol" in output:
        pass_("最高薪员工识别正确 (Carol)")
    else:
        fail(f"最高薪员工识别失败: {output[:300]}")

    # ======== 销毁沙箱 ========
    print("\n--- 销毁沙箱 ---")
    await manager.destroy(thread_id)
    pass_("沙箱已销毁")

    # ======== 汇总 ========
    print("\n" + "=" * 60)
    print(f"测试结果: ✅ {PASS} 通过, ❌ {FAIL} 失败")
    if ISSUES:
        print("失败项:")
        for issue in ISSUES:
            print(f"  - {issue}")
    print("=" * 60)

    await pool.close()
    sys.exit(1 if FAIL > 0 else 0)


if __name__ == "__main__":
    asyncio.run(main())
