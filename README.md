# org-agent — Enterprise AI Assistant

A production-leaning, **LangGraph supervisor multi-agent** assistant that answers questions
from an organization's internal knowledge (incidents, runbooks, architecture docs, specs,
policies). It demonstrates modern agentic patterns end-to-end: hybrid RAG, a depth-1
Recursive-Language-Model research agent, RBAC enforced in code, layered guardrails,
per-user rate limiting, full streaming observability, and Postgres-backed memory.

Design rationale lives in [`docs/decisions.md`](docs/decisions.md) (ADRs) and
[`docs/architecture.md`](docs/architecture.md).

---

## What it does

- **Supervisor multi-agent graph** (`LangGraph`): a supervisor classifies intent and routes
  to a **Retrieval agent**, a **Research/RLM agent**, an **HITL approval** node, or straight
  to the **Response agent**. A `turn` loop-guard + `recursion_limit` bound execution.
- **Hybrid retrieval** (`Pinecone`, integrated inference): dense `llama-text-embed-v2` +
  sparse `pinecone-sparse-english-v0`, cascading → hosted reranker `bge-reranker-v2-m3`.
- **Depth-1 RLM research**: plan over metadata → concurrent map sub-agents over batches →
  **sandboxed Python** reduce that clusters recurring root causes → cited synthesis.
- **RBAC** (Viewer / Analyst / Administrator) enforced **in code at the tool boundary**, not
  by the LLM. Access tiers map to Pinecone namespaces; department is a metadata filter.
- **Guardrails**: input rail (prompt-injection / exfiltration / tool-abuse), retrieved-content
  rail (indirect injection), citation/groundedness check, brand-safety system prompt.
- **Rate limiting**: per-user token bucket behind a storage interface (in-memory default,
  Redis when `REDIS_URL` is set) → `429` + `Retry-After` + `X-RateLimit-*`.
- **Streaming API** (`FastAPI` + SSE): one stream feeds both the answer and a live
  **Agent Activity Panel**.
- **Memory** (`Postgres`): `AsyncPostgresSaver` checkpoints per thread + long-term store +
  `threads`/`feedback` tables. Degrades to in-memory if Postgres is unreachable.
- **Observability**: LangSmith auto-traces the whole graph; `structlog` JSON logs with bound
  request/user/thread context.
- **MCP**: a FastMCP server exposes dummy enterprise data (employees / services / incidents),
  consumed as LangChain tools.
- **UI** (`Streamlit`): login, multi-turn streaming chat, live activity panel, feedback.

---

## Prerequisites

