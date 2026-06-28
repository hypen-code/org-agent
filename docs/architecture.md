# Architecture — Enterprise AI Assistant (org-agent)

> Companion docs: [`decisions.md`](./decisions.md) (the "why"), [`functionality.md`](./functionality.md) (the "what it does"), [`research.md`](./research.md) (background research), [`requirement.txt`](./requirement.txt) (the assignment).

## 1. Overview

`org-agent` is an enterprise-grade conversational AI assistant that answers questions
from an organization's internal knowledge sources (incident reports, architecture docs,
runbooks, product specs, policies, meeting notes). It is built to **demonstrate modern
agentic AI patterns** — not just an LLM wired to a vector DB — with first-class
observability, security, RBAC, and production-leaning engineering.

The system is a **LangGraph supervisor multi-agent** backend exposed via an **async
FastAPI** SSE API, backed by **Pinecone hybrid retrieval** and **Postgres
checkpointing**, fronted by a **minimal, transparent Streamlit UI** that streams both the
answer and a live **Agent Activity Panel**.

## 2. High-level component diagram

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Streamlit UI (minimal, transparent)                                            │
│  • Login (hardcoded users → roles)   • Chat (multi-turn, streaming)            │
│  • Agent Activity Panel (live)       • Feedback (thumbs up/down)               │
└───────────────┬──────────────────────────────────────────────────────────────┘
                │  HTTPS  (SSE stream in)         ▲ login token
                ▼                                 │
┌──────────────────────────────────────────────────────────────────────────────┐
│ FastAPI (async)                                                                │
│  Request pipeline (in order):                                                  │
│   1. Auth dependency        → User{identity, role, permissions}               │
│   2. Token-bucket limiter   → 429 + Retry-After + X-RateLimit-*               │
│   3. Pydantic validation    → 422 on bad input                                │
│   4. Input guardrail rail   → block prompt-injection / exfil / tool-abuse     │
│   5. structlog binding      → request_id/user_id/session_id/thread_id         │
│  /chat (POST) → StreamingResponse(text/event-stream)                          │
│        graph.astream_events(version="v2")                                      │
└───────────────┬──────────────────────────────────────────────────────────────┘
                │
                ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ LangGraph Supervisor StateGraph                                                │
│  checkpointer = AsyncPostgresSaver     store = Postgres (long-term memory)     │
│                                                                                │
│   START → Supervisor ──conditional──► Retrieval Agent ─► Knowledge Search Tool │
│              │  (intent, decompose,        │                                   │
│              │   route, turn-guard)        ├─► Research Agent (RLM depth-1)     │
│              │                             │     plan → map sub-agents → reduce │
│              │                             ├─► Tool nodes: MCP, Python Analysis │
│              │                             └─► HITL approval (interrupt)        │
│              └──────────────► Response Agent (citation/groundedness) → END      │
└───────┬───────────────────────┬───────────────────────────┬──────────────────┘
        │                       │                           │
        ▼                       ▼                           ▼
┌───────────────┐   ┌───────────────────────┐   ┌──────────────────────────────┐
│ Pinecone      │   │ Postgres              │   │ LangSmith                     │
│ dense:        │   │ checkpoints/blobs/    │   │ traces every node, LLM call,  │
│  llama-text-  │   │ writes (AsyncPg)      │   │ tool call, retrieval op       │
│  embed-v2     │   │ + long-term store     │   └──────────────────────────────┘
│ sparse:       │   │ + threads/users/      │
│  pinecone-    │   │   feedback tables     │   ┌──────────────────────────────┐
│  sparse-      │   └───────────────────────┘   │ MCP server (FastMCP)          │
│  english-v0   │                               │ employees/services/incidents  │
│ rerank:       │   ┌───────────────────────┐   │ transport=streamable-http     │
│  bge-reranker │   │ Redis (optional)      │   └──────────────────────────────┘
│  -v2-m3       │   │ token-bucket storage  │
│ namespaces by │   └───────────────────────┘
│ access_level  │
└───────────────┘

LLM access for ALL agents: LiteLLM → OpenRouter → Gemini
  primary  : openrouter/google/gemini-3-flash
  fallback : openrouter/google/gemini-2.5-flash
  RLM root : openrouter/google/gemini-3-pro
