"""Assemble the supervisor StateGraph.

START -> supervisor -> (conditional) -> {retrieval | research | hitl | response} -> END
Compiled with an AsyncPostgresSaver checkpointer + Postgres store in production, or an
in-memory checkpointer for offline use/tests.
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.graph.nodes import (
    hitl_approval,
    research_agent,
    response_agent,
    retrieval_agent,
    route_from_supervisor,
    supervisor,
)
from app.graph.state import AgentState

_compiled = None


def _make_builder() -> StateGraph:
    g = StateGraph(AgentState)
    g.add_node("supervisor", supervisor)
    g.add_node("retrieval_agent", retrieval_agent)
    g.add_node("research_agent", research_agent)
    g.add_node("hitl_approval", hitl_approval)
    g.add_node("response_agent", response_agent)

    g.add_edge(START, "supervisor")
    g.add_conditional_edges(
        "supervisor",
        route_from_supervisor,
        {
            "retrieval_agent": "retrieval_agent",
            "research_agent": "research_agent",
            "hitl_approval": "hitl_approval",
            "response_agent": "response_agent",
        },
    )
    g.add_edge("retrieval_agent", "response_agent")
    g.add_edge("research_agent", "response_agent")
    g.add_edge("hitl_approval", "response_agent")
    g.add_edge("response_agent", END)
    return g


def build_graph(checkpointer=None, store=None):
    """Compile the graph. Pass a checkpointer/store, or omit for an in-memory one."""
    if checkpointer is None:
        from langgraph.checkpoint.memory import MemorySaver

        checkpointer = MemorySaver()
    return _make_builder().compile(checkpointer=checkpointer, store=store)


async def get_graph():
    """Production graph bound to Postgres checkpointer + store (cached).

    Degrades to an in-memory checkpointer if Postgres is unreachable so the assistant
    still answers (without cross-session persistence) instead of failing hard.
    """
    global _compiled
    if _compiled is None:
        try:
            from app.memory.persistence import get_checkpointer, get_pool, get_store

            # Probe real connectivity so we don't compile a Postgres graph that fails at
            # request time when the DB is unreachable.
            pool = await get_pool()
            async with pool.connection() as conn:
                await conn.execute("SELECT 1")
            checkpointer = await get_checkpointer().get()
            store = await get_store().get()
            _compiled = build_graph(checkpointer=checkpointer, store=store)
        except Exception as exc:  # noqa: BLE001 - fall back to in-memory
            from app.logging import get_logger

            get_logger("graph").warning("postgres_unavailable_inmemory_fallback", error=str(exc))
            _compiled = build_graph()
    return _compiled