- **Python 3.11–3.13** and **[uv](https://docs.astral.sh/uv/)** (the repo pins 3.12).
- **PostgreSQL** running locally (for persistence; optional — the app degrades without it).
- API keys (optional — the app runs offline without them, see below):
  - `OPENROUTER_API_KEY` (LLM), `PINECONE_API_KEY` (retrieval), `LANGSMITH_API_KEY` (traces).

> **Offline-safe by design.** With no keys, imports/tests/`/chat` still work: retrieval
> returns no chunks, and answers fall back to deterministic responses. This keeps the system
> testable without network access. Real answers require the keys above.

---

## Quick start (local)

```bash
# 1. Install deps into a managed venv (Python 3.12)
uv sync --extra dev

# 2. Configure
cp .env.example .env        # fill in keys you have; blanks are fine for an offline demo

# 3. (Re)generate the committed synthetic corpus  [optional — already committed]
uv run python scripts/gen_synthetic.py

# 4. Initialize Postgres (checkpointer + store + app tables)  [needs DATABASE_URL]
uv run python scripts/db_setup.py

# 5. Ingest documents into Pinecone (creates indexes, idempotent)  [needs PINECONE_API_KEY]
uv run python scripts/ingest.py

# 6. Run the services (separate terminals)
uv run python -m app.mcp_server                                   # MCP   :8001
uv run uvicorn app.api.main:app --reload --port 8000              # API   :8000
uv run streamlit run ui/streamlit_app.py                          # UI    :8501
```

Open the UI at `http://localhost:8501` and sign in with a demo token: **`viewer`**,
**`analyst`**, or **`admin`**.

### Docker Compose (deliverable artifact)

```bash
docker compose up --build      # postgres + redis + mcp + api + ui
```

The compose stack is a reproducible bring-up; the primary (graded) path is local.

---

## API

| Method | Path           | Auth header        | Purpose                                  |
|-------:|----------------|--------------------|------------------------------------------|
| GET    | `/health`      | —                  | Liveness + config flags                  |
| GET    | `/login`       | `X-User-Token`     | Resolve identity → role/permissions      |
| POST   | `/chat`        | `X-User-Token`     | SSE stream: activity events + answer      |
| POST   | `/chat/resume` | `X-User-Token`     | Resume an HITL-interrupted run            |
| GET    | `/threads`     | `X-User-Token`     | List a user's conversations              |
| POST   | `/feedback`    | `X-User-Token`     | Thumbs up/down on an answer              |

Auth is a demo `X-User-Token` (the username) or `Authorization: Bearer <token>`.

SSE event types: `activity` (node/status), `token` (answer chunk), `guardrail` (blocked),
`approval_required` (HITL), `done` (final answer).

```bash
curl -N -H "X-User-Token: analyst" -H "Content-Type: application/json" \
  -d '{"message":"Summarize recurring root causes across payment failures"}' \
  http://localhost:8000/chat
```

---

## Roles

| Role          | Token     | Permissions                          |
|---------------|-----------|--------------------------------------|
| Viewer        | `viewer`  | chat, search                         |
| Analyst       | `analyst` | chat, search, analytics, mcp         |
| Administrator | `admin`   | chat, search, analytics, mcp, admin  |

`analytics` gates the Python-Analysis-backed Research agent; a Viewer asking a research
question is **downgraded to plain retrieval** (enforced in code, ADR-006).

---

## Testing

```bash
uv run pytest          # 25 offline tests: rbac, ratelimit, guardrails, sandbox, auth,
                       # and end-to-end graph runs (qa + RLM) with no network
uv run ruff check app scripts tests
```

The graph tests run the full supervisor → agents → response pipeline with no LLM/Pinecone
keys, exercising the offline-degradation paths.

---

## Project layout

```
app/
├── config.py          # pydantic-settings (all env)
├── logging.py         # structlog + contextvar binding
├── llm.py             # litellm → OpenRouter, fallbacks, retries, stream inspector
├── auth/              # authenticate(token)->User interface + hardcoded provider
├── rbac.py            # role→permission map, tool gating (fail-closed)
├── ratelimit/         # TokenBucket interface; in-memory + Redis impls
├── guardrails/        # input / retrieved-content / citation rails
├── retrieval/         # Pinecone hybrid client (dense+sparse+rerank, RBAC namespaces)
├── tools/             # knowledge_search, python_analysis (subprocess sandbox), mcp_client
├── mcp_server/        # FastMCP: employees/services/incidents (streamable-http)
├── graph/             # state, nodes (agents), build (wiring + checkpointer + store)
├── memory/            # Postgres checkpointer/store + threads/feedback
└── api/               # FastAPI app, deps, /chat SSE, meta routes
ui/                    # Streamlit app (login, chat, Activity Panel, feedback)
scripts/               # gen_synthetic, db_setup, ingest
data/synthetic/        # committed JSON corpus (42 docs incl. payment-failure cluster)
tests/                 # offline unit + integration tests
docs/                  # architecture, decisions (ADRs), functionality, research
```

---

## Deliberate divergences from the design docs

These are intentional simplifications (each keeps the requirement intact). Marked with
`# ponytail:` comments in code where relevant.

- **Streaming mechanism.** The docs reference `astream_events(v2)` / `on_chat_model_stream`.
  Because all LLM calls go through LiteLLM directly (ADR-001) rather than a LangChain chat
  model, answer tokens are streamed as **custom `get_stream_writer()` events** alongside the
  activity events — a single uniform SSE mechanism. Same UX, fewer moving parts.
- **RLM map fan-out.** Implemented with `asyncio.gather` over batches instead of `Send(...)`
  subgraphs — same depth-1 map-reduce, far less plumbing. Upgrade to `Send()` if
  per-sub-agent checkpointing is needed.
- **Access RBAC in Pinecone.** Enforced via **namespaces per access tier** (a user searches
  only tiers ≤ their level) plus a `department` metadata filter, rather than an additional
  `access_level $lte` metadata filter (which would be redundant with namespace partitioning).
- **Synthetic data.** Generated **deterministically** (seeded templates) rather than via an
  LLM, so the corpus and the RLM demo are reproducible with no API key.
- **Sandbox.** The Python Analysis tool uses subprocess + rlimits + an import allowlist
  (POC-grade). It does not block network at the kernel level — run inside a network-less
  container for production.

---

## Security notes

- Authorization is deterministic and **never delegated to the LLM**; capability-scoping at
  the tool boundary means a successful prompt injection still cannot trigger an unauthorized
  action.
- Demo auth (`X-User-Token` = username) is **for local demo only** — replace the
  `AuthProvider` with Keycloak/OIDC (ADR-007).
- Never commit real API keys; `.env` is git-ignored, `.env.example` documents the shape.
