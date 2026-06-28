"""Chat endpoints: streaming /chat (SSE) and /chat/resume for HITL approvals."""
from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends
from langchain_core.messages import HumanMessage
from sse_starlette.sse import EventSourceResponse

from app.api.deps import enforce_rate_limit
from app.api.schemas import ChatRequest, ResumeRequest
from app.auth import User
from app.graph import get_graph
from app.guardrails import inspect_input
from app.logging import bind_contextvars, clear_contextvars, get_logger
from app.memory.persistence import upsert_thread

router = APIRouter(tags=["chat"])
log = get_logger("api.chat")


def _sse(event: dict) -> dict:
    return {"data": json.dumps(event)}


async def _run_stream(user: User, message: str, thread_id: str, resume=None) -> AsyncIterator[dict]:
    from langgraph.types import Command

    graph = await get_graph()
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 25}

    if resume is None:
        payload = {
            "messages": [HumanMessage(content=message)],
            "user_id": user.identity,
            "user_role": str(user.role),
            "permissions": user.permissions,
            "access_level": user.access_level,
            "departments": user.departments,
            "turn": 0,
        }
        graph_input = payload
    else:
        graph_input = Command(resume=resume)

    final_answer = ""
    async for mode, chunk in graph.astream(
        graph_input, config=config, stream_mode=["custom", "updates"]
    ):
        if mode == "custom":
            yield _sse(chunk)
        elif mode == "updates":
            if "__interrupt__" in chunk:
                intr = chunk["__interrupt__"]
                payload = intr[0].value if intr else {}
                yield _sse({"type": "approval_required", "thread_id": thread_id, "payload": payload})
                return
            for node, delta in chunk.items():
                if isinstance(delta, dict) and delta.get("answer"):
                    final_answer = delta["answer"]

    yield _sse({"type": "done", "thread_id": thread_id, "answer": final_answer})
    try:
        await upsert_thread(
            thread_id, user.identity,
            title=message[:80] or final_answer[:60] or thread_id[:36],
            summary=final_answer[:150] if final_answer else "",
        )
    except Exception as exc:  # noqa: BLE001 - persistence is best-effort for previews
        log.warning("thread_persist_failed", error=str(exc))


@router.post("/chat")
async def chat(req: ChatRequest, user: User = Depends(enforce_rate_limit)):
    thread_id = req.thread_id or str(uuid.uuid4())
    bind_contextvars(user_id=user.identity, thread_id=thread_id)

    guard = inspect_input(req.message)
    if not guard.ok:
        log.warning("input_blocked", category=guard.category)

        async def _blocked():
            yield _sse({"type": "guardrail", "category": guard.category, "reason": guard.reason})
            yield _sse(
                {
                    "type": "done",
                    "thread_id": thread_id,
                    "answer": "Your request was blocked by a safety guardrail "
                    f"({guard.category}).",
                }
            )

        return EventSourceResponse(_blocked())

    async def _gen():
        try:
            async for ev in _run_stream(user, req.message, thread_id):
                yield ev
        finally:
            clear_contextvars()

    return EventSourceResponse(_gen())


@router.post("/chat/resume")
async def resume(req: ResumeRequest, user: User = Depends(enforce_rate_limit)):
    async def _gen():
        async for ev in _run_stream(user, "", req.thread_id, resume=req.decision):
            yield ev

    return EventSourceResponse(_gen())
