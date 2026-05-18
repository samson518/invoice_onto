import asyncio
import logging
import time as _time
from typing import Protocol

import httpx

from agent.sandbox.backend import DockerSandboxBackend
from agent.sandbox.docker_client import SandboxDockerClient
from agent.sandbox.exceptions import SandboxError
from agent.sandbox.models import ContainerInfo
from agent.sandbox.sts import issue_sts_credentials

logger = logging.getLogger(__name__)

_WAIT_READY_MAX = 90.0


class MappingDB(Protocol):
    async def get_active(self, thread_id: str) -> ContainerInfo | None: ...
    async def insert(self, info: ContainerInfo) -> None: ...
    async def mark_destroyed(self, thread_id: str) -> None: ...
    async def get_all_active(self) -> list[ContainerInfo]: ...


class SandboxManager:
    def __init__(
        self,
        docker_client: SandboxDockerClient,
        db: MappingDB,
        s3_config: dict,
    ):
        self._docker = docker_client
        self._db = db
        self._s3_config = s3_config
        self._backends: dict[str, DockerSandboxBackend] = {}
        self._create_locks: dict[str, asyncio.Lock] = {}

    def _get_lock(self, thread_id: str) -> asyncio.Lock:
        """获取每个 thread_id 的创建锁，防止并发创建重复容器。"""
        if thread_id not in self._create_locks:
            self._create_locks[thread_id] = asyncio.Lock()
        return self._create_locks[thread_id]

    async def get_or_create(
        self, thread_id: str, user_id: str = "default"
    ) -> DockerSandboxBackend:
        if thread_id in self._backends:
            return self._backends[thread_id]

        existing = await self._db.get_active(thread_id)
        if existing:
            status = self._docker.get_container_status(existing.container_id)
            if status == "running":
                backend = DockerSandboxBackend(
                    addr=existing.addr,
                    secret=existing.secret,
                    sandbox_id=f"docker-{existing.container_id[:12]}",
                )
                self._backends[thread_id] = backend
                logger.info("reused existing sandbox for thread=%s", thread_id)
                return backend
            else:
                await self.destroy(thread_id)
                logger.info(
                    "sandbox for thread=%s is %s, destroyed old and will recreate",
                    thread_id,
                    status,
                )

        # 加锁防止同一 thread_id 并发创建多个容器
        async with self._get_lock(thread_id):
            # double-check：拿到锁后再查一次
            if thread_id in self._backends:
                return self._backends[thread_id]
            return await self._create_new(thread_id, user_id)

    async def _create_new(self, thread_id: str, user_id: str) -> DockerSandboxBackend:
        sts_creds = issue_sts_credentials(
            endpoint=self._s3_config["endpoint"],
            access_key=self._s3_config["access_key"],
            secret_key=self._s3_config["secret_key"],
            bucket=self._s3_config["bucket"],
            user_id=user_id,
        )
        secret = self._docker.generate_secret()
        network_name = self._docker.create_isolated_network(thread_id)

        container_s3_config = {
            **self._s3_config,
            "endpoint": self._s3_config.get("internal_endpoint", self._s3_config["endpoint"]),
        }

        info = self._docker.create_sandbox_container(
            thread_id=thread_id,
            user_id=user_id,
            secret=secret,
            sts_credentials=sts_creds,
            s3_config=container_s3_config,
            network_name=network_name,
        )
        info.network_id = network_name

        try:
            await self._db.insert(info)
        except Exception as e:
            # DB 写入失败 → 清理已创建的容器，避免孤儿容器泄漏
            logger.error("db insert failed for thread=%s, cleaning up container: %s", thread_id, e)
            self._docker.flush_and_destroy(info.container_id, info.addr, secret)
            if network_name:
                self._docker.remove_network(network_name)
            raise SandboxError(f"Failed to record sandbox for thread={thread_id}") from e

        backend = DockerSandboxBackend(
            addr=info.addr,
            secret=secret,
            sandbox_id=f"docker-{info.container_id[:12]}",
        )

        # 等待 sandbox-agent 就绪；超时则清理并抛异常
        await self._wait_ready(info.addr, secret)

        self._backends[thread_id] = backend
        logger.info(
            "created new sandbox for thread=%s, container=%s",
            thread_id,
            info.container_id[:12],
        )
        return backend

    async def _wait_ready(self, addr: str, secret: str, max_wait: float = _WAIT_READY_MAX) -> None:
        """等待 sandbox-agent HTTP 服务就绪。

        Args:
            max_wait: 总等待时间上限（秒）。
                实际最长等待 ≈ max_wait + 单次 HTTP 超时（3s）。
                超时后抛出 SandboxError，调用方应做容器清理。

        Raises:
            SandboxError: 超时未就绪时抛出。
        """
        base_url = f"http://{addr}" if ":" in addr else f"http://{addr}:8080"
        headers = {"Authorization": f"Bearer {secret}"}
        deadline = _time.monotonic() + max_wait

        async with httpx.AsyncClient(timeout=3.0) as client:
            while _time.monotonic() < deadline:
                try:
                    resp = await client.get(f"{base_url}/health", headers=headers)
                    if resp.status_code == 200:
                        logger.info("sandbox-agent ready at %s", addr)
                        return
                except Exception:
                    pass
                await asyncio.sleep(1)

        raise SandboxError(f"sandbox-agent not ready after {max_wait:.0f}s at {addr}")

    async def destroy(self, thread_id: str) -> None:
        existing = await self._db.get_active(thread_id)
        if not existing:
            return

        backend = self._backends.pop(thread_id, None)
        if backend is not None:
            backend.close()

        self._docker.flush_and_destroy(
            existing.container_id, existing.addr, existing.secret
        )
        if existing.network_id:
            self._docker.remove_network(existing.network_id)
        await self._db.mark_destroyed(thread_id)
        logger.info("destroyed sandbox for thread=%s", thread_id)

    async def gc_idle_containers(self) -> int:
        count = 0
        for info in await self._db.get_all_active():
            status = self._docker.get_container_status(info.container_id)
            if status != "running":
                await self.destroy(info.thread_id)
                count += 1
        return count

    async def recover_on_startup(self) -> None:
        for info in await self._db.get_all_active():
            status = self._docker.get_container_status(info.container_id)
            if status == "running":
                backend = DockerSandboxBackend(
                    addr=info.addr,
                    secret=info.secret,
                    sandbox_id=f"docker-{info.container_id[:12]}",
                )
                self._backends[info.thread_id] = backend
                logger.info(
                    "recovered sandbox thread=%s container=%s",
                    info.thread_id,
                    info.container_id[:12],
                )
            else:
                # 容器已不在运行，清理残留的 Docker 资源（容器 + 网络）
                self._docker.flush_and_destroy(
                    info.container_id, info.addr, info.secret
                )
                if info.network_id:
                    self._docker.remove_network(info.network_id)
                await self._db.mark_destroyed(info.thread_id)
                logger.info(
                    "sandbox thread=%s container gone, cleaned up docker resources",
                    info.thread_id,
                )
