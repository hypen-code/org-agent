"""Central configuration. All settings come from env (.env supported).

Importing this module never requires credentials — missing keys only fail when a
service that needs them is actually called. This keeps tests/imports offline-safe.
"""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LLM
    openrouter_api_key: str = ""
    model_primary: str = "openrouter/google/gemini-3-flash"
    model_fallback: str = "openrouter/google/gemini-2.5-flash"
    model_rlm_root: str = "openrouter/google/gemini-3-pro"

    # Pinecone
    pinecone_api_key: str = ""
    pinecone_cloud: str = "aws"
    pinecone_region: str = "us-east-1"
    pinecone_dense_index: str = "org-agent-dense"
    pinecone_sparse_index: str = "org-agent-sparse"
    pinecone_dense_model: str = "llama-text-embed-v2"
    pinecone_sparse_model: str = "pinecone-sparse-english-v0"
    pinecone_rerank_model: str = "bge-reranker-v2-m3"

    # Postgres
    database_url: str = "postgresql://postgres:postgres@localhost:5432/orgagent"

    # Observability
    langsmith_tracing: bool = False
    langsmith_api_key: str = ""
    langsmith_project: str = "org-agent"

    # Rate limiting
    redis_url: str = ""
    rate_limit_capacity: int = 20
    rate_limit_refill_per_sec: float = 0.5

    # Graph / RLM limits
    max_turns: int = 12
    rlm_max_depth: int = 1
    rlm_max_batches: int = 8
    rlm_batch_size: int = 8

    # MCP
    mcp_url: str = "http://localhost:8001/mcp"

    # UI -> API
    api_base_url: str = "http://localhost:8000"

    @property
    def llm_configured(self) -> bool:
        return bool(self.openrouter_api_key)

    @property
    def pinecone_configured(self) -> bool:
        return bool(self.pinecone_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
