from fastapi import APIRouter, HTTPException

from agent.sandbox.manager import SandboxManager
from config.config import sandbox_config

sandbox_router = APIRouter(
    prefix="/sandbox",
    tags=["sandbox management"],
)

_manager: SandboxManager | None = None


def set_manager(manager: SandboxManager) -> None:
    global _manager
    _manager = manager


def get_manager() -> SandboxManager:
    if _manager is None:
        raise HTTPException(status_code=503, detail="SandboxManager not initialized")
    return _manager


@sandbox_router.get("/health")
async def health():
    return {"status": "ok"}


@sandbox_router.get("/status/{thread_id}")
async def sandbox_status(thread_id: str):
    mgr = get_manager()
    existing = mgr._db.get_active(thread_id)
    if not existing:
        return {"thread_id": thread_id, "status": "none"}
    container_status = mgr._docker.get_container_status(existing.container_id)
    return {
        "thread_id": thread_id,
        "status": "active" if container_status == "running" else "dead",
        "container_id": existing.container_id[:12],
        "addr": existing.addr,
    }


@sandbox_router.post("/destroy/{thread_id}")
async def sandbox_destroy(thread_id: str):
    mgr = get_manager()
    await mgr.destroy(thread_id)
    return {"status": "ok"}


@sandbox_router.get("/download-url/{thread_id}")
async def sandbox_download_url(thread_id: str, path: str):
    """
    生成 S3 预签名下载 URL（不依赖容器是否存活，文件存储在 S3 中）。
    path: 容器内的文件路径，如 "/workspace/report.csv"
    """
    from urllib.parse import unquote

    # 从历史记录获取 user_id（不限容器状态），无记录则用默认值
    user_id = "default"
    try:
        mgr = get_manager()
        latest = await mgr._db.get_latest(thread_id)
        if latest:
            user_id = latest.user_id
    except HTTPException:
        pass

    # 解码 URL 编码的路径，去掉容器挂载点前缀（/workspace/）
    object_key = unquote(path)
    ws_prefix = sandbox_config.workspace_dir.rstrip("/") + "/"
    if object_key.startswith(ws_prefix):
        object_key = object_key[len(ws_prefix):]
    else:
        object_key = object_key.lstrip("/")

    from agent.sandbox.sts import generate_presigned_download_url
    from config.config import minio_config

    url = generate_presigned_download_url(
        endpoint=minio_config.endpoint,
        access_key=minio_config.access_key,
        secret_key=minio_config.secret_key,
        bucket=minio_config.bucket,
        user_id=user_id,
        thread_id=thread_id,
        object_key=object_key,
    )
    return {"url": url}
