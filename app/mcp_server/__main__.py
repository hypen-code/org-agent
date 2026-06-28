"""Run the MCP server: `python -m app.mcp_server` (streamable-http on :8001)."""
from app.mcp_server.server import mcp

if __name__ == "__main__":
    # streamable-http is the networked transport (stdio is unsafe in web contexts).
    mcp.run(transport="streamable-http")
