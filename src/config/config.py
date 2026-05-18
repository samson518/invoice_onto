from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings

load_dotenv(verbose=True)

project_root = Path(__file__).resolve().parent.parent.parent


class LLMConfig(BaseSettings):
    name: str = Field(validation_alias="LLM_NAME")
    api_key: str = Field(validation_alias="LLM_API_KEY")
    api_base: str = Field(validation_alias="LLM_API_BASE")


llm_config = LLMConfig()


class MinioConfig(BaseSettings):
    endpoint: str = Field(default="http://localhost:9000", validation_alias="MINIO_ENDPOINT")
    internal_endpoint: str = Field(
        default="http://rustfs:9000",
        validation_alias="MINIO_INTERNAL_ENDPOINT",
    )
    access_key: str = Field(default="admin", validation_alias="MINIO_ACCESS_KEY")
    secret_key: str = Field(default="password123", validation_alias="MINIO_SECRET_KEY")
    bucket: str = Field(default="agent-sandboxes", validation_alias="MINIO_BUCKET")


class SandboxConfig(BaseSettings):
    docker_image: str = Field(
        default="sandbox-agent:latest", validation_alias="SANDBOX_DOCKER_IMAGE"
    )
    timeout_seconds: int = Field(
        default=1800, validation_alias="SANDBOX_TIMEOUT_SECONDS"
    )
    workspace_dir: str = Field(
        default="/workspace", validation_alias="SANDBOX_WORKSPACE_DIR"
    )
    infra_network: str = Field(
        default="agent-networks",
        validation_alias="SANDBOX_INFRA_NETWORK",
    )


minio_config = MinioConfig()
sandbox_config = SandboxConfig()
