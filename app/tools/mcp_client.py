"""Consume the MCP server's tools as LangChain tools.

Degrades gracefully: if the MCP server is unreachable, returns [] and logs a warning
so the rest of the graph keeps working (MCP is a non-critical requirement).
"""
from __future__ import annotations

from app.config import get_settings
from app.logging import get_logger

log = get_logger("mcp")

_tools_cache: list | None = None


async def get_mcp_tools() -> list:
    """Return LangChain tools exposed by the MCP server (cached)."""
    global _tools_cache
    if _tools_cache is not None:
        return _tools_cache
    s = get_settings()
    try:
        from langchain_mcp_adapters.client import MultiServerMCPClient

        client = MultiServerMCPClient(
            {"enterprise": {"url": s.mcp_url, "transport": "streamable_http"}}
        )
        _tools_cache = await client.get_tools()
        log.info("mcp_tools_loaded", count=len(_tools_cache))
    except Exception as exc:  # noqa: BLE001 - MCP optional, never block the graph
        log.warning("mcp_unavailable", error=str(exc))
        _tools_cache = []
    return _tools_cache
