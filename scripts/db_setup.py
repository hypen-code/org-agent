"""Initialize Postgres: checkpointer + store schemas + app tables.

Run:  uv run python scripts/db_setup.py
Requires a reachable Postgres at DATABASE_URL.
"""
from __future__ import annotations

import asyncio

from app.logging import configure_logging, get_logger
from app.memory.persistence import close_pool, setup_database


async def _main() -> None:
    configure_logging(json_logs=False)
    log = get_logger("db_setup")
    await setup_database()
    log.info("done")
    await close_pool()


if __name__ == "__main__":
    asyncio.run(_main())
