"""Graph nodes: supervisor, retrieval agent, RLM research agent, HITL, response agent.

Each node emits activity events for the UI. Every node degrades to a deterministic,
offline-safe path when no LLM key is configured, so the graph is testable without
network access.
"""
from __future__ import annotations

import asyncio
import json
import re

from langchain_core.messages import AIMessage

from app.config import get_settings
from app.graph.events import activity, token
from app.graph.state import AgentState
from app.guardrails import check_citations
from app.llm import acompletion, astream
from app.logging import get_logger
from app.rbac import PERM_ADMIN, PERM_ANALYTICS, has_permission
from app.tools.knowledge_search import format_context, knowledge_search
from app.tools.python_analysis import run_analysis

log = get_logger("graph")

INTENTS = {"qa", "research", "admin", "smalltalk"}
_ROOT_CAUSE_RE = re.compile(r"root cause:\s*([^.]+)", re.IGNORECASE)


def _last_user_text(state: AgentState) -> str:
    for msg in reversed(state.get("messages", [])):
        # langchain messages or dicts
        role = getattr(msg, "type", None) or (msg.get("role") if isinstance(msg, dict) else None)
        if role in ("human", "user"):
            return getattr(msg, "content", None) or msg.get("content", "")
    return ""


def _heuristic_intent(text: str) -> str:
    t = text.lower()
    if any(k in t for k in ("summarize all", "recurring", "root cause", "across all", "investigate", "all outage", "all incidents")):
        return "research"
    if any(k in t for k in ("delete", "deactivate", "grant access", "admin action", "reset password")):
        return "admin"
    if any(k in t for k in ("hello", "hi ", "thanks", "thank you", "who are you")):
        return "smalltalk"
    return "qa"


# ----------------------------- supervisor -----------------------------
async def supervisor(state: AgentState) -> dict:
    text = _last_user_text(state)
    turn = state.get("turn", 0) + 1
    intent = _heuristic_intent(text)
    s = get_settings()
    if s.llm_configured:
        try:
            resp = await acompletion(
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Classify the user's request into exactly one label: "
                            "qa (single factual question), research (summarize/aggregate across "
                            "many documents), admin (administrative/sensitive action), smalltalk. "
                            "Reply with only the label."
                        ),
                    },
                    {"role": "user", "content": text},
                ],
                max_tokens=4,
                temperature=0,
            )
            label = resp.choices[0].message.content.strip().lower()
            if label in INTENTS:
                intent = label
        except Exception as exc:  # noqa: BLE001 - keep heuristic
            log.warning("supervisor_llm_failed", error=str(exc))
    ev = activity("supervisor", "routed", intent=intent, turn=turn)
    return {"intent": intent, "turn": turn, "activity": [ev]}


def route_from_supervisor(state: AgentState) -> str:
    if state.get("turn", 0) > get_settings().max_turns:
        return "response_agent"
    intent = state.get("intent")
    if intent == "research":
        # ADR-006: research uses the Python Analysis tool — gate on the analytics
        # capability at the boundary (in code, not the LLM). Fail closed by downgrading
        # to plain retrieval for users without it.
        if has_permission(state.get("permissions", []), PERM_ANALYTICS):
            return "research_agent"
        return "retrieval_agent"
    if intent == "admin":
        return "hitl_approval"
    if intent == "smalltalk":
        return "response_agent"
    return "retrieval_agent"


# ----------------------------- retrieval agent -----------------------------
async def retrieval_agent(state: AgentState) -> dict:
    query = _last_user_text(state)
    activity("retrieval_agent", "searching", query=query)
    try:
        chunks = await knowledge_search(
            query=query,
            access_level=state.get("access_level", 0),
            departments=state.get("departments") or None,
        )
    except Exception as exc:  # noqa: BLE001 - degrade to empty context
        log.warning("retrieval_failed", error=str(exc))
        chunks = []
    ev = activity(
        "retrieval_agent",
        "retrieved",
        count=len(chunks),
        namespaces_searched=state.get("access_level", 0) + 1,
    )
    return {"retrieved": chunks, "activity": [ev]}


