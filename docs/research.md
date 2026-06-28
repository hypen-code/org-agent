# Enterprise AI Assistant — Production-Leaning POC Architecture & Implementation Guide

## TL;DR
- Build a FastAPI (async) + LangGraph supervisor multi-agent backend with Pinecone hybrid retrieval, Postgres checkpointing, and a premium custom-CSS Streamlit UI that streams both the answer and a live Agent Activity Panel; the single highest-leverage design decision is **defense-in-depth tool RBAC enforced in code at the tool boundary** (not by the LLM) plus a **groundedness/citation check** before any answer is shown.
- Use **Gemini 3 Flash** as the primary model via `litellm` with the model string `openrouter/google/gemini-3-flash` (OpenRouter gateway) — it "outperforms 2.5 Pro while being 3x faster… at a fraction of the cost" ($0.50/1M input, $3/1M output) — with **Gemini 2.5 Flash** ($0.30/$2.50) as the cheap fallback via LiteLLM's native fallback list; reserve a Pro-tier model only for the Research/RLM root planner.
- Implement the RLM as a faithful depth-1 "context-as-a-REPL-variable" pattern (root planner writes Python search/decompose plans, spawns sub-agent map-reduce over Pinecone batches, aggregates) — this satisfies the RLM requirement without loading whole documents into context and maps cleanly onto your LangGraph Research Agent.

## Key Findings

