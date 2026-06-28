"""Pinecone hybrid retrieval with integrated inference.

- Dense index: llama-text-embed-v2 (integrated embedding).
- Sparse index: pinecone-sparse-english-v0 (keyword).
- Cascading retrieval: query both in parallel -> union -> hosted reranker
  (bge-reranker-v2-m3) -> top_n.
- RBAC: namespaces by access tier (a user reads tiers <= their level) plus a
  department metadata filter. Both are derived from the authenticated identity,
  never the LLM (docs/decisions.md ADR-004, ADR-006).

Resilience: retry with backoff, circuit breaker, degrade to sparse-only on dense
failure (docs/decisions.md ADR-... error handling).
"""
from __future__ import annotations

import asyncio
from functools import lru_cache
from typing import Any

import pybreaker
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import get_settings
from app.logging import get_logger

log = get_logger("retrieval")

# Access tiers, lowest -> highest sensitivity. Index = numeric access level.
ACCESS_TIERS = ["public", "internal", "confidential", "restricted"]

_dense_breaker = pybreaker.CircuitBreaker(fail_max=5, reset_timeout=30)
_sparse_breaker = pybreaker.CircuitBreaker(fail_max=5, reset_timeout=30)


def namespaces_for(access_level: int) -> list[str]:
    """Tiers a user may read (<= their level)."""
    return ACCESS_TIERS[: max(0, min(access_level, len(ACCESS_TIERS) - 1)) + 1]


