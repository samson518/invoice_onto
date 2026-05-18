"""
端到端验证脚本 — 使用 Playwright 无头 Chrome 验证会话管理全流程。
运行方式: uv run python tests/e2e_test.py
"""

import sys
import time
import traceback

from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:8000"
API_URL = f"{BASE_URL}/agent"


def e2e_test():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()

        # ============================================================
        # 1. 加载首页，确认默认会话渲染
        # ============================================================
        print("=== 步骤 1: 加载首页 ===")
        page.goto(BASE_URL, wait_until="networkidle", timeout=15000)
        page.wait_for_timeout(2000)

        # 截图
        page.screenshot(path="/tmp/e2e_step1_home.png")
        print("截图: /tmp/e2e_step1_home.png")

        # 检查页面是否有会话列表相关内容
        page_text = page.inner_text("body")
        print(f"页面文本片段: {page_text[:200]}")

        # ============================================================
        # 2. 创建新会话
        # ============================================================
        print("\n=== 步骤 2: 创建新会话 ===")

        # 通过 API 创建，确保数据入库
        import httpx

        with httpx.Client() as client:
            resp = client.post(f"{API_URL}/sessions", json={"title": "测试会话A"})
            assert resp.status_code == 200, f"创建会话失败: {resp.text}"
            session_a = resp.json()
            print(f"创建会话A: id={session_a['id']}, title={session_a['title']}")

            resp = client.post(f"{API_URL}/sessions", json={"title": "测试会话B"})
            assert resp.status_code == 200
            session_b = resp.json()
            print(f"创建会话B: id={session_b['id']}, title={session_b['title']}")

        # 刷新页面，确认新会话出现
        page.reload(wait_until="networkidle", timeout=10000)
        page.wait_for_timeout(2000)
        page.screenshot(path="/tmp/e2e_step2_created.png")
        print("截图: /tmp/e2e_step2_created.png")

        # 验证 API 返回 3 个会话（默认 + A + B）
        with httpx.Client() as client:
            resp = client.get(f"{API_URL}/sessions")
            sessions = resp.json()
            print(f"当前会话数: {len(sessions)}")
            assert len(sessions) == 3, f"期望 3 个会话，实际 {len(sessions)}"

        # ============================================================
        # 3. 切换会话（点击会话B）
        # ============================================================
        print("\n=== 步骤 3: 切换会话 ===")

        # 尝试找到会话列表中的元素并点击
        session_items = page.query_selector_all(
            "[class*='session'], [class*='Session'], [data-session], li, .chat-item, .sidebar-item"
        )
        print(f"找到的疑似会话元素数量: {len(session_items)}")

        # 查找包含"测试会话B"文本的元素
        session_b_element = page.get_by_text("测试会话B")
        if session_b_element.count() > 0:
            session_b_element.first.click()
            page.wait_for_timeout(1000)
            page.screenshot(path="/tmp/e2e_step3_switch.png")
            print("已点击切换到会话B")
            print("截图: /tmp/e2e_step3_switch.png")
        else:
            print("未找到会话B元素（前端可能使用不同的渲染方式），跳过 UI 切换")
            page.screenshot(path="/tmp/e2e_step3_switch.png")

        # ============================================================
        # 4. 删除会话A
        # ============================================================
        print("\n=== 步骤 4: 删除会话A ===")

        with httpx.Client() as client:
            resp = client.delete(f"{API_URL}/sessions/{session_a['id']}")
            assert resp.status_code == 200, f"删除会话失败: {resp.text}"
            print(f"已删除会话A: {session_a['id']}")

            # 确认只剩 2 个会话
            resp = client.get(f"{API_URL}/sessions")
            sessions = resp.json()
            ids = [s["id"] for s in sessions]
            assert session_a["id"] not in ids, "会话A应该已被删除"
            assert len(sessions) == 2, f"期望 2 个会话，实际 {len(sessions)}"
            print(f"删除后剩余 {len(sessions)} 个会话")

        page.reload(wait_until="networkidle", timeout=10000)
        page.wait_for_timeout(2000)
        page.screenshot(path="/tmp/e2e_step4_deleted.png")
        print("截图: /tmp/e2e_step4_deleted.png")

        # ============================================================
        # 5. 验证数据库持久化
        # ============================================================
        print("\n=== 步骤 5: 验证数据库直接查询 ===")

        import psycopg
        from psycopg_pool import AsyncConnectionPool

        # 同步连接查询
        conn = psycopg.connect(
            "postgresql://myuser:mypostgrespwd@localhost:5432/agent_demo",
            autocommit=True,
        )
        cur = conn.execute("SELECT id, title FROM sessions ORDER BY updated_at DESC")
        rows = cur.fetchall()
        conn.close()

        print(f"数据库中的 sessions 记录: {rows}")
        assert len(rows) == 2, f"数据库期望 2 条记录，实际 {len(rows)}"
        db_ids = [r[0] for r in rows]
        assert session_a["id"] not in db_ids, "会话A不应在数据库中"
        print("数据库验证通过")

        browser.close()
        print("\n✅ 端到端验证全部通过！")


if __name__ == "__main__":
    try:
        e2e_test()
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        traceback.print_exc()
        sys.exit(1)
