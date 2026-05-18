import os

import pytest
from psycopg_pool import AsyncConnectionPool

proxy_keys = ["http_proxy", "https_proxy", "all_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"]
_saved = {}


def pytest_configure(config):
    for key in proxy_keys:
        val = os.environ.pop(key, None)
        if val:
            _saved[key] = val


def pytest_unconfigure(config):
    os.environ.update(_saved)


DB_URI = os.getenv(
    "DATABASE_URL",
    "postgresql://myuser:mypostgrespwd@localhost:5432/agent_demo",
)


@pytest.fixture
async def pool():
    """提供测试用的 AsyncConnectionPool，测试结束后自动关闭。"""
    p = AsyncConnectionPool(DB_URI, open=False, kwargs={"autocommit": True})
    await p.open()
    yield p
    await p.close()


@pytest.fixture
async def clean_sessions(pool):
    """确保 sessions 表存在且在测试前清空，测试后清空。"""
    async with pool.connection() as conn:
        await conn.execute(
            """CREATE TABLE IF NOT EXISTS sessions (
                id          VARCHAR(64) PRIMARY KEY,
                title       VARCHAR(255) NOT NULL DEFAULT '新会话',
                created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )"""
        )
        await conn.execute("DELETE FROM sessions")
    yield
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM sessions")


@pytest.fixture
async def clean_sandbox_mappings(pool):
    """确保 sandbox_mappings 表存在且在测试前清空，测试后清空。"""
    async with pool.connection() as conn:
        await conn.execute(
            """CREATE TABLE IF NOT EXISTS sandbox_mappings (
                id             SERIAL PRIMARY KEY,
                thread_id      VARCHAR(255) NOT NULL,
                user_id        VARCHAR(255) NOT NULL,
                container_id   VARCHAR(255),
                container_addr VARCHAR(255),
                sandbox_secret VARCHAR(255),
                network_id     VARCHAR(255),
                status         VARCHAR(50) NOT NULL DEFAULT 'active',
                created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                destroyed_at   TIMESTAMPTZ
            )"""
        )
        await conn.execute("DELETE FROM sandbox_mappings")
    yield
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM sandbox_mappings")