# ----------------------------- RLM research agent -----------------------------
def _research_filters(text: str) -> tuple[str | None, str]:
    t = text.lower()
    if any(k in t for k in ("outage", "incident", "failure", "root cause")):
        return "incident_report", "incident"
    if "runbook" in t:
        return "runbook", "runbook"
    return None, "general"


async def _extract_batch(batch: list[dict]) -> list[dict]:
    """Sub-agent (map): extract {doc_id, root_cause} per chunk in the batch."""
    s = get_settings()
    if s.llm_configured:
        try:
            joined = "\n\n".join(f"[{c.get('chunk_id')}] {c.get('text','')}" for c in batch)
            resp = await acompletion(
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Extract a JSON list of objects {chunk_id, root_cause, service} "
                            "from the incident excerpts. Reply with JSON only."
                        ),
                    },
                    {"role": "user", "content": joined},
                ],
                model=s.model_fallback,
                max_tokens=400,
                temperature=0,
            )
            raw = resp.choices[0].message.content.strip()
            raw = raw[raw.find("[") : raw.rfind("]") + 1] or "[]"
            return json.loads(raw)
        except Exception as exc:  # noqa: BLE001 - fall back to regex
            log.warning("rlm_extract_llm_failed", error=str(exc))
    # Offline-safe deterministic extraction from the "Root cause: X" pattern.
    out = []
    for c in batch:
        m = _ROOT_CAUSE_RE.search(c.get("text", ""))
        if m:
            out.append({"chunk_id": c.get("chunk_id"), "root_cause": m.group(1).strip().rstrip(".")})
    return out


async def research_agent(state: AgentState) -> dict:
    """Depth-1 RLM: plan over metadata -> map sub-agents over batches -> reduce."""
    # Defense in depth (ADR-006): re-check the capability at the tool boundary even
    # though routing already gated it.
    if not has_permission(state.get("permissions", []), PERM_ANALYTICS):
        ev = activity("research_agent", "denied", reason="missing analytics permission")
        return {"validation": {"authorized": False}, "activity": [ev]}
    s = get_settings()
    query = _last_user_text(state)
    doc_type, topic = _research_filters(query)

    # 1. Plan: gather candidates (root sees metadata/excerpts, not whole docs).
    activity("research_agent", "planning", topic=topic, document_type=doc_type)
    try:
        candidates = await knowledge_search(
            query=query,
            access_level=state.get("access_level", 0),
            departments=state.get("departments") or None,
            document_type=doc_type,
            top_n=40,
        )
    except Exception as exc:  # noqa: BLE001
        log.warning("rlm_candidates_failed", error=str(exc))
        candidates = []

    batch_size = s.rlm_batch_size
    batches = [candidates[i : i + batch_size] for i in range(0, len(candidates), batch_size)]
    batches = batches[: s.rlm_max_batches]
    plan = [{"batch": i, "size": len(b)} for i, b in enumerate(batches)]
    activity("research_agent", "planned", batches=len(batches), candidates=len(candidates))

    # 2. Map: concurrent sub-agent extraction per batch.
    # ponytail: asyncio.gather fan-out instead of Send subgraphs — same depth-1
    # map-reduce, far less plumbing. Upgrade to Send() if per-sub-agent checkpointing matters.
    async def _run(i: int, batch: list[dict]) -> list[dict]:
        activity("sub_researcher", "mapping", batch=i, size=len(batch))
        return await _extract_batch(batch)

    mapped = await asyncio.gather(*(_run(i, b) for i, b in enumerate(batches)))
    extractions = [item for sub in mapped for item in sub]

    # 3. Reduce: cluster recurring root causes in the sandbox.
    reduce_code = (
        "from collections import Counter\n"
        "c = Counter(x.get('root_cause','unknown').lower() for x in data)\n"
        "result = sorted(({'root_cause': k, 'count': v} for k, v in c.items()),"
        " key=lambda r: r['count'], reverse=True)\n"
    )
    reduced = await run_analysis(reduce_code, extractions)
    ranked = reduced.get("result", []) if reduced.get("ok") else []
    activity("research_agent", "reduced", recurring=len(ranked), extracted=len(extractions))

    return {
        "plan": plan,
        "retrieved": candidates,
        "sub_results": extractions,
        "validation": {"recurring_root_causes": ranked},
        "activity": [],
    }