### Model selection (LiteLLM → OpenRouter → Gemini)
- As of mid-2026 the Gemini family spans 2.5 (GA, cheapest), 3 Flash (Dec 2025, GA, the value sweet spot), 3.1 Flash Lite (preview, fastest), and 3.1/3.5 Pro (premium reasoning). Per Google's launch blog, **Gemini 3 Flash** "outperforms 2.5 Pro while being 3x faster (based on Artificial Analysis benchmarking) at a fraction of the cost," is "priced at $0.50/1M input tokens and $3/1M output tokens," scores 78% on SWE-bench Verified and 90.4% on GPQA Diamond, and "uses 30% fewer tokens on average than 2.5 Pro." This makes it the best default for a low-latency/high-quality assistant. Gemini 2.5 Flash (which "arrived in June 2025 at $0.30 per million input tokens and $2.50 for output") remains the cost-optimal fallback.
- **Recommended:** primary `openrouter/google/gemini-3-flash`; fallback `openrouter/google/gemini-2.5-flash`; RLM/Research root planner `openrouter/google/gemini-3-pro` (or 3.1 Pro). Verify exact OpenRouter model slugs at request time — they move fast.
- **Critical risk found:** there is a documented LiteLLM bug (issue #21041) where `gemini-3-flash` streaming with tool calls returns `finish_reason="stop"` instead of `"tool_calls"` when calling Gemini directly via Google AI Studio — **but OpenRouter correctly transforms this**. This is a concrete reason your chosen LiteLLM→OpenRouter→Gemini path is actually *safer* for tool-calling than the native Google path. Document this as a rationale.
- The LiteLLM model string for OpenRouter is `openrouter/<provider>/<model>` and "LiteLLM supports ALL OpenRouter models." Set `OPENROUTER_API_KEY`. Streaming uses `stream=True`; tool/function calling uses the OpenAI-format `tools=[...]` schema. LiteLLM maps OpenAI `reasoning_effort` to Gemini's `thinkingLevel`.
- Trade-off: LiteLLM→OpenRouter→Gemini adds one network hop vs the native Google API (extra ~50–150ms typically) but buys provider failover, unified OpenAI-format tool calling, the finish_reason fix, and one-line model swaps. For a POC this is the right trade.

### LLM orchestration (LangGraph + Deep Agents)
- LangChain now officially recommends the **supervisor-via-tools pattern** (handoff tools) over the older `langgraph-supervisor` library for most cases ("We now recommend using the supervisor pattern directly via tools rather than this library"), though `create_supervisor()` still works and is fine for a POC. Supervisor cost is ~3x a single agent (every routing turn is a full LLM call) — use a cheaper model for workers and a stronger one for the supervisor.
- **Deep Agents** (`deepagents`, `create_deep_agent`) is the "batteries-included" harness the assignment references ("LangGraph (Deep agents)"). It provides planning, a virtual filesystem, sub-agent spawning, and HITL via `interrupt_on`, returns a `CompiledStateGraph`, and supports `model="google_genai:gemini-3.5-flash"`-style strings. It follows a "trust the LLM" model — "Enforce boundaries at the tool/sandbox level, not by expecting the model to self-police." Recommended approach: use Deep Agents for the Research/RLM agent (sub-agent spawning + planning + filesystem map-reduce) and a hand-built `StateGraph` supervisor for the top level so you control state and observability.
- Set `recursion_limit` (default ~25) and a `turn` counter in state with a hard-stop edge to prevent supervisor routing loops (the common failure mode is a router that keeps emitting a worker name instead of FINISH).

### RLM (Recursive Language Model) — concept and faithful simplified implementation
- RLM is from the Dec 2025 MIT CSAIL paper "Recursive Language Models" (arXiv:2512.24601, Zhang, Kraska, Khattab). Core idea: instead of stuffing a huge document into context, the **prompt/context is stored as a variable in a Python REPL environment**; the **root LM (depth 0) sees only metadata** about the context (length, short prefix, how to access it), writes Python to peek/grep/chunk/partition it, and **recursively calls an LM (depth 1)** over sub-chunks, aggregating results. It "replaces the canonical `llm.completion(prompt, model)` call with a `rlm.completion(prompt, model)` call." Per the abstract, RLMs "handle inputs up to two orders of magnitude beyond model context windows."
- **Formal control flow (Algorithm 1):** `InitREPL(prompt=P)` → add a `sub_RLM` function → loop: the root LLM emits code, the REPL executes it, **only constant-size stdout metadata (a short prefix + length) re-enters the root's history** ("this is key: it forces M to rely on variables and sub-calls to manage long strings instead of polluting its window"); iteration stops when a `Final` REPL variable is set.
- Reference implementation: official repo `github.com/alexzhang13/rlm`, PyPI package `rlms` (`from rlm import RLM`; `RLM(backend="openai", backend_kwargs={"model_name": "..."}).completion(prompt).response`; requires Python 3.11+; supports `local`/`docker`/`e2b`/etc. REPL environments). **All reported experiments use recursion depth = 1.** Models: OOLONG used GPT-5-mini for both root and sub-calls; BrowseComp-Plus used GPT-5 as root and **GPT-5-mini for sub-calls (asymmetric — strong planner, cheap workers)**. Note: the public `rlms==0.1.1` had a known context-overflow bug (reported in arXiv:2604.05114).
- Headline results (arXiv:2512.24601 abstract, verbatim): RLMs "dramatically outperform the quality of vanilla frontier LLMs and common long-context and coding scaffolds (e.g., on GPT-5 by a median across the evaluated benchmarks of 26% against compaction, 130% against CodeAct with sub-calls, and 13% against Claude Code)." On OOLONG at 132k tokens, RLM(GPT-5-mini) beat GPT-5 by ~34 points (~114%) at comparable per-query cost; RLM(GPT-5) was the only system to maintain near-perfect BrowseComp-Plus performance at 1000 documents.
- **Faithful simplified version for this POC:** model the Research Agent as a depth-1 RLM. The root planner (Gemini 3 Pro) receives the query + *metadata* about the candidate document set (counts, departments, doc_types, date ranges from Pinecone metadata) — never the full docs. It emits a Python-expressible "search plan" (filters, sub-queries, batch boundaries). A sub-agent (Gemini 3 Flash) runs map over batches (each batch = a Pinecone metadata-filtered hybrid query → targeted chunk retrieval → extract/summarize), results land in state variables (not auto-injected into the root context), and a reduce step aggregates. Use a sandboxed Python executor for any plan code. Cap recursion depth at 1–2 and batch count for cost.
- Worked example — "Summarize all outage reports related to payment failures during the last year and identify recurring root causes":
  1. Supervisor routes to Research Agent (RLM root).
  2. Root queries Pinecone metadata only: `document_type=incident_report`, `created_date >= now-365d`, semantic filter "payment failure" → gets N matching doc IDs + metadata (no bodies).
  3. Root generates a plan: partition N incidents into batches of ~8; for each batch, sub-query "extract failure mode, root cause, affected service, resolution."
  4. Map: spawn sub-agent calls (Gemini Flash) per batch, each doing a targeted hybrid Pinecone retrieval of just those incidents' chunks and returning structured JSON.
  5. Reduce: aggregate root-cause tags, cluster recurring causes (Python Analysis Tool does the counting/grouping), produce ranked recurring root causes with citations.
  6. Response Agent formats, citation-checks, streams.

### Retrieval architecture (Pinecone hybrid + rerank)
- Pinecone supports hybrid (dense + sparse) in 2026 via: (a) a **single sparse-dense index** with `alpha` weighting (dotproduct metric) where you pass both `vector` and `sparse_vector`; or (b) **separate dense + sparse indexes** merged client-side; or (c) **"cascading retrieval"** — dense + sparse retrieved in parallel (e.g., 100 each) then a reranker collapses to ~10–20. Pinecone's cascading-retrieval research reports that "on TREC using rerankers increase performance by up to 48% with an average improvement of 24% over dense vector search," and that combining dense and sparse with a reranker on BEIR "delivers an average improvement of 12% over dense or sparse retrieval alone, and 8% better than score fusion."
- **Recommended for POC:** use Pinecone **integrated inference** with `create_index_for_model` and the hosted embedding model **`llama-text-embed-v2`** (NVIDIA, built on Llama-3.2-1B, 1024–2048 dims) for dense, plus a sparse index using **`pinecone-sparse-english-v0`** for keyword. Per Pinecone, llama-text-embed-v2 has "p99 latencies 12x faster than OpenAI Large… maximum latency of 408ms compared to OpenAI's models which spike to 1420ms (small) and 7716ms (large)," priced "at $0.16/1M tokens with 5M free tokens per month for Starter Tier users." The sparse model "outperforms BM25 by up to 44% (average 23%) NDCG@10 on… TREC Deep Learning Tracks and up to 24% (8% on average) on BEIR" and is "built on the innovations of the DeepImpact architecture." Combine via cascading retrieval + a reranker (**`cohere-rerank-3.5`**, ~$0.001/search, or `bge-reranker-v2-m3`). This keeps embedding + rerank inside one Pinecone API and minimizes ops.
- Important gotcha (Pinecone docs): when one index stores both dense and sparse, "BM25 scores and pinecone-sparse-english-v0 sparse-weight outputs are not normalized to the dense vector range (cosine [-1,1])… Without explicit weighting, the sparse component dominates." Apply the `hybrid_score_norm` query-time pattern / `alpha`. Use **RRF (k=60 default)** for rank fusion if merging client-side; reranking is the higher-precision second stage on top.
- Chunking enterprise docs (policies, runbooks, incident reports): structure-aware chunking ~400–500 tokens (llama-text-embed-v2's recommended chunk size) with parent-child / section-header retention; keep `{department, document_type, access_level, created_date}` on every chunk's metadata for filtering + RBAC.

### Memory (short-term vs long-term)
- **Short-term (thread/checkpoint):** LangGraph `AsyncPostgresSaver` (`langgraph-checkpoint-postgres` v3.1.0) persists state per `thread_id` after every node; this is conversational memory within a session. Tables created by `.setup()`: `checkpoints` (JSONB `checkpoint` column + metadata + `thread_id`), `checkpoint_blobs` (large values as BYTEA, e.g., message lists), `checkpoint_writes` (intermediate writes), `checkpoint_migrations`.
- **Long-term (cross-session, semantic):** LangGraph **Store** interface (`InMemoryStore` for dev, Postgres-backed store for prod) holds user preferences/topics keyed outside the thread. Compile the graph with both `checkpointer=` and `store=`.
- JSONB efficiency: keep large artifacts (PDFs, big result sets) OUT of state — store a reference/URL and keep state lean to avoid checkpoint bloat (state is rewritten every step; a 50MB PDF over 10 steps writes 500MB). Add your own `threads` table (user_id, title, summary) for fast conversation-list previews.
- psycopg gotchas: pass `autocommit=True` and `row_factory=dict_row`; use a connection pool; set `LANGGRAPH_STRICT_MSGPACK=true` to restrict checkpoint deserialization to known-safe types.

### Tools (Knowledge Search, MCP, Python Analysis)
- **MCP server:** build with `FastMCP` (`from mcp.server.fastmcp import FastMCP`; `@mcp.tool()`; `mcp.run(transport="streamable-http")` for a networked server; `stdio` for local). Expose dummy enterprise data: employee directory, service catalog, incident records.
- **Consuming MCP in LangGraph:** `langchain-mcp-adapters` (v0.3.0, Jun 2026) via `MultiServerMCPClient({...}).get_tools()` → returns LangChain `BaseTool`s. Use `transport="streamable_http"` for the networked server; `tool_interceptors` give middleware to inject user identity/permissions and enforce RBAC at the MCP boundary. (The docs explicitly warn against stdio in web-server contexts.)
- **Knowledge Search Tool:** an `async` tool wrapping the Pinecone hybrid+rerank pipeline, with `access_level`/`department` metadata filters injected from the authenticated user (never from the LLM).
- **Python Analysis Tool:** sandboxed execution. Use `RestrictedPython` (the `rlms` reference uses it) or, better for a POC demo, a Docker/subprocess sandbox with no network, CPU/memory/time limits, and an allowlist of libs (pandas, statistics). Never `exec` untrusted code in-process for production.

### Observability (LangSmith — mandatory)
- Set `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY=...`, `LANGSMITH_PROJECT=...` (older alias `LANGCHAIN_TRACING_V2`). LangGraph auto-traces the whole graph; every node, LLM call, tool call, and retrieval appears as a nested run tree (e.g., `router → retriever → grader → answer`, each LLM call with token counts/latency). Wrap any non-LangChain custom functions with `@traceable`. Tag runs (feature, user cohort, prompt version) for filtering. For the demo, open the trace tree showing supervisor → retrieval → research → response with per-node metrics.

### Security & guardrails
- OWASP LLM01:2025 distinguishes **direct** injection (user overrides system prompt → defend with input classifiers like Llama Guard 3 / Prompt Guard, length/format validation) and **indirect** injection (malicious content in retrieved RAG chunks/tool results → defend with a **retrieval rail** that inspects chunks before they enter context). Per OWASP, "while techniques like Retrieval Augmented Generation (RAG) and fine-tuning aim to make LLM outputs more relevant and accurate, research shows that they do not fully mitigate prompt injection vulnerabilities," and indirect injection is the higher-risk subtype in enterprise deployments. Adding both an input rail and a retrieved-content rail is "the single highest-leverage architectural change for agentic systems."
- Library options: **NeMo Guardrails** (dialogue/topic rails), **Guardrails AI** (structured output validation, RAIL specs, groundedness validators like Bespoke MiniCheck), **Llama Guard 3 / Prompt Guard**, **LLM Guard**, **Lakera Guard**. For a bank ("Commercial Bank") add brand-safety/topicality rails (refuse off-topic, no financial advice beyond scope).
- **Hallucinated citations:** verify groundedness before showing the answer — every cited claim must map to a retrieved chunk ID; drop/flag uncited claims (AlignScore / MiniCheck-style fact-check, or a cheap LLM-as-judge "is this supported by the context?" pass). This directly addresses the "hallucinated citations" guardrail.
- **Capability scoping beats filtering:** the most important guardrail is structural — scoped tool permissions so even a successful injection cannot trigger an unauthorized tool call, plus a hard gate on sensitive actions. "Filtering lowers the probability of a bad output; capability-scoping removes the possibility of a bad action."

### AuthZ / RBAC (Viewer / Analyst / Administrator)
- Roles: Viewer = chat + search only; Analyst = search + analytics + MCP tools; Administrator = all tools. **Enforce in code at the tool boundary, never via the LLM.** Pass user identity/role through graph **state** (e.g., `user_role` field) and check it in a tool wrapper/decorator before execution; return a structured error ToolMessage on denial (the LLM reads it and self-corrects). A demonstrated pattern: a tool-level firewall intercepts the call, evaluates the policy deterministically (e.g., refund amount ≤ limit), blocks, and feeds the denial back into LangGraph state as a ToolMessage so the model self-corrects — "You don't need complex JWTs passed between agents. You just need a robust, programmatic firewall firmly attached to the tools themselves."
- Defense in depth: (1) gate which tools are even bound to the agent per role; (2) re-check permission inside each tool at execution; (3) inject metadata filters (access_level) into retrieval from the authenticated identity; (4) never expose tokens/role rules in prompts. LangGraph's own auth model supports this with `@auth.authenticate` returning `{identity, is_authenticated, permissions, role}` and `@auth.on.*` handlers raising 403 on missing permissions. For the "swap to Keycloak later" requirement, hide auth behind an interface (`authenticate(token) -> User{identity, role, permissions}`) so the hardcoded dict can be replaced by Keycloak/OIDC without touching the graph.

### Rate limiting (token bucket, per-user)
- Token bucket: bucket holds `capacity` tokens (burst), refills at `refill_rate`/sec; each request consumes a token. **Async implementation** uses `asyncio.Lock` per-key; per-user buckets keyed by user id. In-memory dict for single instance; **Redis-backed** (atomic Lua / `RedisTokenBucket`) for multi-instance ("the Token Bucket logic stays the same — only the storage layer changes"). Configurable thresholds; return HTTP 429 with `Retry-After` and `X-RateLimit-*` headers; graceful JSON error. Enforce as a FastAPI dependency before graph invocation. (AWS API Gateway, NGINX, and Stripe all use token-bucket variants.)

### Error handling / graceful degradation
- **LLM failures:** LiteLLM `fallbacks=[...]` (Gemini 3 Flash → 2.5 Flash), `num_retries` with exponential backoff, `context_window_fallbacks` for long inputs, and a cooldown system that temporarily disables failing deployments. Note a known gap: streaming fallbacks may not trigger if the error arrives in the first chunk after a 200 — wrap streaming in a client-side inspector that checks the first N chunks.
- **Vector DB failures:** retry with backoff; degrade to sparse-only or cached results; circuit breaker (PyBreaker) to stop hammering an unhealthy Pinecone.
- **MCP/tool failures & timeouts:** per-tool timeouts (`withConfig({timeout})` / RunnableConfig), circuit breaker per tool, structured error ToolMessage so the agent can route around it.
- **Invalid requests:** Pydantic validation at the FastAPI boundary.
- Patterns: retries (transient errors), fallbacks (provider down), circuit breakers (systemic failure — "prevent a bad situation from spiraling further") — layered, not interchangeable.

### Async engineering & streaming
- FastAPI fully async: async endpoints, async retrieval, async tool execution. Stream with `StreamingResponse(generator(), media_type="text/event-stream")` (SSE). Drive it from LangGraph `astream_events(version="v2")` — emit `on_chat_model_stream` for answer tokens and node/tool events (`on_tool_start/end`, custom `get_stream_writer()` events) for the Agent Activity Panel.
- **Structured logging:** `structlog` with automatic context binding (request_id, user_id, session_id, thread_id) on every log line; JSON renderer in prod.
- Use Python ≥ 3.11 to avoid ContextVar issues propagating the stream writer across async tasks. For scale, decouple via Celery+Redis (out of scope for a 1-week POC; note as future work).

### Premium Streamlit UI
- Base on `st.chat_message` + `st.chat_input` + `st.write_stream` (typewriter streaming). Achieve a hand-crafted premium look with: a custom theme (`.streamlit/config.toml` brand palette + fonts), injected custom CSS via `st.markdown(unsafe_allow_html=True)` targeting `data-testid` selectors (e.g., `stChatInput`, `stChatMessage`) for rounded inputs, card shadows, brand colors; custom avatars; a fixed bottom input.
- For a truly bespoke chat window or richer interactivity, drop to a **Streamlit Custom Component v2** (`st.components.v2.component`, bi-directional HTML/CSS/JS or a React component).
- **Agent Activity Panel:** consume the FastAPI SSE stream in Streamlit; render LangGraph node transitions, tool calls, retrieval status, memory updates, and validation results in a side panel / `st.status` blocks, live, while the answer streams in the main column. Concurrency caveat: Streamlit reruns top-to-bottom and isn't natively async — read the SSE stream incrementally and update two regions (panel + answer); keep state in `st.session_state`. A working reference pattern is `LangGraph → FastAPI (SSE) → Streamlit`.

## Details

### Target architecture (component + flow)
```
Streamlit (premium UI: chat + Agent Activity Panel)
   │  HTTPS (SSE stream in)            ▲ login (hardcoded users→roles, Keycloak-ready interface)
   ▼                                   │
FastAPI (async)
   ├─ Auth dependency  → User{identity, role, permissions}
   ├─ Token-bucket rate limiter (per-user; in-mem dev / Redis prod) → 429 + Retry-After
   ├─ Pydantic validation + input guardrail (prompt-injection classifier)
   ├─ structlog (request_id/user_id/thread_id bound)
   └─ /chat (POST) → StreamingResponse(text/event-stream)
          │  graph.astream_events(v2)
          ▼
LangGraph Supervisor StateGraph  (checkpointer=AsyncPostgresSaver, store=Postgres/InMemory)
   ├─ Supervisor (intent, decompose, route; Gemini 3 Flash/Pro via LiteLLM→OpenRouter)
   ├─ Retrieval Agent → Knowledge Search Tool → Pinecone hybrid+rerank (metadata RBAC filter)
   ├─ Research Agent (Deep Agents / RLM depth-1: plan → map sub-agents → reduce)
   ├─ Tools: MCP (FastMCP: employees/services/incidents), Python Analysis (sandboxed)
   ├─ HITL interrupt() node before sensitive/admin actions
   └─ Response Agent (final answer + groundedness/citation check) → stream
          │
          ├─ Pinecone (dense llama-text-embed-v2 + sparse pinecone-sparse-english-v0
          │            + cohere-rerank-3.5; namespaces by access_level/department)
          ├─ Postgres (checkpoints/blobs/writes + threads + long-term store + users)
          └─ LangSmith (traces every node/tool/retrieval)
```
**Typical query flow:** login → rate-limit check → validate + input rail → supervisor classifies intent → routes to Retrieval Agent → Knowledge Search Tool runs Pinecone hybrid query with `access_level`/`department` filter from the user's role → cascading retrieval + rerank → retrieved-content rail inspects chunks → Response Agent drafts → citation/groundedness check → stream answer + activity panel → checkpoint saved.

**RLM query flow:** as in the worked example above — metadata-only planning, map over Pinecone-filtered batches via sub-agents, Python Analysis reduce, cited synthesis.

### LangGraph graph design
**Shared state (TypedDict):**
```python
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    user_id: str
    user_role: str                 # Viewer | Analyst | Administrator — drives tool gating
    permissions: list[str]
    intent: str | None
    plan: list[dict] | None        # RLM/research decomposition
    retrieved: list[dict]          # chunks w/ ids+metadata for citation check
    sub_results: Annotated[list, operator.add]   # map-reduce reducer
    validation: dict | None        # groundedness/citation results
    turn: int                      # loop guard
    activity: Annotated[list, operator.add]      # events for UI panel
```
- **Nodes/agents:** supervisor, retrieval_agent, research_agent (RLM), tool nodes (knowledge_search, mcp_*, python_analysis), hitl_approval, response_agent.
- **Edges/handoffs:** START→supervisor; supervisor→(conditional)→retrieval/research/response; workers→supervisor (handoff tools) or `create_forward_message_tool` to forward a worker answer directly; sensitive tool → hitl_approval (interrupt) → resume; response_agent→END. Hard-stop edge if `turn > MAX_TURNS`.
- **Checkpointing:** `AsyncPostgresSaver` after every node, keyed by `thread_id`; long-term `store` for cross-session memory.
- **HITL:** `interrupt()` (or Deep Agents `interrupt_on={"admin_tool": True}`) before admin/sensitive actions; resume with `Command(resume=...)`; requires a persistent checkpointer. For parallel research, `Command(goto=[Send("sub_researcher", {...}) for q in sub_queries])` fans out workers (map) with a reset-aware reducer (reduce).
- **Observability hooks:** LangSmith auto-traces; custom `get_stream_writer()` events for the activity panel attach at each node.

### Recommended libraries / versions / model strings (verify — fast-moving)
- LLM access: `litellm` (use a recent stable; Gemini 3.x has day-0 support). Model strings: primary `openrouter/google/gemini-3-flash`, fallback `openrouter/google/gemini-2.5-flash`, RLM root `openrouter/google/gemini-3-pro`. Env: `OPENROUTER_API_KEY`.
- Orchestration: `langgraph` (latest 0.x/1.x), `deepagents`, optionally `langgraph-supervisor`.
- Persistence: `langgraph-checkpoint-postgres==3.1.0`, `psycopg[binary,pool]`.
- Retrieval: `pinecone` + `pinecone-plugin-records` (integrated inference); embed `llama-text-embed-v2`, sparse `pinecone-sparse-english-v0`, rerank `cohere-rerank-3.5`.
- MCP: `mcp` (FastMCP), `langchain-mcp-adapters==0.3.0`.
- Observability: `langsmith`.
- Guardrails: choose 1–2 of `guardrails-ai`, `nemoguardrails`, `llm-guard`; plus a prompt-injection classifier (Prompt Guard / Llama Guard 3).
- API/UI/infra: `fastapi`, `uvicorn`, `structlog`, `streamlit`, `redis` (rate limit), `pybreaker` (circuit breaker), `restrictedpython` or Docker sandbox for the analysis tool.

### Pinecone index/config design
- **Embedding + dense index:** `create_index_for_model(model="llama-text-embed-v2", cloud="aws", region="us-east-1", ...)`, metric dotproduct/cosine; serverless.
- **Sparse:** sparse index with `pinecone-sparse-english-v0` (or BM25 sparse vectors), enabling keyword/entity matching.
- **Hybrid:** cascading retrieval (dense + sparse in parallel → rerank with cohere-rerank-3.5 to top ~10–20) OR a single sparse-dense index with `alpha` + `hybrid_score_norm`.
- **Namespaces:** key by `access_level` (and/or `department`) so a Viewer query only ever searches the `public`/low-sensitivity namespaces — namespace selection becomes a first-class RBAC control in addition to metadata filtering.
- **Metadata filtering for RBAC:** every query injects `{"access_level": {"$lte": user_level}, "department": {"$in": user_departments}}` from the authenticated identity.
- **Metadata schema per chunk:** `{department, document_type, access_level, created_date, source_doc_id, chunk_id}`.

### Sample/synthetic data design
- ~60–120 docs across 4 types with `{department, document_type, access_level, created_date}`:
  - **incident_reports** (Payments, Infra, Security depts; access_level internal/confidential; dated across the last 12 months; include a cluster of payment-failure outages for the RLM demo with shared root causes like "DB connection pool exhaustion," "upstream gateway timeout," "expired TLS cert").
  - **architecture_docs** (system designs, data flows).
  - **runbooks** (operational procedures; e.g., "payment gateway failover").
  - **product_specs** (features, SLAs).
- Generate with an LLM into structured JSON, vary access_level (public/internal/confidential/restricted) to exercise RBAC, and embed via Pinecone integrated inference.

## Recommendations
Build order optimized for the eval weights (Agent Architecture 20, RAG 15, LangGraph 15, RLM 10, Security 10, Observability 10, Async 5, RBAC 5, Code 5, Docs 5):

1. **Day 1 — Foundations & spine (high ROI across weights).** Docker Compose (FastAPI + Streamlit + Postgres + Redis). Wire LiteLLM→OpenRouter→Gemini 3 Flash with a smoke test of streaming + tool calling. Turn on LangSmith env vars from the first commit (Observability is "free" once wired and worth 10%). structlog with bound context. Hardcoded-auth interface + role model.
2. **Day 2 — LangGraph supervisor + agents (20% + 15%).** Build the StateGraph: supervisor + retrieval + research + response, handoff edges, `turn` guard, `AsyncPostgresSaver` checkpointing, `astream_events` → SSE. This is the biggest single weight bucket.
3. **Day 3 — RAG on Pinecone (15%).** Create dense+sparse indexes, ingest synthetic data with metadata, implement the Knowledge Search Tool with hybrid + cohere rerank + RBAC metadata filter + namespaces. Add the retrieved-content guardrail + citation check here (cross-counts toward Security).
4. **Day 4 — RLM (10%) + Tools.** Implement the depth-1 RLM Research Agent (metadata planning → map sub-agents → Python-Analysis reduce). Build the FastMCP server (employees/services/incidents) + `langchain-mcp-adapters`. Sandboxed Python Analysis Tool. Run the payment-failure example end to end.
5. **Day 5 — Security, RBAC, resilience (10% + 5%).** Tool-boundary RBAC firewall + per-tool gating by role; input prompt-injection rail; brand-safety rail; LiteLLM fallbacks + retries + circuit breakers; token-bucket rate limiter; HITL `interrupt()` before admin actions.
6. **Day 6 — Premium UI (supports Code/Docs + demo impact).** Custom CSS/theme, avatars, live Agent Activity Panel streaming node/tool/retrieval/validation events alongside the answer.
7. **Day 7 — Polish, docs, demo script (Docs 5% + Code 5%).** README with architecture diagram, assumptions, trade-offs; record the RLM demo; clean exception handling.

**If time runs short, cut in this order:** long-term semantic memory → feedback loop → React custom component (keep CSS-themed Streamlit) → Redis (use in-memory rate limiter/circuit state) → reduce the guardrail stack to input rail + citation check only. **Never cut:** the supervisor graph, Pinecone hybrid retrieval, the RLM demo, tool-boundary RBAC, and LangSmith tracing — these are the highest-weighted/most-scrutinized.

**Benchmarks/thresholds that change the plan:** if p50 end-to-end latency > ~4s, drop the rerank top-k, switch the supervisor to Gemini 3 Flash (not Pro), and cache embeddings; if the monthly cost projection is the binding constraint, move all workers to Gemini 2.5 Flash and reserve any Pro model strictly for the RLM root planner; if tool-calling reliability through OpenRouter degrades, pin a known-good OpenRouter Gemini slug and add a non-streaming fallback path for tool turns.

## Caveats & risks (call these out explicitly in the demo)
- **Model names move fast.** Verify the exact OpenRouter Gemini slugs and LiteLLM version at build time; Gemini 3.1/3.5 Flash and Flash-Lite tiers exist but at higher price or preview status — Gemini 3 Flash is the documented GA value pick.
- **LiteLLM streaming + tool calling:** known finish_reason bug on the native Google path (fixed via OpenRouter); known streaming-fallback gap if errors arrive mid-stream. Mitigate with OpenRouter routing + a non-streaming tool path + client-side stream inspection.
- **Pinecone hybrid score normalization:** sparse can dominate dense if unnormalized; apply `hybrid_score_norm`/alpha and prefer cascading-retrieval + rerank. Rerank adds cost/latency (~+100ms, ~$0.001/search) — measure whether it earns its slot (it helps when recall is high but precision is low; it cannot rescue low recall).
- **Streamlit concurrency:** streaming the answer and the activity panel simultaneously fights Streamlit's rerun model; mitigate by reading one SSE stream and updating two regions incrementally, Python ≥3.11, and keeping state in `st.session_state`. A custom React component is the escape hatch if it feels janky.
- **RLM scope:** this is a faithful *simplified* depth-1 RLM (the paper's reported experiments are also depth-1), not the full `rlms` package (which had a context-overflow bug at v0.1.1); cost/runtime of recursive sub-calls is hard to bound — cap batch count and depth, and surface estimated cost in the activity panel.
- **Supervisor cost:** multi-agent is ~3x single-agent token cost; use cheap workers and a strong supervisor only where routing accuracy matters.
- **Sandboxed Python is a real attack surface:** never `exec` untrusted plan code in-process for anything beyond the POC; use Docker/subprocess isolation with no network and resource caps.
- **Assumptions to state in the demo:** single-instance POC (in-memory fallbacks acceptable); synthetic data only; hardcoded users are demo-only and the auth interface is Keycloak-ready; LangSmith/OpenRouter/Pinecone/Cohere API keys provisioned; "Commercial Bank" branding implies conservative brand-safety guardrails.