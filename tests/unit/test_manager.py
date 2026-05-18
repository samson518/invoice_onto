import pytest

from agent.sandbox.manager import SandboxManager
from agent.sandbox.models import ContainerInfo


class FakeDB:
    def __init__(self):
        self._data: dict[str, ContainerInfo] = {}

    async def get_active(self, thread_id: str) -> ContainerInfo | None:
        info = self._data.get(thread_id)
        if info and info.status == "active":
            return info
        return None

    async def insert(self, info: ContainerInfo) -> None:
        self._data[info.thread_id] = info

    async def mark_destroyed(self, thread_id: str) -> None:
        if thread_id in self._data:
            self._data[thread_id].status = "destroyed"

    async def get_all_active(self) -> list[ContainerInfo]:
        return [v for v in self._data.values() if v.status == "active"]


class FakeDockerClient:
    def __init__(self, alive=True):
        self._alive = alive
        self._created = []
        self._destroyed = []
        self._networks = []

    def generate_secret(self) -> str:
        return "fake-secret-123"

    def create_isolated_network(self, thread_id: str) -> str:
        name = f"net-{thread_id[:8]}"
        self._networks.append(name)
        return name

    def create_sandbox_container(self, **kwargs) -> ContainerInfo:
        info = ContainerInfo(
            container_id="container-" + kwargs["thread_id"][:8],
            addr="172.17.0.100",
            secret=kwargs["secret"],
            thread_id=kwargs["thread_id"],
            user_id=kwargs["user_id"],
            network_id=kwargs.get("network_name", ""),
        )
        self._created.append(info)
        return info

    def get_container_status(self, container_id: str) -> str:
        return "running" if self._alive else "exited"

    def flush_and_destroy(self, container_id, addr, secret):
        self._destroyed.append(container_id)

    def remove_network(self, network_name: str):
        if network_name in self._networks:
            self._networks.remove(network_name)


def _fake_sts(*args, **kwargs):
    return {
        "access_key_id": "fake-ak",
        "secret_access_key": "fake-sk",
        "session_token": "fake-token",
    }


async def _noop_wait(self, *args, **kwargs):
    pass


class TestSandboxManager:
    @pytest.fixture
    def make_manager(self):
        def _make(alive=True):
            db = FakeDB()
            docker = FakeDockerClient(alive=alive)
            s3_config = {
                "endpoint": "http://localhost:9000",
                "access_key": "ak",
                "secret_key": "sk",
                "bucket": "test-bucket",
            }
            mgr = SandboxManager(docker_client=docker, db=db, s3_config=s3_config)
            return mgr, db, docker
        return _make

    @pytest.mark.asyncio
    async def test_create_new_sandbox(self, make_manager, monkeypatch):
        mgr, db, docker = make_manager()
        monkeypatch.setattr("agent.sandbox.manager.issue_sts_credentials", _fake_sts)
        monkeypatch.setattr(mgr, "_wait_ready", _noop_wait)

        backend = await mgr.get_or_create("thread-001", "user-a")

        assert backend is not None
        assert "thread-001" in mgr._backends
        assert await db.get_active("thread-001") is not None
        assert len(docker._created) == 1

    @pytest.mark.asyncio
    async def test_reuse_existing_sandbox(self, make_manager, monkeypatch):
        mgr, db, docker = make_manager(alive=True)
        monkeypatch.setattr("agent.sandbox.manager.issue_sts_credentials", _fake_sts)
        monkeypatch.setattr(mgr, "_wait_ready", _noop_wait)

        backend1 = await mgr.get_or_create("thread-001", "user-a")
        backend2 = await mgr.get_or_create("thread-001", "user-a")

        assert backend1 is backend2
        assert len(docker._created) == 1

    @pytest.mark.asyncio
    async def test_recreate_dead_container(self, make_manager, monkeypatch):
        mgr, db, docker = make_manager()

        info = ContainerInfo(
            container_id="old-container",
            addr="172.17.0.50",
            secret="old-secret",
            thread_id="thread-001",
            user_id="user-a",
            status="active",
        )
        await db.insert(info)
        docker._alive = False

        monkeypatch.setattr("agent.sandbox.manager.issue_sts_credentials", _fake_sts)
        monkeypatch.setattr(mgr, "_wait_ready", _noop_wait)
        backend = await mgr.get_or_create("thread-001", "user-a")

        assert backend is not None
        assert len(docker._created) == 1

    @pytest.mark.asyncio
    async def test_destroy_sandbox(self, make_manager, monkeypatch):
        mgr, db, docker = make_manager()
        monkeypatch.setattr("agent.sandbox.manager.issue_sts_credentials", _fake_sts)
        monkeypatch.setattr(mgr, "_wait_ready", _noop_wait)

        await mgr.get_or_create("thread-001", "user-a")
        assert await db.get_active("thread-001") is not None

        await mgr.destroy("thread-001")
        assert await db.get_active("thread-001") is None
        assert "thread-001" not in mgr._backends
        assert len(docker._destroyed) == 1

    @pytest.mark.asyncio
    async def test_gc_idle_containers(self, make_manager, monkeypatch):
        mgr, db, docker = make_manager(alive=False)
        info = ContainerInfo(
            container_id="idle-container",
            addr="172.17.0.99",
            secret="secret",
            thread_id="thread-idle",
            status="active",
        )
        await db.insert(info)

        count = await mgr.gc_idle_containers()
        assert count == 1
        assert await db.get_active("thread-idle") is None

    @pytest.mark.asyncio
    async def test_recover_on_startup(self, make_manager):
        mgr, db, docker = make_manager(alive=True)
        info = ContainerInfo(
            container_id="recovered-container",
            addr="172.17.0.80",
            secret="recovered-secret",
            thread_id="thread-recover",
            status="active",
        )
        await db.insert(info)

        await mgr.recover_on_startup()
        assert "thread-recover" in mgr._backends

    @pytest.mark.asyncio
    async def test_recover_dead_marked_destroyed(self, make_manager):
        mgr, db, docker = make_manager(alive=False)
        info = ContainerInfo(
            container_id="dead-container",
            addr="172.17.0.81",
            secret="dead-secret",
            thread_id="thread-dead",
            status="active",
        )
        await db.insert(info)

        await mgr.recover_on_startup()
        assert "thread-dead" not in mgr._backends
        assert await db.get_active("thread-dead") is None
