import logging

from psycopg_pool import AsyncConnectionPool

from agent.sandbox.models import ContainerInfo

logger = logging.getLogger(__name__)

_COLS = (
    "thread_id, user_id, container_id, container_addr, "
    "sandbox_secret, network_id, status"
)
_SELECT = f"SELECT {_COLS} FROM sandbox_mappings"


def _row_to_info(row) -> ContainerInfo:
    return ContainerInfo(
        thread_id=row[0],
        user_id=row[1],
        container_id=row[2] or "",
        addr=row[3] or "",
        secret=row[4] or "",
        network_id=row[5] or "",
        status=row[6],
    )


class SandboxMappingDB:
    def __init__(self, pool: AsyncConnectionPool):
        self._pool = pool

    async def setup(self) -> None:
        async with self._pool.connection() as conn:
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

    async def get_active(self, thread_id: str) -> ContainerInfo | None:
        async with self._pool.connection() as conn:
            result = await conn.execute(
                f"{_SELECT} WHERE thread_id = %s AND status = 'active' ORDER BY created_at DESC LIMIT 1",
                (thread_id,),
            )
            row = await result.fetchone()
        if not row:
            return None
        return _row_to_info(row)

    async def get_latest(self, thread_id: str) -> ContainerInfo | None:
        """查询该 thread_id 的最新记录（不限状态），用于获取 user_id 等历史信息。"""
        async with self._pool.connection() as conn:
            result = await conn.execute(
                f"{_SELECT} WHERE thread_id = %s ORDER BY created_at DESC LIMIT 1",
                (thread_id,),
            )
            row = await result.fetchone()
        if not row:
            return None
        return _row_to_info(row)

    async def insert(self, info: ContainerInfo) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                f"""INSERT INTO sandbox_mappings
                   ({_COLS})
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (
                    info.thread_id,
                    info.user_id,
                    info.container_id,
                    info.addr,
                    info.secret,
                    info.network_id,
                    info.status,
                ),
            )

    async def mark_destroyed(self, thread_id: str) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                "UPDATE sandbox_mappings SET status = 'destroyed', destroyed_at = NOW() WHERE thread_id = %s AND status = 'active'",
                (thread_id,),
            )

    async def get_all_active(self) -> list[ContainerInfo]:
        async with self._pool.connection() as conn:
            result = await conn.execute(
                f"{_SELECT} WHERE status = 'active'"
            )
            rows = await result.fetchall()
        return [_row_to_info(row) for row in rows]