# ----------------------------- HITL -----------------------------
async def hitl_approval(state: AgentState) -> dict:
    """Pause for human approval before any administrative/sensitive action."""
    from langgraph.types import interrupt

    if not has_permission(state.get("permissions", []), PERM_ADMIN):
        ev = activity("hitl_approval", "denied", reason="missing admin permission")
        return {
            "answer": "This action requires Administrator privileges and was blocked.",
            "validation": {"authorized": False},
            "activity": [ev],
        }
    activity("hitl_approval", "awaiting_approval")
    decision = interrupt({"action": _last_user_text(state), "requires": "admin_approval"})
    approved = bool(decision) and str(decision).lower() in ("approve", "yes", "true", "1")
    ev = activity("hitl_approval", "approved" if approved else "rejected")
    return {"validation": {"authorized": approved}, "activity": [ev]}


# ----------------------------- response agent -----------------------------
_SYSTEM = (
    "You are the Commercial Bank internal knowledge assistant. "
    "Answer using ONLY the provided context. Cite every supporting source inline as "
    "[chunk:ID]. If the context is insufficient, say so plainly. Refuse off-topic "
    "requests and do not give financial advice beyond the organization's documents."
)


def _offline_answer(query: str, chunks: list[dict], recurring: list[dict]) -> str:
    if recurring:
        lines = ["Recurring root causes identified:"]
        for r in recurring:
            lines.append(f"- {r['root_cause']} ({r['count']} incidents)")
        cites = " ".join(f"[chunk:{c.get('chunk_id')}]" for c in chunks[:5])
        return "\n".join(lines) + f"\n\nSources: {cites}"
    if chunks:
        top = chunks[0]
        return (
            f"{top.get('title','')}: {top.get('text','')[:300]} "
            f"[chunk:{top.get('chunk_id')}]"
        )
    return "I couldn't find relevant information in the knowledge base for that request."


async def response_agent(state: AgentState) -> dict:
    query = _last_user_text(state)
    chunks = state.get("retrieved", []) or []
    validation = state.get("validation") or {}
    recurring = validation.get("recurring_root_causes", [])
    activity("response_agent", "generating", citations_available=len(chunks))

    # Preserve a pre-set denial answer from hitl_approval rather than overriding it.
    if validation.get("authorized") is False and state.get("answer"):
        answer = state["answer"]
        token(answer)
        activity("response_agent", "validated", grounded=True, citations=[])
        return {
            "answer": answer,
            "validation": validation,
            "messages": [AIMessage(content=answer)],
            "activity": [],
        }

    s = get_settings()
    intent = state.get("intent", "qa")
    authorized = validation.get("authorized")
    answer = ""
    if s.llm_configured and (chunks or recurring or intent == "smalltalk" or (intent == "admin" and authorized)):
        context = format_context(chunks)
        if recurring:
            context += "\n\nAggregated recurring root causes: " + json.dumps(recurring)
        user_content = f"Context:\n{context}\n\nQuestion: {query}" if context else query
        try:
            async for piece in astream(
                messages=[
                    {"role": "system", "content": _SYSTEM},
                    {"role": "user", "content": user_content},
                ]
            ):
                answer += piece
                token(piece)
        except Exception as exc:  # noqa: BLE001 - degrade to deterministic answer
            log.warning("response_llm_failed", error=str(exc))
            answer = ""
    if not answer:
        answer = _offline_answer(query, chunks, recurring)
        token(answer)

    # Citation / groundedness check before finalizing.
    cite = check_citations(answer, chunks)
    validation = {**(state.get("validation") or {}), "citations": cite.flags, "grounded": cite.ok}
    if not cite.ok:
        answer += (
            "\n\n_Note: some citations could not be verified against retrieved sources "
            f"and were flagged: {cite.flags}._"
        )
        log.warning("ungrounded_citations", flags=cite.flags)
    activity("response_agent", "validated", grounded=cite.ok, citations=cite.flags)

    return {
        "answer": answer,
        "validation": validation,
        "messages": [AIMessage(content=answer)],
        "activity": [],
    }
