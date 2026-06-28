"""Activity-panel event helpers.

Every node emits structured events through LangGraph's custom stream writer. The API
forwards these as SSE so the UI can render what the agent is doing internally.
"""
from __future__ import annotations

from typing import Any

from langgraph.config import get_stream_writer


def emit(kind: str, node: str, **data: Any) -> dict:
    """Write a custom stream event and return it (also stored in state['activity'])."""
    event = {"type": kind, "node": node, **data}
    try:
        writer = get_stream_writer()
        writer(event)
    except Exception:  # noqa: BLE001 - writer unavailable outside a streaming run
        pass
    return event


def activity(node: str, status: str, **data: Any) -> dict:
    return emit("activity", node, status=status, **data)


def token(text: str) -> None:
    emit("token", "response_agent", text=text)
