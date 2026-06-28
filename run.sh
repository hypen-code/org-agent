#!/usr/bin/env bash
set -euo pipefail

PORTS=(8001 8000 8501)

stop_services() {
    echo "Stopping services on ports ${PORTS[*]}..."
    for port in "${PORTS[@]}"; do
        pids=$(lsof -ti tcp:"$port" 2>/dev/null || true)
        if [ -n "$pids" ]; then
            echo "  killing port $port (pids: $pids)"
            echo "$pids" | xargs kill 2>/dev/null || true
        fi
    done
    echo "Done."
}

if [ "${1:-}" = "stop" ]; then
    stop_services
    exit 0
fi

PIDS=()

cleanup() {
    echo ""
    stop_services
    wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

stop_services

echo "Starting MCP server  :8001"
uv run python -m app.mcp_server &
PIDS+=($!)

echo "Starting API server  :8000"
uv run uvicorn app.api.main:app --reload --port 8000 &
PIDS+=($!)

echo "Starting Streamlit UI :8501"
uv run streamlit run ui/streamlit_app.py --server.headless true &
PIDS+=($!)

echo ""
echo "All services running. Press Ctrl+C to stop."
wait
