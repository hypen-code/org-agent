# Graph Report - .  (2026-06-28)

## Corpus Check
- Corpus is ~41,732 words - fits in a single context window. You may not need a graph.

## Summary
- 297 nodes · 590 edges · 27 communities (26 shown, 1 thin omitted)
- Extraction: 77% EXTRACTED · 23% INFERRED · 0% AMBIGUOUS · INFERRED: 137 edges (avg confidence: 0.78)
- Token cost: 21,290 input · 16,043 output

## Community Hubs (Navigation)
- [[_COMMUNITY_Architecture & Requirements|Architecture & Requirements]]
- [[_COMMUNITY_LLM Agents & RLM|LLM Agents & RLM]]
- [[_COMMUNITY_LangGraph & UI Flow|LangGraph & UI Flow]]
- [[_COMMUNITY_API & Persistence|API & Persistence]]
- [[_COMMUNITY_Authentication|Authentication]]
- [[_COMMUNITY_Core Config & LLM|Core Config & LLM]]
- [[_COMMUNITY_Pinecone Retrieval|Pinecone Retrieval]]
- [[_COMMUNITY_Rate Limiting|Rate Limiting]]
- [[_COMMUNITY_Guardrails|Guardrails]]
- [[_COMMUNITY_API Schemas|API Schemas]]
- [[_COMMUNITY_RBAC|RBAC]]
- [[_COMMUNITY_Synthetic Data|Synthetic Data]]
- [[_COMMUNITY_Graph Builder|Graph Builder]]
- [[_COMMUNITY_Python Analysis Tool|Python Analysis Tool]]
- [[_COMMUNITY_MCP Server|MCP Server]]
- [[_COMMUNITY_Graph State|Graph State]]

## God Nodes (most connected - your core abstractions)
1. `get_settings()` - 18 edges
2. `FastAPI` - 12 edges
3. `LangGraph supervisor multi-agent` - 11 edges
4. `response_agent()` - 10 edges
5. `RBAC` - 10 edges
6. `PineconeRetriever` - 9 edges
7. `research_agent()` - 9 edges
8. `org-agent` - 9 edges
9. `Research Agent` - 9 edges
10. `Recursive Language Model` - 9 edges

## Surprising Connections (you probably didn't know these)
- `test_viewer_research_is_downgraded_not_analytics()` --calls--> `route_from_supervisor()`  [INFERRED]
  tests/test_graph_offline.py → app/graph/nodes.py
- `test_rlm_offline_extraction_from_root_cause_pattern()` --calls--> `_extract_batch()`  [INFERRED]
  tests/test_graph_offline.py → app/graph/nodes.py
- `main()` --calls--> `configure_logging()`  [INFERRED]
  scripts/ingest.py → app/logging.py
- `main()` --calls--> `get_logger()`  [INFERRED]
  scripts/ingest.py → app/logging.py
- `test_role_permissions()` --calls--> `permissions_for()`  [INFERRED]
  tests/test_rbac.py → app/rbac.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **RAG request pipeline** — fastapi, input_guardrail, supervisor_agent, retrieval_agent, knowledge_search_tool, retrieved_content_guardrail, response_agent, citation_groundedness_check, streamlit_ui [INFERRED]
- **RLM research pipeline** — supervisor_agent, research_agent, metadata_only_planning, map_reduce_subagents, python_analysis_tool, response_agent, agent_activity_panel [INFERRED]
- **Defense-in-depth security stack** — rbac, input_guardrail, retrieved_content_guardrail, citation_groundedness_check, brand_safety_guardrail, human_in_the_loop [INFERRED]
- **Memory architecture** — postgres, async_postgres_saver, thread_memory, long_term_memory_store, feedback_loop [INFERRED]
- **LLM routing chain** — litellm, openrouter, gemini_3_flash, gemini_2_5_flash, gemini_3_pro [INFERRED]
- **Hybrid retrieval stack** — pinecone, llama_text_embed_v2, pinecone_sparse_english_v0, bge_reranker_v2_m3, namespaces_access_level, metadata_rbac_filter [INFERRED]
- **LangGraph agent team** — langgraph_supervisor_multi_agent, supervisor_agent, retrieval_agent, research_agent, response_agent, hitl_approval_node [INFERRED]
- **Requirements coverage** — requirement_doc, streamlit_chat_streaming_req, langgraph_multi_agent_req, rlm_req, hybrid_retrieval_pinecone_req, authn_rbac_req, langsmith_observability_req [INFERRED]

## Communities (27 total, 1 thin omitted)

### Community 0 - "Architecture & Requirements"
Cohesion: 0.06
Nodes (60): ADR-004: Pinecone hybrid retrieval with hosted rerank, ADR-005: Postgres persistence, ADR-006: RBAC enforced at tool boundary, ADR-007: Keycloak-ready auth interface, ADR-009: Per-user token-bucket rate limiting, ADR-010: Python Analysis in resource-limited subprocess, ADR-011: Streaming via FastAPI SSE, ADR-012: uv + Python 3.11+; minimal Streamlit (+52 more)

