# Functionality — org-agent

> Companion docs: [`architecture.md`](./architecture.md), [`decisions.md`](./decisions.md),
> [`research.md`](./research.md), [`requirement.txt`](./requirement.txt).

This document describes **what the system does** from a user/feature perspective, and maps
each feature to the assignment requirements and evaluation criteria.

## 1. User-facing features

### 1.1 Authentication & roles
- Login with a hardcoded user (demo). Each user maps to one role: **Viewer**, **Analyst**,
  or **Administrator**.
- Role is carried through the whole request and determines which tools and which documents
  the user can access.

| Role | Chat | Knowledge Search | Analytics / Python Analysis | MCP tools | Admin tools |
|---|---|---|---|---|---|
| **Viewer** | ✅ | ✅ | ❌ | ❌ | ❌ |
| **Analyst** | ✅ | ✅ | ✅ | ✅ | ❌ |
| **Administrator** | ✅ | ✅ | ✅ | ✅ | ✅ |

### 1.2 Chat window
- **Multi-turn conversations** with memory across turns within a session.
- **Streaming responses** (token-by-token) rendered live.
- Conversation history / thread list (each thread has a title + summary).

### 1.3 Agent Activity Panel (transparency)
Streams in real time, alongside the answer:
- **Current agent state** and **active LangGraph node**.
- **Tool calls** being executed (name + status).
- **Retrieval status** (query, filters applied, #candidates, #after rerank).
- **Memory updates** (checkpoint saved, long-term store writes).
- **Validation results** (guardrail outcomes, citation/groundedness check).
- **Final response generation**.
- For RLM queries: plan steps, batch fan-out, and an **estimated cost** indicator.

### 1.4 Feedback loop
- Thumbs up/down on each answer, persisted for answer-quality tracking (bonus feature).

## 2. Agent behaviors

### 2.1 Supervisor Agent
- Understands intent, decomposes the task, and routes to the right specialized agent.
- Enforces a `turn` loop-guard / hard stop to prevent routing loops.

### 2.2 Retrieval Agent (RAG)
- Runs **hybrid search** on Pinecone: dense (`llama-text-embed-v2`) + sparse
  (`pinecone-sparse-english-v0`) in parallel, then **rerank** (`bge-reranker-v2-m3`).
- Applies **RBAC filters** (namespace by `access_level` + metadata `access_level`/
  `department`) derived from the authenticated user — never from the LLM.
- Returns chunks with `source_doc_id` / `chunk_id` for **document attribution**.

### 2.3 Research Agent (RLM — recursive exploration)
Demonstrates Recursive Language Model concepts without loading whole documents into context:
1. **Explore** the collection via Pinecone **metadata only**.
2. **Generate a Python-based search plan** (filters, sub-queries, batch boundaries).
3. **Decompose** the task into batches.
4. **Retrieve targeted sections** per batch.
5. **Call sub-agents recursively** (depth-1 map fan-out, cheap model).
6. **Aggregate** results (Python Analysis reduce) into a cited summary.

**Worked example.** *"Summarize all outage reports related to payment failures during the
last year and identify recurring root causes."* → metadata-only planning → batched
sub-agent analysis → clustered recurring root causes (e.g. "DB connection pool
exhaustion", "upstream gateway timeout", "expired TLS cert") with citations.

### 2.4 Response Agent
- Generates the final answer, runs the **citation/groundedness check**, and streams the
  result. Every cited claim must map to a retrieved chunk; uncited claims are dropped/flagged.

## 3. Tools

| Tool | Purpose | Role gate |
|---|---|---|
| **Knowledge Search** | Hybrid Pinecone search over indexed documents with RBAC filters | Viewer+ |
| **Python Analysis** | Structured analysis on retrieved data in a sandboxed subprocess | Analyst+ |
| **MCP tools** | Query dummy enterprise data via a FastMCP server | Analyst+ |
| **Admin tools** | Sensitive/administrative actions (gated by HITL) | Administrator |

**MCP server** exposes dummy enterprise data: **employee directory**, **service catalog**,
**incident records** (transport `streamable-http`, consumed via `langchain-mcp-adapters`).

## 4. Memory

- **Short-term (within session):** LangGraph `AsyncPostgresSaver` persists state per
  `thread_id` after every node — maintains user context, previous questions, and the
  running conversation. Survives multiple turns.
- **Long-term (cross-session):** LangGraph Postgres `store` keeps user preferences/topics
  keyed outside the thread (bonus feature).
- Large artifacts are referenced, not stored in state, to keep checkpoints lean.

## 5. Security & guardrails

- **Prompt-injection protection:** input rail (heuristic/regex) against instruction
  override, data exfiltration, and tool-abuse attempts; plus a **retrieved-content rail**
  inspecting RAG chunks (indirect injection).
- **Input validation:** Pydantic validation of user requests and tool parameters; retrieved
  content validated before entering context.
- **Guardrails for:** unsafe tool execution (capability scoping + HITL), unauthorized
  access (tool-boundary RBAC), hallucinated citations (groundedness judge), invalid
  responses (schema validation).
- **Brand safety:** "Commercial Bank" persona — refuse off-topic content and out-of-scope
  financial advice.
- **HITL approval:** sensitive/admin actions pause at an `interrupt()` node for human
  approval before execution (bonus feature).

## 6. Reliability & operations

- **Rate limiting:** per-user token bucket, configurable capacity/refill, graceful 429 with
  `Retry-After`.
- **Error handling / graceful degradation:**
  - LLM failures → LiteLLM fallbacks (3-flash→2.5-flash) + retries + cooldown.
  - Vector DB failures → retry/backoff, degrade to sparse-only/cached, circuit breaker.
  - MCP/tool failures & timeouts → per-tool timeout, circuit breaker, structured error
    `ToolMessage` so the agent routes around it.
  - Invalid requests → Pydantic 422 at the API boundary.
- **Observability:** LangSmith traces every conversation, tool call, agent transition, and
  retrieval operation; structured JSON logs bound with request/user/thread context.
- **Async engineering:** async APIs, async retrieval, async tool execution, SSE streaming.

## 7. Requirement → feature traceability

| Requirement (requirement.txt) | Where it lives |
|---|---|
| Streamlit chat + streaming | §1.2 |
| Agent Activity Panel (state/node/tools/retrieval/memory/validation/response) | §1.3 |
| FastAPI async + exceptions + structured logging | §6 |
| LangGraph multi-agent (Supervisor/Retrieval/Research/Response) | §2 |
| RLM (explore→plan→decompose→retrieve→recurse→aggregate) | §2.3 |
| Hybrid retrieval (dense+sparse+ranking), Pinecone namespaces/metadata/attribution | §2.2 |
| Conversational memory (survives turns) | §4 |
| Tools: Knowledge Search, MCP, Python Analysis | §3 |
| LLM + model rationale | `decisions.md` ADR-001 |
| Observability: LangSmith (mandatory) | §6 |
| Prompt injection / input validation / guardrails | §5 |
| AuthN + RBAC (Viewer/Analyst/Administrator) | §1.1, §5 |
| Rate limiting (token bucket, per-user) | §6 |
| Error handling (LLM/VectorDB/MCP/timeout/invalid) | §6 |
| Sample documents | `data/synthetic/` (committed JSON) |

## 8. Evaluation-criteria coverage

| Area | Weight | Covered by |
|---|---|---|
| Agent Architecture | 20% | §2, architecture.md |
| RAG Design | 15% | §2.2 |
| LangGraph Usage | 15% | §2, architecture.md §5 |
| RLM Implementation | 10% | §2.3 |
| Security & Guardrails | 10% | §5 |
| Observability | 10% | §6 |
| Async Engineering | 5% | §6 |
| RBAC | 5% | §1.1, §5 |
| Code Quality | 5% | module layout, tests |
| Documentation | 5% | this doc set + README |

## 9. Bonus features included
- Multi-agent collaboration with state-based handoffs and failure handling.
- Human-in-the-loop approval node.
- Reranking layer (Pinecone hosted reranker).
- Long-term memory (Postgres store).
- Feedback loop for answer quality.
- Containerized deployment artifact (Docker Compose).
</CodeContent>
<parameter name="EmptyFile">false