```

## 3. Request flow (standard RAG query)

```
login
  → rate-limit check (token bucket, per-user)
  → Pydantic validation + input guardrail
  → Supervisor classifies intent
  → routes to Retrieval Agent
  → Knowledge Search Tool runs Pinecone hybrid query
       with access_level / department filter from the user's role
  → cascading retrieval (dense + sparse) → hosted rerank → top ~15
  → retrieved-content guardrail inspects chunks (indirect-injection defense)
  → Response Agent drafts answer
  → citation / groundedness judge (drop/flag uncited claims)
  → stream answer + activity panel events
  → checkpoint saved (AsyncPostgresSaver, keyed by thread_id)
```

## 4. Request flow (RLM / deep research query)

Example: *"Summarize all outage reports related to payment failures during the last year
and identify recurring root causes."*

```
Supervisor → Research Agent (RLM root planner, gemini-3-pro)
  1. Root queries Pinecone METADATA ONLY
       document_type=incident_report, created_date >= now-365d, topic≈"payment failure"
       → N matching doc IDs + metadata (NO document bodies enter root context)
  2. Root emits a Python-expressible search plan
       partition N incidents into batches (~8); per-batch sub-query
  3. MAP: Send(...) fan-out → sub-agents (gemini-3-flash) per batch
       each does targeted hybrid Pinecone retrieval + extracts structured JSON
       results land in state `sub_results` (operator.add reducer)
  4. REDUCE: Python Analysis Tool (sandboxed) clusters/counts root causes
  5. Cited synthesis → Response Agent → citation check → stream
```

This is a **faithful, simplified depth-1 RLM**: the context is treated as data the root
*plans over* (via metadata) rather than text *loaded into* the window. Depth and batch
count are capped; estimated cost is surfaced in the Activity Panel.

## 5. LangGraph state

```python
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    user_id: str
    user_role: str                              # Viewer | Analyst | Administrator
    permissions: list[str]
    intent: str | None
    plan: list[dict] | None                     # RLM / research decomposition
    retrieved: list[dict]                        # chunks w/ ids+metadata (citation check)
    sub_results: Annotated[list, operator.add]   # map-reduce reducer
    validation: dict | None                      # groundedness / citation results
    turn: int                                    # loop guard
    activity: Annotated[list, operator.add]      # events for the UI panel
