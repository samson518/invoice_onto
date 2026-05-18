import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from sandbox_agent.handlers import router
from sandbox_agent.watchdog import watchdog_loop

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    asyncio.create_task(watchdog_loop())
    logger.info("sandbox-agent started")
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(router)
