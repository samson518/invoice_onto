import pytest

from agent.sandbox.db import SandboxMappingDB
from agent.sandbox.models import ContainerInfo


@pytest.fixture
def db(pool):
    return SandboxMappingDB(pool)


def _make_info(thread_id="thread-1", user_id="user-1", **kwargs) -> ContainerInfo:
    return ContainerInfo(
        container_id=kwargs.get("container_id", "cid-001"),
        addr=kwargs.get("addr", "http://localhost:8080"),
        secret=kwargs.get("secret", "secret-123"),
        thread_id=thread_id,
        user_id=user_id,
        network_id=kwargs.get("network_id", ""),
        status=kwargs.get("status", "active"),
    )


class TestSandboxMappingDB:
    """SandboxMappingDB 异步版（psycopg3）的 TDD 测试用例。"""

    async def test_insert_and_get_active(self, db, clean_sandbox_mappings):
        info = _make_info(thread_id="t1")
        await db.insert(info)
        result = await db.get_active("t1")
        assert result is not None
        assert result.thread_id == "t1"
        assert result.container_id == "cid-001"
        assert result.status == "active"

    async def test_get_active_none_when_empty(self, db, clean_sandbox_mappings):
        result = await db.get_active("nonexistent")
        assert result is None

    async def test_get_active_excludes_destroyed(self, db, clean_sandbox_mappings):
        info = _make_info(thread_id="t2")
        await db.insert(info)
        await db.mark_destroyed("t2")
        result = await db.get_active("t2")
        assert result is None

    async def test_mark_destroyed(self, db, clean_sandbox_mappings):
        info = _make_info(thread_id="t3")
        await db.insert(info)
        await db.mark_destroyed("t3")
        # 验证状态已变更
        result = await db.get_active("t3")
        assert result is None

    async def test_get_all_active(self, db, clean_sandbox_mappings):
        await db.insert(_make_info(thread_id="t1"))
        await db.insert(_make_info(thread_id="t2"))
        await db.insert(_make_info(thread_id="t3"))
        await db.mark_destroyed("t3")

        active = await db.get_all_active()
        ids = {a.thread_id for a in active}
        assert "t1" in ids
        assert "t2" in ids
        assert "t3" not in ids

    async def test_multiple_inserts_same_thread(self, db, clean_sandbox_mappings):
        """同一 thread 多次插入，get_active 应返回最新的。"""
        await db.insert(_make_info(thread_id="t1", container_id="c1"))
        await db.insert(_make_info(thread_id="t1", container_id="c2"))
        result = await db.get_active("t1")
        assert result is not None
        assert result.container_id == "c2"
