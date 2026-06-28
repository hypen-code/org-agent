"""Ingest synthetic documents into Pinecone (dense + sparse) with RBAC metadata.

Idempotent: re-running upserts by id. Namespace = access tier so a user only ever
searches tiers <= their level.

Run:  uv run python scripts/ingest.py
"""
from __future__ import annotations

import json
from pathlib import Path

from app.logging import configure_logging, get_logger
from app.retrieval import get_retriever

DATA = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "documents.json"


def to_records(docs: list[dict]) -> dict[str, list[dict]]:
    """Group records by namespace (access tier). One chunk per doc.
    # ponytail: 1 chunk/doc since synthetic docs are short; add section-aware
    # chunking only when real long documents are ingested."""
    by_ns: dict[str, list[dict]] = {}
    for d in docs:
        chunk_id = f"{d['source_doc_id']}#0"
        record = {
            "_id": chunk_id,
            "text": f"{d['title']}. {d['text']}",
            "title": d["title"],
            "department": d["department"],
            "document_type": d["document_type"],
            "access_level": d["access_level"],
            "access_level_num": d["access_level_num"],
            "created_date": d["created_date"],
            "source_doc_id": d["source_doc_id"],
            "chunk_id": chunk_id,
        }
        by_ns.setdefault(d["access_level"], []).append(record)
    return by_ns


def main() -> None:
    configure_logging(json_logs=False)
    log = get_logger("ingest")
    docs = json.loads(DATA.read_text(encoding="utf-8"))
    retriever = get_retriever()
    retriever.ensure_indexes()
    by_ns = to_records(docs)
    for ns, records in by_ns.items():
        retriever.upsert(records, namespace=ns)
        log.info("upserted", namespace=ns, count=len(records))
    log.info("ingest_complete", total=len(docs), namespaces=list(by_ns))


if __name__ == "__main__":
    main()