### Community 1 - "LLM Agents & RLM"
Cohesion: 0.15
Nodes (26): ADR-001: LLM via LiteLLM → OpenRouter → Gemini, ADR-002: LangGraph supervisor multi-agent, ADR-003: RLM as depth-1 context-as-data, ADR-008: Lightweight guardrails + LLM-as-judge, Brand-safety guardrail, Citation/groundedness check, Context-as-data, Depth-1 RLM (+18 more)

### Community 2 - "LangGraph & UI Flow"
Cohesion: 0.20
Nodes (19): activity(), emit(), token(), format_context(), knowledge_search(), _heuristic_intent(), hitl_approval(), _last_user_text() (+11 more)

### Community 3 - "API & Persistence"
Cohesion: 0.16
Nodes (16): get_graph(), _main(), configure_logging(), get_logger(), close_pool(), get_checkpointer(), get_pool(), get_store() (+8 more)

### Community 4 - "Authentication"
Cohesion: 0.16
Nodes (15): ABC, AuthProvider, AuthError, AuthProvider, make(), User, get_current_user(), Exception (+7 more)

### Community 5 - "Core Config & LLM"
Cohesion: 0.17
Nodes (12): BaseSettings, get_settings(), Settings, acompletion(), astream(), _common_kwargs(), configure_observability(), _fallbacks() (+4 more)

### Community 6 - "Pinecone Retrieval"
Cohesion: 0.16
Nodes (9): main(), to_records(), _dedupe(), dense(), get_retriever(), namespaces_for(), PineconeRetriever, _search_index() (+1 more)

### Community 7 - "Rate Limiting"
Cohesion: 0.23
Nodes (9): get_rate_limiter(), InMemoryTokenBucket, RateLimitResult, RedisTokenBucket, TokenBucket, enforce_rate_limit(), test_burst_then_deny_then_refill(), test_per_user_isolation() (+1 more)

### Community 8 - "Guardrails"
Cohesion: 0.24
Nodes (12): check_citations(), extract_citations(), GuardResult, inspect_input(), inspect_retrieved(), chat(), test_citation_check_detects_hallucination(), test_clean_input_passes() (+4 more)

### Community 9 - "API Schemas"
Cohesion: 0.24
Nodes (10): BaseModel, feedback(), health(), login(), threads(), ChatRequest, FeedbackRequest, LoginResponse (+2 more)

### Community 10 - "RBAC"
Cohesion: 0.35
Nodes (9): allowed_tools(), can_use_tool(), has_permission(), permissions_for(), test_allowed_tools_grows_with_role(), test_has_permission(), test_role_permissions(), test_unknown_tool_is_denied_fail_closed() (+1 more)

### Community 11 - "Synthetic Data"
Cohesion: 0.53
Nodes (10): _architecture(), _date(), _doc(), generate(), main(), _other_incidents(), _payment_incidents(), _policies() (+2 more)

### Community 12 - "Graph Builder"
Cohesion: 0.33
Nodes (7): build_graph(), _make_builder(), _payload(), test_qa_path_produces_answer_offline(), test_research_path_runs_offline(), test_rlm_offline_extraction_from_root_cause_pattern(), test_viewer_research_is_downgraded_not_analytics()

### Community 13 - "Python Analysis Tool"
Cohesion: 0.43
Nodes (5): run_analysis(), test_basic_computation(), test_blocked_import_fails(), test_counter_reduce(), test_timeout()

### Community 14 - "MCP Server"
Cohesion: 0.70
Nodes (4): employee_directory(), incident_records(), _match(), service_catalog()

## Knowledge Gaps
- **7 isolated node(s):** `Feedback loop`, `Human-in-the-loop`, `Python-expressible search plan`, `Metadata RBAC filter`, `Department metadata filter` (+2 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **1 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `FastAPI` connect `Architecture & Requirements` to `LLM Agents & RLM`, `API & Persistence`, `Core Config & LLM`, `Rate Limiting`, `API Schemas`?**
  _High betweenness centrality (0.348) - this node is a cross-community bridge._
- **Why does `_run_stream()` connect `API & Persistence` to `LangGraph & UI Flow`, `Core Config & LLM`?**
  _High betweenness centrality (0.107) - this node is a cross-community bridge._
- **Why does `get_settings()` connect `Core Config & LLM` to `LangGraph & UI Flow`, `API & Persistence`, `Pinecone Retrieval`, `Rate Limiting`, `API Schemas`?**
  _High betweenness centrality (0.106) - this node is a cross-community bridge._
- **Are the 16 inferred relationships involving `get_settings()` (e.g. with `get_rate_limiter()` and `acompletion()`) actually correct?**
  _`get_settings()` has 16 INFERRED edges - model-reasoned connections that need verification._
- **Are the 7 inferred relationships involving `response_agent()` (e.g. with `get_settings()` and `activity()`) actually correct?**
  _`response_agent()` has 7 INFERRED edges - model-reasoned connections that need verification._
- **What connects `Feedback loop`, `Human-in-the-loop`, `Python-expressible search plan` to the rest of the system?**
  _7 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Architecture & Requirements` be split into smaller, more focused modules?**
  _Cohesion score 0.05961538461538462 - nodes in this community are weakly interconnected._