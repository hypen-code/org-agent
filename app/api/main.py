"""FastAPI application entrypoint.

Run:  uv run uvicorn app.api.main:app --reload
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes_chat import router as chat_router
from app.api.routes_meta import router as meta_router
from app.config import get_settings
from app.llm import configure_observability
from app.logging import configure_logging, get_logger

log = get_logger("api")


def _wire_langsmith() -> None:
    """Export LangSmith env so LangGraph/LangChain auto-trace the whole graph."""
    s = get_settings()
    if s.langsmith_tracing and s.langsmith_api_key:
        os.environ.setdefault("LANGSMITH_TRACING", "true")
        os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")
        os.environ.setdefault("LANGSMITH_API_KEY", s.langsmith_api_key)
        os.environ.setdefault("LANGSMITH_PROJECT", s.langsmith_project)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    _wire_langsmith()
    configure_observability()
    try:
        from app.memory.persistence import setup_database

        await setup_database()
    except Exception as exc:  # noqa: BLE001 - app still serves /health if DB is down
        log.warning("db_setup_skipped", error=str(exc))
    log.info("startup_complete")
    yield
    try:
        from app.memory.persistence import close_pool

        await close_pool()
    except Exception:  # noqa: BLE001
        pass


app = FastAPI(title="org-agent", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(meta_router)
app.include_router(chat_router)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    log.error("unhandled_exception", path=str(request.url.path), error=str(exc))
    return JSONResponse(status_code=500, content={"detail": "internal server error"})
