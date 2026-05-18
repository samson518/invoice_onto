import pytest

from agent.session_repo import SessionRepository, SessionInfo


@pytest.fixture
def repo(pool):
    return SessionRepository(pool)


class TestSessionRepository:
    """SessionRepository 的 TDD 测试用例。"""

    async def test_create_session(self, repo, clean_sessions):
        session = await repo.create(title="测试会话")
        assert session.id
        assert session.title == "测试会话"
        assert session.created_at
        assert session.updated_at

    async def test_create_default_title(self, repo, clean_sessions):
        session = await repo.create()
        assert session.title == "新会话"

    async def test_list_all_empty(self, repo, clean_sessions):
        sessions = await repo.list_all()
        assert sessions == []

    async def test_list_all_multiple(self, repo, clean_sessions):
        s1 = await repo.create(title="会话1")
        s2 = await repo.create(title="会话2")
        sessions = await repo.list_all()
        ids = {s.id for s in sessions}
        assert s1.id in ids
        assert s2.id in ids

    async def test_get_existing(self, repo, clean_sessions):
        created = await repo.create(title="查找测试")
        found = await repo.get(created.id)
        assert found is not None
        assert found.title == "查找测试"

    async def test_get_nonexistent(self, repo, clean_sessions):
        found = await repo.get("nonexistent-id")
        assert found is None

    async def test_update_title(self, repo, clean_sessions):
        created = await repo.create(title="旧标题")
        await repo.update(created.id, title="新标题")
        updated = await repo.get(created.id)
        assert updated is not None
        assert updated.title == "新标题"

    async def test_update_touches_updated_at(self, repo, clean_sessions):
        created = await repo.create(title="测试")
        original_updated_at = created.updated_at
        await repo.update(created.id, title="更新后")
        updated = await repo.get(created.id)
        assert updated.updated_at >= original_updated_at

    async def test_delete_existing(self, repo, clean_sessions):
        created = await repo.create(title="待删除")
        deleted = await repo.delete(created.id)
        assert deleted is True
        assert await repo.get(created.id) is None

    async def test_delete_nonexistent(self, repo, clean_sessions):
        deleted = await repo.delete("nonexistent-id")
        assert deleted is False

    async def test_setup_creates_table(self, pool):
        repo = SessionRepository(pool)
        await repo.setup()
        async with pool.connection() as conn:
            result = await conn.execute(
                "SELECT to_regclass('sessions')"
            )
            row = await result.fetchone()
            assert row[0] == "sessions"
