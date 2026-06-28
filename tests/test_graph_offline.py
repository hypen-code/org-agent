"""End-to-end graph runs with no LLM/Pinecone keys (offline-safe degradation)."""
from langchain_core.messages import HumanMessage

from app.graph import build_graph
from app.graph.nodes import _extract_batch


def _payload(message: str) -> dict:
    return {
        "messages": [HumanMessage(content=message)],
        "user_id": "analyst",
        "user_role": "Analyst",
        "permissions": ["chat", "search", "analytics", "mcp"],
        "access_level": 2,
        "departments": ["payments", "infra"],
        "turn": 0,
    }


async def test_qa_path_produces_answer_offline():
    graph = build_graph()
    config = {"configurable": {"thread_id": "t-qa"}}
    out = await graph.ainvoke(_payload("What caused the checkout outage?"), config=config)
    assert out["answer"]
    assert out["validation"]["grounded"] in (True, False)


async def test_research_path_runs_offline():
    graph = build_graph()
    config = {"configurable": {"thread_id": "t-research"}}
    out = await graph.ainvoke(
        _payload("Summarize all outage reports related to payment failures and recurring root causes"),
        config=config,
    )
    assert out["intent"] == "research"
    assert "recurring_root_causes" in out["validation"]
    assert out["answer"]


async def test_viewer_research_is_downgraded_not_analytics(monkeypatch):
    """ADR-006: a Viewer (no analytics) asking a research question must NOT reach the
    Python-Analysis-backed research agent."""
    from app.graph.nodes import route_from_supervisor

    viewer_state = {"intent": "research", "permissions": ["chat", "search"], "turn": 1}
    assert route_from_supervisor(viewer_state) == "retrieval_agent"

    analyst_state = {"intent": "research", "permissions": ["chat", "search", "analytics"], "turn": 1}
    assert route_from_supervisor(analyst_state) == "research_agent"


async def test_rlm_offline_extraction_from_root_cause_pattern():
    batch = [
        {"chunk_id": "INC-PAY-001#0", "text": "Outage. Root cause: DB connection pool exhaustion."},
        {"chunk_id": "INC-PAY-002#0", "text": "Outage. Root cause: upstream gateway timeout."},
    ]
    extracted = await _extract_batch(batch)
    causes = {e["root_cause"].lower() for e in extracted}
    assert "db connection pool exhaustion" in causes
