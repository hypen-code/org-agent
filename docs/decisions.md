# Decision Log (ADRs) — org-agent

> Companion docs: [`architecture.md`](./architecture.md), [`functionality.md`](./functionality.md),
> [`research.md`](./research.md), [`requirement.txt`](./requirement.txt).

Each entry records a decision, the alternatives considered, and the rationale/trade-off.
These were agreed up front so the build runs in a single shot with no mid-build questions.

---

## ADR-001 — LLM access via LiteLLM → OpenRouter → Gemini
**Status:** Accepted

**Decision.** All agents call the LLM through `litellm` against OpenRouter. Models:
- primary `openrouter/google/gemini-3-flash`
- fallback `openrouter/google/gemini-2.5-flash`
- RLM root planner `openrouter/google/gemini-3-pro`

**Alternatives.** Native Google Gemini API; OpenAI direct; Anthropic direct; local/Ollama.

**Rationale / trade-offs.**
- Gemini 3 Flash is the value sweet spot (outperforms 2.5 Pro, ~3× faster, low cost).
- LiteLLM gives unified OpenAI-format tool calling, one-line model swaps, and provider failover.
- OpenRouter **correctly transforms tool-calling `finish_reason`**, sidestepping a known
  LiteLLM bug on the native Google path (issue #21041). This makes the OpenRouter path
  *safer* for tool calling, not just convenient.
- Cost: one extra network hop (~50–150ms) vs native — acceptable for a POC in exchange
  for failover + correctness.
- Model slugs move fast; verify at build time, with 2.5-flash as the safe fallback.

---

## ADR-002 — LangGraph supervisor multi-agent (hand-built StateGraph)
**Status:** Accepted

**Decision.** Top-level orchestration is a hand-built `StateGraph` supervisor routing to
specialized agents (Retrieval, Research/RLM, Response) with handoff edges, a `turn`
loop-guard, and `recursion_limit`.

**Alternatives.** `langgraph-supervisor` `create_supervisor()`; a single mega-agent;
Deep Agents harness for the whole app.

**Rationale / trade-offs.**
- LangChain now recommends the supervisor-via-tools pattern over the library; a hand-built
  graph gives us full control of **state and observability** (key for the Activity Panel + eval).
- Deep Agents is reserved conceptually for the Research/RLM agent (planning + sub-agents).
- Multi-agent costs ≈ 3× single-agent tokens — mitigated with cheap workers and a stronger
  model only at the RLM root.
- Loop risk (router emits worker name instead of FINISH) handled by `turn > MAX_TURNS` hard-stop.

---

## ADR-003 — RLM as a faithful, simplified depth-1 implementation
**Status:** Accepted

**Decision.** The Research Agent implements a depth-1 "context-as-data" RLM: the root
planner sees only **Pinecone metadata** (counts, departments, doc_types, date ranges),
emits a Python-expressible search plan, fans out sub-agents (map) over Pinecone-filtered
batches, and aggregates via the Python Analysis Tool (reduce). Depth and batch count capped.

**Alternatives.** Use the `rlms` PyPI package directly; full multi-depth recursion;
load whole documents into context.

**Rationale / trade-offs.**
- The paper's reported experiments are themselves depth-1; `rlms==0.1.1` had a known
  context-overflow bug. A purpose-built depth-1 agent is faithful and avoids that bug.
- Never loading document bodies into the root window is the core RLM idea and keeps
  context small + cost bounded.
- Asymmetric models (strong root planner, cheap sub-agents) mirror the paper's setup.
- Recursive sub-call cost is hard to bound → cap batches/depth and surface estimated cost
  in the Activity Panel.

---

## ADR-004 — Pinecone hybrid retrieval with hosted rerank (no Cohere)
**Status:** Accepted

**Decision.** Pinecone integrated inference: dense `llama-text-embed-v2` + sparse
`pinecone-sparse-english-v0`, cascading retrieval, then **Pinecone hosted reranker
`bge-reranker-v2-m3`**. Namespaces by `access_level`; metadata RBAC filters on every query.

**Alternatives.** Cohere `cohere-rerank-3.5` (no API key available); single sparse-dense
index with alpha; client-side RRF fusion; local cross-encoder reranker.

**Rationale / trade-offs.**
- No Cohere key → use Pinecone's hosted reranker so embedding + rerank stay inside one API
  (minimal ops, no extra service).
- Cascading + rerank improves precision when recall is high; it cannot rescue low recall.
- Rerank adds ~+100ms — measured against the latency budget; drop top-k if p50 > ~4s.
- Hybrid score normalization (`hybrid_score_norm`/alpha) required so sparse doesn't dominate.

---

## ADR-005 — Persistence: local Postgres (AsyncPostgresSaver + store)
**Status:** Accepted

**Decision.** Short-term memory = `AsyncPostgresSaver` per `thread_id`; long-term memory =
Postgres-backed LangGraph `store`; plus custom `threads`/`users`/`feedback` tables. Runs
against a **locally installed Postgres** (user-managed), `DATABASE_URL` from env.

**Alternatives.** SQLite `SqliteSaver`; managed Postgres URL; Postgres-in-Docker.

**Rationale / trade-offs.**
- Most faithful to the research design; production-shaped (JSONB checkpoints, blobs).
- Keep large artifacts OUT of state (reference, don't embed) to avoid checkpoint bloat —
  state is rewritten every step.
- psycopg: `autocommit=True`, `row_factory=dict_row`, pool, `LANGGRAPH_STRICT_MSGPACK=true`.
- Trade-off vs SQLite: requires a running Postgres, but matches the intended architecture.

---

## ADR-006 — RBAC enforced in code at the tool boundary (defense in depth)
**Status:** Accepted

**Decision.** Authorization is enforced deterministically in code, never by the LLM:
1. Gate which tools are bound to the agent per role.
2. Re-check permission **inside** each tool at execution; return a structured denial
   `ToolMessage` so the LLM self-corrects.
3. Inject `access_level`/`department` retrieval filters from the authenticated identity.
4. Never expose tokens or role rules in prompts.

Roles: **Viewer** (chat + search), **Analyst** (+ analytics + MCP tools),
**Administrator** (all tools).

**Alternatives.** Prompt-based "you are only allowed to…"; JWT passing between agents.

**Rationale / trade-offs.**
- "Filtering lowers the probability of a bad output; capability-scoping removes the
  possibility of a bad action." A successful prompt injection still cannot trigger an
  unauthorized tool call.
- User identity/role flows through graph **state** (`user_role`, `permissions`).

---

## ADR-007 — Auth via a Keycloak-ready interface (hardcoded provider for the POC)
**Status:** Accepted

**Decision.** `authenticate(token) -> User{identity, role, permissions}` is an interface;
the POC ships a hardcoded-users provider behind it.

**Alternatives.** Keycloak/OIDC now; raw hardcoded dict with no abstraction.

**Rationale / trade-offs.** The assignment allows hardcoded users (Option A). Hiding it
behind an interface satisfies the "swap to Keycloak later" requirement without touching
the graph. Hardcoded users are demo-only.

---

## ADR-008 — Guardrails: lightweight + LLM-as-judge (no heavy ML models)
**Status:** Accepted

**Decision.** Guardrail stack = heuristic/regex prompt-injection patterns +
Pydantic validation + a retrieved-content rail + an LLM-as-judge
groundedness/citation check + a brand-safety ("Commercial Bank") prompt rail.

**Alternatives.** Llama Guard 3 / Prompt Guard models; Guardrails AI library;
NeMo Guardrails (Colang).

**Rationale / trade-offs.**
- Local, no-Docker target with no GPU → heavyweight ML guards (large downloads, slow on
  CPU) are a poor fit for the POC.
- OWASP LLM01 calls out both direct and **indirect** injection (malicious RAG/tool
  content) → we add **both** an input rail and a retrieved-content rail (highest-leverage
  architectural change).
- Hallucinated citations addressed by verifying every cited claim maps to a retrieved
  `chunk_id` before showing the answer; uncited claims dropped/flagged.
- Trade-off: heuristics catch less than tuned ML classifiers, but capability-scoping
  (ADR-006) is the structural backstop.

---

## ADR-009 — Per-user token-bucket rate limiting, storage-abstracted
**Status:** Accepted

**Decision.** Token-bucket limiter behind a storage interface: in-memory impl by default,
Redis impl enabled when `REDIS_URL` is set. Enforced as a FastAPI dependency before graph
invocation; returns HTTP 429 + `Retry-After` + `X-RateLimit-*`.

**Alternatives.** Fixed-window/leaky-bucket; always-Redis; no limiting.

**Rationale / trade-offs.** Token bucket supports bursts + steady refill and is the
industry standard (AWS/NGINX/Stripe variants). The logic is identical across stores; only
the storage layer changes — so single-instance dev stays simple while multi-instance is
one env var away. Configurable capacity/refill per requirement.

---

## ADR-010 — Python Analysis Tool in a resource-limited subprocess
**Status:** Accepted

**Decision.** The Python Analysis Tool executes in a subprocess with no network, CPU/
memory/time caps, and an allowlist (pandas, statistics).

**Alternatives.** Docker/E2B sandbox; `RestrictedPython`; in-process `exec`.

**Rationale / trade-offs.** No-Docker target rules out Docker-in-Docker; in-process `exec`
of generated/plan code is unsafe. Subprocess isolation is a reasonable POC middle ground.
Explicitly documented as **POC-grade, not production-hardened**.

---

## ADR-011 — Streaming via FastAPI SSE driven by `astream_events(v2)`
**Status:** Accepted

**Decision.** `/chat` returns `StreamingResponse(media_type="text/event-stream")` driven by
`graph.astream_events(version="v2")`, emitting answer tokens (`on_chat_model_stream`) and
node/tool/retrieval/validation events (incl. custom `get_stream_writer()` events) for the
Activity Panel.

**Alternatives.** WebSocket; polling; non-streaming JSON.

**Rationale / trade-offs.** SSE is simple, proxy-friendly, and one stream can feed both the
answer column and the Activity Panel. Streamlit reads one SSE stream and updates two regions
incrementally (mitigates Streamlit's non-async rerun model). Python ≥3.11 required for
ContextVar stream-writer propagation across async tasks.

---

## ADR-012 — Tooling: uv + Python 3.11+; minimal Streamlit UI
**Status:** Accepted

**Decision.** Dependency/env management via `uv`, target Python 3.11+. Streamlit UI kept
functional and transparent (no premium CSS).

**Alternatives.** pip+venv / poetry; premium custom-CSS or React component UI.

**Rationale / trade-offs.** `uv` is fast and reproducible. The requirement explicitly states
"UI beauty is not important; focus on functionality and transparency," so effort goes into
the Activity Panel transparency, not styling. (This intentionally diverges from
`research.md`, which over-emphasized a premium UI.)

---

## ADR-013 — Synthetic data pre-generated and committed; Docker Compose as deliverable
**Status:** Accepted

**Decision.**
- Generate ~60–120 synthetic docs once (incidents/architecture/runbooks/specs + a
  payment-failure cluster with shared root causes for the RLM demo), commit as JSON,
  ingest idempotently at setup.
- Ship a full `docker-compose.yml` (api+ui+postgres+redis) as a **deliverable artifact**,
  but the graded run path is local.

**Alternatives.** Generate data at runtime via LLM; no compose file; full containerized run.

**Rationale / trade-offs.** Committed data = reproducible + cheap + deterministic RLM demo.
Compose covers the bonus/deliverable without making containers the primary (graded) path,
matching the "no Docker" runtime choice.

---

## Open assumptions (locked, won't re-ask)
- Local Postgres running and Pinecone project reachable before `scripts/ingest.py`.
- OpenRouter/Pinecone/LangSmith API keys provisioned; no Cohere key.
- Ingestion is idempotent (safe re-runs).
- Subprocess sandbox is POC-grade isolation.
- "Commercial Bank" branding implies conservative brand-safety guardrails.
</CodeContent>
<parameter name="EmptyFile">false