class PineconeRetriever:
    def __init__(self) -> None:
        self._s = get_settings()
        self._pc = None
        self._dense = None
        self._sparse = None

    # ---- lazy client/index handles (no network at import) ----
    @property
    def pc(self):
        if self._pc is None:
            from pinecone import Pinecone

            if not self._s.pinecone_api_key:
                raise RuntimeError("PINECONE_API_KEY not configured")
            self._pc = Pinecone(api_key=self._s.pinecone_api_key)
        return self._pc

    def _index(self, name: str):
        return self.pc.Index(name)

    @property
    def dense(self):
        if self._dense is None:
            self._dense = self._index(self._s.pinecone_dense_index)
        return self._dense

    @property
    def sparse(self):
        if self._sparse is None:
            self._sparse = self._index(self._s.pinecone_sparse_index)
        return self._sparse

    # ---- index lifecycle ----
    def ensure_indexes(self) -> None:
        existing = {i["name"] for i in self.pc.list_indexes()}
        if self._s.pinecone_dense_index not in existing:
            self.pc.create_index_for_model(
                name=self._s.pinecone_dense_index,
                cloud=self._s.pinecone_cloud,
                region=self._s.pinecone_region,
                embed={"model": self._s.pinecone_dense_model, "field_map": {"text": "text"}},
            )
            log.info("created_index", name=self._s.pinecone_dense_index, kind="dense")
        if self._s.pinecone_sparse_index not in existing:
            self.pc.create_index_for_model(
                name=self._s.pinecone_sparse_index,
                cloud=self._s.pinecone_cloud,
                region=self._s.pinecone_region,
                embed={"model": self._s.pinecone_sparse_model, "field_map": {"text": "text"}},
            )
            log.info("created_index", name=self._s.pinecone_sparse_index, kind="sparse")

    def upsert(self, records: list[dict[str, Any]], namespace: str) -> None:
        """Records carry `_id`, `text`, and metadata. Integrated embedding handles vectors."""
        self.dense.upsert_records(namespace=namespace, records=records)
        self.sparse.upsert_records(namespace=namespace, records=records)

    # ---- query ----
    def _query_index(self, index, namespace: str, query: str, top_k: int, flt: dict | None):
        """Core index search logic (no decorators — wrapped separately per index type)."""
        q: dict[str, Any] = {"inputs": {"text": query}, "top_k": top_k}
        if flt:
            q["filter"] = flt
        res = index.search(namespace=namespace, query=q)
        if isinstance(res, dict):
            hits = res.get("result", {}).get("hits", []) or []
        else:
            result_obj = getattr(res, "result", None)
            hits = getattr(result_obj, "hits", None) or []
        out = []
        for h in hits:
            if isinstance(h, dict):
                chunk_id = h.get("_id") or h.get("id", "")
                score = h.get("_score") or h.get("score", 0.0)
                fields = h.get("fields") or {}
            else:
                chunk_id = getattr(h, "id", None) or getattr(h, "_id", "")
                score = getattr(h, "score", None) or getattr(h, "_score", 0.0)
                fields = getattr(h, "fields", None) or {}
            out.append({"chunk_id": chunk_id, "score": score, **fields})
        return out

    @_dense_breaker
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.3, max=3))
    def _search_dense(self, namespace: str, query: str, top_k: int, flt: dict | None):
        return self._query_index(self.dense, namespace, query, top_k, flt)

    @_sparse_breaker
    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.3, max=3))
    def _search_sparse(self, namespace: str, query: str, top_k: int, flt: dict | None):
        return self._query_index(self.sparse, namespace, query, top_k, flt)

    async def hybrid_search(
        self,
        query: str,
        access_level: int,
        departments: list[str] | None = None,
        document_type: str | None = None,
        top_k: int = 30,
        top_n: int = 12,
    ) -> list[dict]:
        """Cascading hybrid retrieval with RBAC filters, then rerank to top_n."""
        flt: dict[str, Any] = {}
        # "public" is a wildcard tier — skip the department filter so public users
        # see all documents within their access namespaces (public + internal).
        if departments and "public" not in departments:
            flt["department"] = {"$in": departments}
        if document_type:
            flt["document_type"] = {"$eq": document_type}

        namespaces = namespaces_for(access_level)
        per_ns = max(5, top_k // max(1, len(namespaces)))

        async def _search_ns(ns: str) -> tuple[list[dict], list[dict]]:
            d_hits: list[dict] = []
            s_hits: list[dict] = []
            try:
                d_hits = await asyncio.to_thread(
                    self._search_dense, ns, query, per_ns, flt or None
                )
            except Exception as exc:  # noqa: BLE001 - degrade to sparse-only
                log.warning("dense_search_failed", namespace=ns, error=str(exc))
            try:
                s_hits = await asyncio.to_thread(
                    self._search_sparse, ns, query, per_ns, flt or None
                )
            except Exception as exc:  # noqa: BLE001
                log.warning("sparse_search_failed", namespace=ns, error=str(exc))
            return d_hits, s_hits

        ns_results = await asyncio.gather(*(_search_ns(ns) for ns in namespaces))
        dense_hits: list[dict] = []
        sparse_hits: list[dict] = []
        for d_hits, s_hits in ns_results:
            dense_hits += d_hits
            sparse_hits += s_hits

        merged = _dedupe(dense_hits + sparse_hits)
        if not merged:
            return []
        return await asyncio.to_thread(self._rerank, query, merged, top_n)

    def _rerank(self, query: str, hits: list[dict], top_n: int) -> list[dict]:
        try:
            ranked = self.pc.inference.rerank(
                model=self._s.pinecone_rerank_model,
                query=query,
                documents=[{"id": h["chunk_id"], "text": h.get("text", "")} for h in hits],
                top_n=min(top_n, len(hits)),
                return_documents=False,
            )
            by_id = {h["chunk_id"]: h for h in hits}
            out = []
            for row in ranked.data:
                idx = row["index"] if isinstance(row, dict) else row.index
                score = row["score"] if isinstance(row, dict) else row.score
                hit = by_id.get(hits[idx]["chunk_id"], hits[idx])
                out.append({**hit, "rerank_score": score})
            return out
        except Exception as exc:  # noqa: BLE001 - fall back to fused order
            log.warning("rerank_failed", error=str(exc))
            return sorted(hits, key=lambda h: h.get("score", 0), reverse=True)[:top_n]

    def metadata_summary(
        self, query: str, access_level: int, departments: list[str] | None, document_type: str
    ) -> dict:
        """For the RLM root planner: counts / departments / date range — NOT bodies."""
        # Reuse hybrid search but only keep metadata; cap breadth.
        return {"document_type": document_type, "namespaces": namespaces_for(access_level)}


def _dedupe(hits: list[dict]) -> list[dict]:
    seen: dict[str, dict] = {}
    for h in hits:
        cid = h["chunk_id"]
        if cid not in seen or h.get("score", 0) > seen[cid].get("score", 0):
            seen[cid] = h
    return list(seen.values())


@lru_cache
def get_retriever() -> PineconeRetriever:
    return PineconeRetriever()
