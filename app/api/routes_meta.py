"""Meta endpoints: login info, thread list, feedback, health, memory."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.api.schemas import FeedbackRequest, LoginResponse, ThreadSummary
from app.auth import User
from app.config import get_settings
from app.logging import get_logger
from app.memory.persistence import list_threads, record_feedback

router = APIRouter(tags=["meta"])
log = get_logger("api.meta")


@router.get("/health")
async def health() -> dict:
    s = get_settings()
    return {
        "status": "ok",
        "llm_configured": s.llm_configured,
        "pinecone_configured": s.pinecone_configured,
        "langsmith": s.langsmith_tracing and bool(s.langsmith_api_key),
    }


@router.get("/login", response_model=LoginResponse)
async def login(user: User = Depends(get_current_user)) -> LoginResponse:
    return LoginResponse(
        identity=user.identity,
        role=str(user.role),
        permissions=user.permissions,
        departments=user.departments,
        access_level=user.access_level,
    )


@router.get("/threads", response_model=list[ThreadSummary])
async def threads(user: User = Depends(get_current_user)) -> list[ThreadSummary]:
    try:
        rows = await list_threads(user.identity)
    except Exception as exc:  # noqa: BLE001 - empty list if DB unavailable
        log.warning("threads_unavailable", error=str(exc))
        return []
    return [ThreadSummary(**{k: r.get(k) for k in ("thread_id", "title", "summary")}) for r in rows]


@router.get("/memory")
async def memory(user: User = Depends(get_current_user)) -> dict:
    """Return the authenticated user's recent long-term memory topics."""
    try:
        from app.graph.nodes import _read_user_topics
        topics = await _read_user_topics(user.identity)
    except Exception as exc:  # noqa: BLE001
        log.warning("memory_unavailable", error=str(exc))
        topics = []
    return {"user": user.identity, "recent_topics": topics}


@router.post("/feedback")
async def feedback(req: FeedbackRequest, user: User = Depends(get_current_user)) -> dict:
    try:
        await record_feedback(req.thread_id, user.identity, req.rating, req.message_id, req.comment)
    except Exception as exc:  # noqa: BLE001
        log.warning("feedback_persist_failed", error=str(exc))
        return {"ok": False}
    return {"ok": True}
