import logging
import secrets

import docker
import httpx

from agent.sandbox.models import ContainerInfo

logger = logging.getLogger(__name__)


class SandboxDockerClient:
    def __init__(
        self,
        image: str,
        workspace_dir: str,
        timeout_seconds: int,
        infra_network: str = "",
    ):
        self._image = image
        self._workspace_dir = workspace_dir
        self._timeout_seconds = timeout_seconds
        self._infra_network = infra_network
        self._client = docker.from_env()

    def create_sandbox_container(
        self,
        thread_id: str,
        user_id: str,
        secret: str,
        sts_credentials: dict,
        s3_config: dict,
        network_name: str | None = None,
    ) -> ContainerInfo:
        environment = {
            "SANDBOX_SECRET": secret,
            "SANDBOX_TIMEOUT_SECONDS": str(self._timeout_seconds),
            "SANDBOX_WORKSPACE_DIR": self._workspace_dir,
            "AWS_ACCESS_KEY_ID": sts_credentials["access_key_id"],
            "AWS_SECRET_ACCESS_KEY": sts_credentials["secret_access_key"],
            "AWS_SESSION_TOKEN": sts_credentials.get("session_token", ""),
            "S3_ENDPOINT": s3_config["endpoint"],
            "S3_BUCKET": s3_config["bucket"],
            "S3_PREFIX": f"users/{user_id}/tasks/{thread_id}/",
            "RCLONE_PROVIDER": s3_config.get("provider", "Minio"),
        }

        container = self._client.containers.run(
            self._image,
            detach=True,
            environment=environment,
            labels={
                "type": "sandbox",
                "thread-id": thread_id,
                "user-id": user_id,
            },
            mem_limit="2g",
            pids_limit=100,
            cap_drop=["ALL"],
            cap_add=["SYS_ADMIN", "SETUID", "SETGID"],
            security_opt=["seccomp=unconfined"],
            devices=["/dev/fuse"],
            tmpfs={"/tmp": "size=512m"},
            ports={"8080/tcp": None},
            restart_policy={"Name": "on-failure"},
            network=network_name,
        )
        container.reload()
        addr = self._get_container_addr(container)

        # 连接基础设施网络（访问 RustFS 等服务）
        if self._infra_network:
            try:
                infra_net = self._client.networks.get(self._infra_network)
                infra_net.connect(container)
                logger.info("connected %s to infra network %s", container.id[:12], self._infra_network)
            except Exception as e:
                logger.warning("failed to connect to infra network %s: %s", self._infra_network, e)

        return ContainerInfo(
            container_id=container.id,
            addr=addr,
            secret=secret,
            thread_id=thread_id,
            user_id=user_id,
            network_id=network_name or "",
        )

    def _get_container_addr(self, container) -> str:
        """获取容器访问地址（宿主机端口映射的地址）。"""
        container.reload()
        ports = container.attrs.get("NetworkSettings", {}).get("Ports", {})
        binding = ports.get("8080/tcp")
        if binding:
            host_port = binding[0]["HostPort"]
            return f"127.0.0.1:{host_port}"
        # 没有端口映射时回退到容器 IP
        nets = container.attrs.get("NetworkSettings", {}).get("Networks", {})
        for net_info in nets.values():
            if net_info.get("IPAddress"):
                return net_info["IPAddress"]
        return "127.0.0.1"

    def get_container_status(self, container_id: str) -> str:
        try:
            container = self._client.containers.get(container_id)
            return container.status
        except docker.errors.NotFound:
            return "not_found"
        except Exception:
            return "unknown"

    def destroy_container(self, container_id: str) -> None:
        try:
            container = self._client.containers.get(container_id)
            container.remove(force=True)
            logger.info("destroyed container %s", container_id[:12])
        except docker.errors.NotFound:
            pass

    def flush_and_destroy(self, container_id: str, addr: str, secret: str) -> None:
        try:
            with httpx.Client(timeout=10.0) as client:
                client.post(
                    f"http://{addr}/flush" if ":" in addr else f"http://{addr}:8080/flush",
                    headers={"Authorization": f"Bearer {secret}"},
                )
        except Exception as e:
            logger.warning("flush failed for %s: %s", container_id[:12], e)
        self.destroy_container(container_id)

    def create_isolated_network(self, thread_id: str) -> str:
        network_name = f"sandbox-net-{thread_id[:12]}"
        try:
            self._client.networks.create(
                network_name,
                driver="bridge",
                labels={"type": "sandbox", "thread-id": thread_id},
            )
            logger.info("created network %s", network_name)
            return network_name
        except docker.errors.APIError as e:
            if e.status_code != 409:
                logger.error("failed to create network %s: %s", network_name, e)
                raise
            # 409 = 网络已存在（残留资源），删除后重试
            logger.warning("network %s already exists, removing and retrying", network_name)
            try:
                existing = self._client.networks.get(network_name)
                existing.remove()
            except Exception:
                pass
            self._client.networks.create(
                network_name,
                driver="bridge",
                labels={"type": "sandbox", "thread-id": thread_id},
            )
            logger.info("created network %s after cleanup", network_name)
            return network_name

    def remove_network(self, network_name: str) -> None:
        try:
            network = self._client.networks.get(network_name)
            network.remove()
            logger.info("removed network %s", network_name)
        except Exception:
            pass

    def connect_to_network(self, container_id: str, network_name: str) -> None:
        try:
            network = self._client.networks.get(network_name)
            container = self._client.containers.get(container_id)
            network.connect(container)
        except Exception as e:
            logger.warning("failed to connect container to network: %s", e)

    @staticmethod
    def generate_secret() -> str:
        return secrets.token_hex(32)
