import uuid
from datetime import datetime, timezone

from psycopg_pool import AsyncConnectionPool
from pydantic import BaseModel


class SessionInfo(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str


class SessionRepository:
    def __init__(self, pool: AsyncConnectionPool):
        self._pool = pool

    async def setup(self) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                """CREATE TABLE IF NOT EXISTS sessions (
                    id          VARCHAR(64) PRIMARY KEY,
                    title       VARCHAR(255) NOT NULL DEFAULT '新会话',
                    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )"""
            )

    async def list_all(self) -> list[SessionInfo]:
        async with self._pool.connection() as conn:
            result = await conn.execute(
                "SELECT id, title, created_at, updated_at FROM sessions ORDER BY updated_at DESC"
            )
            rows = await result.fetchall()
        return [
            SessionInfo(
                id=row[0],
                title=row[1],
                created_at=row[2].isoformat(),
                updated_at=row[3].isoformat(),
            )
            for row in rows
        ]

    async def get(self, session_id: str) -> SessionInfo | None:
        async with self._pool.connection() as conn:
            result = await conn.execute(
                "SELECT id, title, created_at, updated_at FROM sessions WHERE id = %s",
                (session_id,),
            )
            row = await result.fetchone()
        if not row:
            return None
        return SessionInfo(
            id=row[0],
            title=row[1],
            created_at=row[2].isoformat(),
            updated_at=row[3].isoformat(),
        )

    async def create(self, title: str | None = None) -> SessionInfo:
        sid = uuid.uuid4().hex[:12]
        now = datetime.now(timezone.utc)
        effective_title = title or "新会话"
        async with self._pool.connection() as conn:
            await conn.execute(
                "INSERT INTO sessions (id, title, created_at, updated_at) VALUES (%s, %s, %s, %s)",
                (sid, effective_title, now, now),
            )
        return SessionInfo(
            id=sid,
            title=effective_title,
            created_at=now.isoformat(),
            updated_at=now.isoformat(),
        )

    async def update(self, session_id: str, **fields) -> None:
        if not fields:
            return
        fields["updated_at"] = datetime.now(timezone.utc)
        set_clause = ", ".join(f"{k} = %s" for k in fields)
        values = list(fields.values()) + [session_id]
        async with self._pool.connection() as conn:
            await conn.execute(
                f"UPDATE sessions SET {set_clause} WHERE id = %s", values
            )

    async def delete(self, session_id: str) -> bool:
        async with self._pool.connection() as conn:
            result = await conn.execute(
                "DELETE FROM sessions WHERE id = %s", (session_id,)
            )
            return result.rowcount > 0
