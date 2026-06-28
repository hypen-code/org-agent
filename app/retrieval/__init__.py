"""Pinecone hybrid retrieval (dense + sparse + rerank) with RBAC filtering."""
from app.retrieval.pinecone_client import (
    ACCESS_TIERS,
    PineconeRetriever,
    get_retriever,
)

__all__ = ["PineconeRetriever", "get_retriever", "ACCESS_TIERS"]
