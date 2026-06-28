"""Postgres persistence (docs/decisions.md ADR-005).

- Short-term memory: AsyncPostgresSaver checkpoints per thread_id (survives turns).
- Long-term memory: AsyncPostgresStore (cross-session user preferences/topics).
- App tables: threads (conversation list previews) + feedback (answer-quality loop).

psycopg pool uses autocommit + dict_row + prepare_threshold=0 as LangGraph requires.
Large artifacts are kept OUT of graph state to avoid checkpoint bloat.
"""
from __future__ import annotations

from functools import lru_cache

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.config import get_settings
from app.logging import get_logger

log = get_logger("memory")

_pool: AsyncConnectionPool | None = None


async def get_pool() -> AsyncConnectionPool:
    global _pool
    if _pool is None:
        s = get_settings()
        _pool = AsyncConnectionPool(
            conninfo=s.database_url,
            min_size=0,  # lazy: don't pre-spawn (avoids reconnect-loop spam when DB is down)
            max_size=10,
            open=False,
            timeout=5,
            kwargs={
                "autocommit": True,
                "row_factory": dict_row,
                "prepare_threshold": 0,
                "connect_timeout": 5,
            },
        )
        await _pool.open()
    return _pool


@lru_cache
def get_checkpointer():
    """AsyncPostgresSaver bound to the shared pool. Call setup_database() once first."""
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    # Pool is created lazily; saver uses it per-operation.
    return _LazyCheckpointer(AsyncPostgresSaver)


@lru_cache
def get_store():
    from langgraph.store.postgres.aio import AsyncPostgresStore

    return _LazyStore(AsyncPostgresStore)


class _LazyCheckpointer:
    """Defers binding the saver to the pool until the pool is open."""

    def __init__(self, cls):
        self._cls = cls
        self._inst = None

    async def get(self):
        if self._inst is None:
            pool = await get_pool()
            self._inst = self._cls(pool)
        return self._inst


class _LazyStore:
    def __init__(self, cls):
        self._cls = cls
        self._inst = None

    async def get(self):
        if self._inst is None:
            pool = await get_pool()
            self._inst = self._cls(pool)
        return self._inst


_DDL = """
CREATE TABLE IF NOT EXISTS threads (
    thread_id   TEXT PRIMARY KEY,
    user_id     TEXT NOT NULL,
    title       TEXT,
    summary     TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS threads_user_idx ON threads (user_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS feedback (
    id          BIGSERIAL PRIMARY KEY,
    thread_id   TEXT NOT NULL,
    user_id     TEXT NOT NULL,
    message_id  TEXT,
    rating      SMALLINT NOT NULL,
    comment     TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


async def setup_database() -> None:
    pool = await get_pool()
    cp = await get_checkpointer().get()
    await cp.setup()
    store = await get_store().get()
    await store.setup()
    async with pool.connection() as conn:
        for stmt in _DDL.strip().split(";\n"):
            stmt = stmt.strip()
            if stmt:
                await conn.execute(stmt + ";")
    log.info("database_setup_complete")


async def upsert_thread(thread_id: str, user_id: str, title: str, summary: str = "") -> None:
    pool = await get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO threads (thread_id, user_id, title, summary)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (thread_id) DO UPDATE
              SET title = EXCLUDED.title,
                  summary = EXCLUDED.summary,
                  updated_at = now()
            """,
            (thread_id, user_id, title, summary),
        )


async def list_threads(user_id: str, limit: int = 50) -> list[dict]:
    pool = await get_pool()
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT thread_id, title, summary, updated_at FROM threads "
            "WHERE user_id = %s ORDER BY updated_at DESC LIMIT %s",
            (user_id, limit),
        )
        return [dict(r) for r in await cur.fetchall()]


async def record_feedback(
    thread_id: str, user_id: str, rating: int, message_id: str = "", comment: str = ""
) -> None:
    pool = await get_pool()
    async with pool.connection() as conn:
        await conn.execute(
            "INSERT INTO feedback (thread_id, user_id, message_id, rating, comment) "
            "VALUES (%s, %s, %s, %s, %s)",
            (thread_id, user_id, message_id, rating, comment),
        )


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
