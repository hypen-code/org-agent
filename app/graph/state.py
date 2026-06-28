"""Shared graph state (docs/architecture.md §5).

Reducers:
- messages: append/merge via add_messages
- sub_results / activity: list concatenation (map-reduce + UI event log)
Large artifacts are referenced, not embedded, to keep checkpoints lean.
"""
from __future__ import annotations

import operator
from typing import Annotated, TypedDict

from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    user_id: str
    user_role: str
    permissions: list[str]
    access_level: int
    departments: list[str]
    intent: str | None
    plan: list[dict] | None
    retrieved: list[dict]
    sub_results: Annotated[list, operator.add]
    validation: dict | None
    turn: int
    activity: Annotated[list, operator.add]
    answer: str | None
