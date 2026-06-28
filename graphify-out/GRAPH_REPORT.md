# Graph Report - .  (2026-06-28)

## Corpus Check
- Corpus is ~18,718 words - fits in a single context window. You may not need a graph.

## Summary
- 106 nodes · 112 edges · 14 communities (10 shown, 4 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 4 edges (avg confidence: 0.75)
- Token cost: ~25,000 input · ~8,000 output

## Community Hubs (Navigation)
- [[_COMMUNITY_Research Tools & RLM|Research Tools & RLM]]
- [[_COMMUNITY_graphify Pipeline|graphify Pipeline]]
- [[_COMMUNITY_Retrieval & Infrastructure|Retrieval & Infrastructure]]
- [[_COMMUNITY_LangGraph Orchestration|LangGraph Orchestration]]
- [[_COMMUNITY_FastAPI Async Backend|FastAPI Async Backend]]
- [[_COMMUNITY_Security & RBAC|Security & RBAC]]
- [[_COMMUNITY_Ponytail Core Methodology|Ponytail Core Methodology]]
- [[_COMMUNITY_Streamlit UI|Streamlit UI]]
- [[_COMMUNITY_LLM Models|LLM Models]]
- [[_COMMUNITY_Memory & Postgres|Memory & Postgres]]
- [[_COMMUNITY_Ponytail Debt Ledger|Ponytail Debt Ledger]]
- [[_COMMUNITY_Ponytail Gain Scoreboard|Ponytail Gain Scoreboard]]
- [[_COMMUNITY_Ponytail Help|Ponytail Help]]
- [[_COMMUNITY_Synthetic Data Research|Synthetic Data Research]]

## God Nodes (most connected - your core abstractions)
1. `org-agent` - 12 edges
2. `LangGraph Supervisor StateGraph` - 9 edges
3. `Research Agent` - 9 edges
4. `graphify Skill` - 7 edges
5. `FastAPI async backend` - 7 edges
6. `Guardrails` - 7 edges
7. `RBAC` - 6 edges
8. `LLM access via LiteLLM/OpenRouter/Gemini` - 6 edges
9. `Streamlit UI` - 5 edges
10. `Pinecone hybrid retrieval` - 5 edges

## Surprising Connections (you probably didn't know these)
- `Community detection` --semantically_similar_to--> `Research Agent`  [INFERRED] [semantically similar]
  .devin/skills/graphify/SKILL.md → docs/architecture.md
- `graphify query command` --semantically_similar_to--> `Knowledge Search Tool`  [INFERRED] [semantically similar]
  .devin/skills/graphify/SKILL.md → docs/architecture.md
- `graphify explain command` --semantically_similar_to--> `Response Agent`  [INFERRED] [semantically similar]
  .devin/skills/graphify/SKILL.md → docs/architecture.md
- `Over-engineering review` --semantically_similar_to--> `Repo-wide audit`  [INFERRED] [semantically similar]
  .devin/skills/ponytail-review/SKILL.md → .devin/skills/ponytail-audit/SKILL.md
- `AI Lead Technical Assessment objective` --conceptually_related_to--> `org-agent`  [EXTRACTED]
  docs/requirement.txt → docs/architecture.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **graphify pipeline components** — graphify_detection, graphify_ast_extraction, graphify_semantic_extraction, graphify_subagent_system, graphify_cache [EXTRACTED 1.00]
- **graphify output formats** — graphify_html_output, graphify_json_output, graphify_graph_report [EXTRACTED 1.00]
- **Ponytail ladder principles** — ponytail_yagni, ponytail_stdlib, ponytail_native [EXTRACTED 1.00]
- **org-agent multi-agent team** — architecture_supervisor_agent, architecture_retrieval_agent, architecture_research_agent, architecture_response_agent [EXTRACTED 1.00]
- **org-agent LLM stack** — architecture_llm_access, architecture_gemini_3_flash, architecture_gemini_2_5_flash, architecture_gemini_3_pro [EXTRACTED 1.00]

## Communities (14 total, 4 thin omitted)

### Community 0 - "Research Tools & RLM"
Cohesion: 0.16
Nodes (14): Knowledge Search Tool, MCP server, Python Analysis Tool, Research Agent, ADR-003 RLM depth-1 implementation, Knowledge Search Tool, MCP tools, Python Analysis Tool (+6 more)

### Community 1 - "graphify Pipeline"
Cohesion: 0.16
Nodes (14): AST structural extraction, Extraction cache, Community detection, File detection, GRAPH_REPORT.md, Honest audit trail, Interactive HTML visualization, GraphRAG-ready JSON (+6 more)

### Community 2 - "Retrieval & Infrastructure"
Cohesion: 0.17
Nodes (12): Docker Compose, LangSmith observability, Pinecone hybrid retrieval, ADR-004 Pinecone hybrid retrieval with hosted rerank, Enterprise AI Assistant, org-agent, Hybrid retrieval requirement, LangSmith observability requirement (+4 more)

### Community 3 - "LangGraph Orchestration"
Cohesion: 0.22
Nodes (11): HITL approval node, LangGraph Supervisor StateGraph, Response Agent, Retrieval Agent, Supervisor Agent, ADR-002 LangGraph supervisor multi-agent, Retrieval Agent (RAG), Response Agent (+3 more)

### Community 4 - "FastAPI Async Backend"
Cohesion: 0.20
Nodes (10): FastAPI async backend, Rate limiting, SSE streaming, ADR-009 Token-bucket rate limiting, Error handling requirement, FastAPI backend requirement, Rate limiting requirement, Async engineering & streaming (+2 more)

### Community 5 - "Security & RBAC"
Cohesion: 0.20
Nodes (10): Guardrails, RBAC, ADR-006 RBAC at tool boundary, ADR-008 Lightweight guardrails, Authentication & roles, Security & guardrails, AuthN/AuthZ RBAC requirement, Security requirements (+2 more)

### Community 6 - "Ponytail Core Methodology"
Cohesion: 0.20
Nodes (10): Repo-wide audit, Ponytail Audit Skill, Ponytail ladder, Lazy mode, Native platform first, Over-engineering review, Ponytail Review Skill, Ponytail Skill (+2 more)

### Community 7 - "Streamlit UI"
Cohesion: 0.29
Nodes (7): Agent Activity Panel, Streamlit UI, ADR-012 uv + Python 3.11 + minimal Streamlit, Agent Activity Panel, Chat window, Agent Activity Panel requirement, Streamlit UI requirement

### Community 8 - "LLM Models"
Cohesion: 0.29
Nodes (7): Gemini 2.5 Flash, Gemini 3 Flash, Gemini 3 Pro, LLM access via LiteLLM/OpenRouter/Gemini, ADR-001 LLM via LiteLLM/OpenRouter/Gemini, LLM requirement, LLM selection research

### Community 9 - "Memory & Postgres"
Cohesion: 0.40
Nodes (5): Postgres checkpointing, ADR-005 Postgres persistence, Memory, Memory requirement, Memory research

## Knowledge Gaps
- **68 isolated node(s):** `graphify path command`, `Interactive HTML visualization`, `GraphRAG-ready JSON`, `GRAPH_REPORT.md`, `Extraction cache` (+63 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **4 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `org-agent` connect `Retrieval & Infrastructure` to `LangGraph Orchestration`, `FastAPI Async Backend`, `Security & RBAC`, `Streamlit UI`, `Memory & Postgres`?**
  _High betweenness centrality (0.438) - this node is a cross-community bridge._
- **Why does `LangGraph Supervisor StateGraph` connect `LangGraph Orchestration` to `Research Tools & RLM`, `Retrieval & Infrastructure`?**
  _High betweenness centrality (0.338) - this node is a cross-community bridge._
- **Why does `Research Agent` connect `Research Tools & RLM` to `graphify Pipeline`, `LangGraph Orchestration`?**
  _High betweenness centrality (0.197) - this node is a cross-community bridge._
- **What connects `graphify path command`, `Interactive HTML visualization`, `GraphRAG-ready JSON` to the rest of the system?**
  _68 weakly-connected nodes found - possible documentation gaps or missing edges._