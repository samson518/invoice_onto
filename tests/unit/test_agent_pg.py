"""
agent.py 端点的集成测试，使用真实 PostgreSQL 后端。
测试前需确保：
- PostgreSQL 运行在 DATABASE_URL 指定的地址
- 依赖已安装（psycopg, psycopg-pool, langgraph-checkpoint-postgres）
"""

import pytest
from httpx import ASGITransport, AsyncClient
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from agent.agent import agent_router, init_agent
from agent.session_repo import SessionRepository


@pytest.fixture
async def app(pool):
    """构建使用真实 PG 后端的 FastAPI 子应用。"""
    from fastapi import FastAPI

    cp = AsyncPostgresSaver(conn=pool)
    await cp.setup()

    repo = SessionRepository(pool)
    await repo.setup()
    await repo.create(title="默认会话")  # 初始化默认会话

    init_agent(cp=cp, sr=repo)

    _app = FastAPI()
    _app.include_router(agent_router)
    yield _app


@pytest.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def _create_session(client: AsyncClient, title="测试会话"):
    resp = await client.post("/agent/sessions", json={"title": title})
    assert resp.status_code == 200
    return resp.json()


class TestAgentSessions:
    async def test_list_sessions(self, client, app):
        resp = await client.get("/agent/sessions")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) >= 1  # 默认会话

    async def test_create_session(self, client, app):
        session = await _create_session(client, "新会话")
        assert session["title"] == "新会话"
        assert session["id"]

    async def test_delete_session(self, client, app):
        session = await _create_session(client, "待删除")
        sid = session["id"]
        resp = await client.delete(f"/agent/sessions/{sid}")
        assert resp.status_code == 200

        resp = await client.get("/agent/sessions")
        ids = [s["id"] for s in resp.json()]
        assert sid not in ids

    async def test_delete_nonexistent_session(self, client, app):
        resp = await client.delete("/agent/sessions/nonexistent-id")
        assert resp.status_code == 404

    async def test_get_session_messages_empty(self, client, app):
        session = await _create_session(client, "空消息")
        resp = await client.get(f"/agent/sessions/{session['id']}/messages")
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_clear(self, client, app):
        resp = await client.post("/agent/clear", json={"thread_id": "some-id"})
        assert resp.status_code == 200
