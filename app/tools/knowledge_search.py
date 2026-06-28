"""Knowledge Search tool: RBAC-filtered Pinecone hybrid retrieval + retrieved-content rail.

Access level and departments are passed in from the authenticated identity — never
from the LLM (docs/decisions.md ADR-006).
"""
from __future__ import annotations

from app.guardrails import inspect_retrieved
from app.logging import get_logger
from app.retrieval import get_retriever

log = get_logger("knowledge_search")


async def knowledge_search(
    query: str,
    access_level: int,
    departments: list[str] | None = None,
    document_type: str | None = None,
    top_n: int = 12,
) -> list[dict]:
    """Return reranked, access-filtered, injection-screened chunks."""
    retriever = get_retriever()
    hits = await retriever.hybrid_search(
        query=query,
        access_level=access_level,
        departments=departments,
        document_type=document_type,
        top_n=top_n,
    )
    # Retrieved-content rail: drop chunks flagged for indirect injection.
    rail = inspect_retrieved(hits)
    if not rail.ok:
        flagged = set(rail.flags)
        before = len(hits)
        hits = [h for h in hits if str(h.get("chunk_id")) not in flagged]
        log.warning("dropped_suspicious_chunks", dropped=before - len(hits), flags=rail.flags)
    return hits


def format_context(chunks: list[dict]) -> str:
    """Render chunks for the LLM with explicit citation tags it must reuse."""
    lines = []
    for c in chunks:
        cid = c.get("chunk_id", c.get("source_doc_id", "?"))
        title = c.get("title", "")
        text = c.get("text", "")
        lines.append(f"[chunk:{cid}] ({title})\n{text}")
    return "\n\n".join(lines)