```

- **Nodes:** `supervisor`, `retrieval_agent`, `research_agent` (RLM), tool nodes
  (`knowledge_search`, `mcp_*`, `python_analysis`), `hitl_approval`, `response_agent`.
- **Edges:** `START→supervisor`; `supervisor→(conditional)→{retrieval|research|response}`;
  workers→supervisor via handoff tools; sensitive/admin tool→`hitl_approval`
  (`interrupt()`)→resume via `Command(resume=...)`; `response_agent→END`.
- **Loop guards:** hard-stop edge when `turn > MAX_TURNS`; `recursion_limit` set.
- **Persistence:** `AsyncPostgresSaver` after every node (short-term) + Postgres `store`
  (long-term). Large artifacts are referenced, not embedded, to avoid checkpoint bloat.
- **Observability hooks:** each node emits `get_stream_writer()` custom events for the
  Activity Panel; LangSmith auto-traces the whole graph.

## 6. Layered architecture / module map

```
app/
├── config.py            # pydantic-settings; all env
├── logging.py           # structlog, contextvar binding
├── llm.py               # litellm wrapper: fallbacks, retries, cooldown, stream inspector
├── auth/                # authenticate(token)->User interface + hardcoded provider
├── rbac.py              # role→permission map, tool gating, @requires_permission
├── ratelimit/           # TokenBucket interface; memory + redis impls
├── guardrails/          # input rail, retrieval rail, citation judge, brand rail
├── retrieval/           # pinecone client (hybrid+rerank) + knowledge_search tool
├── tools/               # python_analysis (subprocess sandbox), mcp_client
├── mcp_server/          # FastMCP: employees/services/incidents
├── graph/               # state, agents/nodes, build (wiring + checkpointer + store)
├── api/                 # FastAPI app, deps, /chat SSE, /threads, /feedback, /health
└── memory/              # long-term Store helpers + feedback persistence
ui/                      # Streamlit app (login, chat, Activity Panel, feedback)
scripts/                 # db_setup, ingest, gen_synthetic
data/synthetic/          # committed JSON sample documents
tests/                   # rbac, ratelimit, guardrails, retrieval, rlm
```

## 7. Data architecture

### Pinecone
- **Dense index:** `create_index_for_model(model="llama-text-embed-v2")`, serverless.
- **Sparse index:** `pinecone-sparse-english-v0` (keyword/entity matching).
- **Hybrid:** cascading retrieval — dense + sparse retrieved in parallel (~100 each) →
  Pinecone hosted reranker `bge-reranker-v2-m3` → top ~15. `hybrid_score_norm`/alpha
  applied to prevent sparse from dominating dense scores.
- **Namespaces:** keyed by `access_level` so a Viewer query only ever searches
  low-sensitivity namespaces — namespaces are a first-class RBAC control.
- **Metadata per chunk:** `{department, document_type, access_level, created_date,
  source_doc_id, chunk_id}`. Every query injects
  `{"access_level": {"$lte": user_level}, "department": {"$in": user_departments}}`
  from the authenticated identity (never from the LLM).
- **Chunking:** structure-aware ~400–500 tokens with section-header retention.

### Postgres
- `AsyncPostgresSaver` tables (`.setup()`): `checkpoints`, `checkpoint_blobs`,
  `checkpoint_writes`, `checkpoint_migrations`.
- Long-term `store` (cross-session user preferences/topics).
- Custom tables: `threads(user_id, title, summary)`, `users`, `feedback`.
- psycopg config: `autocommit=True`, `row_factory=dict_row`, connection pool,
  `LANGGRAPH_STRICT_MSGPACK=true`.

## 8. Cross-cutting concerns

| Concern | Mechanism |
|---|---|
| **Observability** | LangSmith (mandatory) auto-traces nodes/LLM/tool/retrieval; `@traceable` on custom fns; structlog JSON logs with bound context |
| **Security** | Input rail + retrieved-content rail + citation/groundedness judge + brand-safety rail; capability-scoping over filtering |
| **AuthZ / RBAC** | Defense-in-depth at the tool boundary (see `decisions.md`) |
| **Rate limiting** | Per-user token bucket; in-memory default, Redis impl optional via `REDIS_URL` |
| **Resilience** | LiteLLM fallbacks/retries/cooldown; PyBreaker circuit breakers; per-tool timeouts; Pinecone degrade-to-sparse/cached |
| **Async** | Async endpoints, retrieval, tool execution; SSE via `astream_events(v2)`; Python ≥3.11 for ContextVar propagation |

## 9. Deployment topology

- **Primary (graded) run:** local, no Docker — local Postgres + 4 processes
  (MCP server, FastAPI, Streamlit, plus ingestion as a one-off).
- **Deliverable artifact:** full `docker-compose.yml` (FastAPI + Streamlit + Postgres +
  Redis) for reproducible bring-up; not the primary run path.
- **External services:** OpenRouter (LLM), Pinecone (vectors + rerank), LangSmith (traces).

```
[local] uv sync
        → scripts/db_setup.py       (Postgres tables)
        → scripts/ingest.py         (Pinecone indexes + upsert)
        → python -m app.mcp_server  (MCP, streamable-http)
        → uvicorn app.api.main:app  (FastAPI)
        → streamlit run ui/streamlit_app.py
```

## 10. Key risks (carried from research)

- **Model slugs move fast** — verify OpenRouter Gemini slugs at build; 2.5-flash fallback.
- **LiteLLM streaming + tool calls** — OpenRouter path avoids the native-Gemini
  `finish_reason` bug; client-side first-chunk inspector mitigates mid-stream fallback gap.
- **Pinecone hybrid normalization** — sparse can dominate; apply `hybrid_score_norm`/alpha + rerank.
- **Streamlit concurrency** — read one SSE stream, update two regions incrementally.
- **Sandboxed Python** — subprocess isolation is POC-grade, not production-hardened.
- **Supervisor cost** — multi-agent ≈ 3× single-agent tokens; cheap workers, stronger root only where it matters.
</CodeContent>
<parameter name="EmptyFile">false
