import asyncio
import logging
import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.staticfiles import StaticFiles

from agent import agent_router, shutdown as agent_shutdown, startup as agent_startup
from agent.sandbox.routes import sandbox_router
from dashboard import dashboard_router, init_db as init_dashboard_db
from config import project_root

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 后台 GC 任务句柄
_gc_task: asyncio.Task | None = None


async def _sandbox_gc_loop():
    """每 5 分钟扫描一次，清理已停止的沙箱容器。"""
    while True:
        await asyncio.sleep(300)
        try:
            from agent.sandbox.routes import get_manager
            mgr = get_manager()
            count = await mgr.gc_idle_containers()
            if count > 0:
                logger.info("sandbox GC: cleaned %d idle container(s)", count)
        except Exception as e:
            logger.warning("sandbox GC loop error: %s", e)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _gc_task
    dsn = os.getenv(
        "DATABASE_URL",
        "postgresql://myuser:mypostgrespwd@localhost:5432/agent_demo",
    )
    try:
        await agent_startup(dsn)
        # 初始化 dashboard 数据库连接
        from agent.agent import _pool
        if _pool:
            init_dashboard_db(_pool)
            logger.info("Dashboard DB initialized")
    except Exception as e:
        logger.warning("sandbox manager init skipped: %s", e)

    # 启动后台 GC 线程
    try:
        from agent.sandbox.routes import get_manager
        get_manager()  # 确认 SandboxManager 已初始化
        _gc_task = asyncio.create_task(_sandbox_gc_loop())
        logger.info("sandbox GC background task started")
    except Exception:
        pass

    yield

    # 停止 GC 线程
    if _gc_task:
        _gc_task.cancel()
        _gc_task = None

    await agent_shutdown()


app = FastAPI(lifespan=lifespan)

if os.getenv("ENABLE_CORS") == "1":
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(agent_router)
app.include_router(sandbox_router)
app.include_router(dashboard_router)

WEB_DIST = f"{project_root}/web/dist"
WEB_PUBLIC = f"{project_root}/web/public"

app.mount("/public", StaticFiles(directory=WEB_PUBLIC), name="public")
app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="static")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)