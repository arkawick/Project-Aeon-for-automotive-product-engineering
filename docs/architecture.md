# Architecture

## System overview

```
┌──────────────────────────────┐   ┌──────────────────────────────────────┐
│ React frontend (:3000)       │   │ EXTERNAL CLIENTS                     │
│ Overview: Dashboard          │   │  PMS Console (:8000/pms — demo       │
│ Ingestion: DataSources       │   │   stand-in for the ticket system)    │
│ Engineering: DesignAnalysis, │   │  JIRA (in/out) · curl · any          │
│   Assistant, RiskRegister,   │   │   warranty system webhook            │
│   Failures                   │   └───────────────┬──────────────────────┘
│ AI: Impact, CoFailure, Graph │                   │ POST /api/ingest/claim
└──────────────┬───────────────┘                   │
               │ REST + Server-Sent Events         │
┌──────────────▼───────────────────────────────────▼──────────────────────┐
│  FastAPI backend (:8000)  — aeon/backend/                               │
│                                                                          │
│  api/          9 routers: design, impact, cofailure, failures,          │
│                memory, integrations, ingest, jira, chat                  │
│  agents/       LangGraph design-risk agent (graph.py)                   │
│  services/     design_impact, cofailure, rerank (two-stage retrieval),  │
│                graphrag (chat graph expansion), ingest_service (shared   │
│                store_claim + feed simulator), jira_service              │
│  memory/       chroma_store.py, neo4j_store.py (graceful no-op)         │
│  data/         thermal_domain.py — components, edges, sims,             │
│                failure/warranty records (the seed)                      │
│  core/         instances.py — shared singletons                         │
└───────┬──────────────────────┬───────────────────────┬──────────────────┘
        │                      │                       │
┌───────▼────────┐   ┌─────────▼─────────┐   ┌─────────▼─────────┐
│ ChromaDB :8001 │   │   Neo4j :7474/    │   │  Claude API       │
│ vector memory  │   │   :7687 failure   │   │  (claude-opus-4-8,│
│ (failure_      │   │   graph           │   │   mock w/o key)   │
│  memory coll.) │   │                   │   │                   │
└────────────────┘   └───────────────────┘   └───────────────────┘
```

Four Docker containers (`aeon/docker-compose.yml`): backend, frontend, chromadb,
neo4j. Backend and frontend mount source with hot reload (uvicorn `--reload`,
Vite dev server) — code edits apply without rebuilds.

## Data flow — the core loop

1. **Ingest.** Five doors, one shared write path (`store_claim()` in
   `services/ingest_service.py`, except the seed which predates it):
   `POST /api/memory/seed` (16 historical records from `thermal_domain.py`),
   `POST /api/memory/import` (warranty-claims CSV upload),
   `POST /api/jira/import` (JIRA quality issues),
   `POST /api/ingest/claim` (the live webhook external systems call — demoed
   by the PMS Console at `:8000/pms` and the built-in feed simulator), and the
   agent's own write-back. Everything lands in both stores and the ingest log.
2. **Analyze / ask.** An engineer either describes a design change (the agent
   or impact analyzer recalls similar failures via two-stage retrieval, gathers
   graph/simulation/warranty evidence, and produces a risk assessment) or asks
   the **Assistant** a free-form question (GraphRAG: vector recall anchors +
   graph expansion via `services/graphrag.py`). See [retrieval.md](retrieval.md),
   [agent.md](agent.md), [pages/assistant.md](pages/assistant.md).
3. **Write back.** Every *analysis* result is stored back into both stores
   (`store_analysis_to_memory` in `agents/graph.py`) — so the next analysis can
   recall it, and the Risk Register lists it. This closes the learning loop.
   (Chat answers are not written back — questions aren't analyses.)
4. **Act.** File a risk finding as a JIRA ticket (`POST /api/jira/ticket`,
   human-in-the-loop button on Design Analysis / Risk Register).

## The four architecture rules

Inherited from the original Project Aeon and enforced everywhere:

1. **Mock fallback everywhere.** Every integration keeps working (demo-quality)
   without its dependency: no `ANTHROPIC_API_KEY` → hardcoded mock analyses;
   ChromaDB down → memory no-ops and static seed data serves reads; Neo4j down
   → static component graph fallback. The demo can never hard-fail.
2. **Singletons in `core/instances.py`.** `chroma` and `neo4j` store objects are
   created once at startup and imported everywhere. Never instantiate a store
   per-request. (Consequence: the Neo4j cold-start race — see
   [memory-layer.md](memory-layer.md#neo4j-cold-start-race).)
3. **SSE pattern for all streaming features.** A feature = an async generator in
   `services/` yielding `{type: "step"|"result"|"error"}` dicts; the router wraps
   it in `StreamingResponse` with `text/event-stream`; the frontend consumes it
   with `EventSource`. See [api-reference.md](api-reference.md) for contracts.
4. **Memory write-back.** Every AI analysis is persisted (both stores). The
   system's value compounds with use.

## Model configuration

The Claude model id is a single env-configurable constant: `CLAUDE_MODEL_ID`
(default `claude-opus-4-8`), read in `agents/graph.py`,
`services/design_impact_service.py`, and `services/cofailure_service.py`.
All Claude calls stream (`client.messages.stream`) and fall back to mocks on
any exception.

## Directory map

```
aeon/
├── docker-compose.yml          # 4 services + 2 volumes (chroma_data, neo4j_data)
├── sample_data/
│   └── warranty_claims.csv     # 6 demo claims for the CSV import
├── backend/
│   ├── main.py                 # FastAPI app, mounts 9 routers under /api + GET /pms
│   ├── pms_console.html        # standalone "external ticket system" demo app
│   ├── core/instances.py       # chroma + neo4j singletons
│   ├── data/thermal_domain.py  # THE domain: 19 components, 22 edges,
│   │                           # 8 simulations, 16 failure records
│   ├── memory/
│   │   ├── chroma_store.py     # vector store wrapper (no-op safe)
│   │   └── neo4j_store.py      # graph store wrapper (no-op safe)
│   ├── agents/graph.py         # LangGraph agent + prompts + mocks + write-back
│   ├── services/
│   │   ├── rerank.py           # two-stage retrieval (vector + field re-rank)
│   │   ├── graphrag.py         # chat graph expansion (anchors → modes/siblings/downstream)
│   │   ├── ingest_service.py   # shared store_claim() + feed simulator + ingest log
│   │   ├── jira_service.py     # JIRA in/out (mock-fallback)
│   │   ├── design_impact_service.py
│   │   └── cofailure_service.py
│   └── api/                    # design, impact, cofailure, failures, memory,
│                               # integrations, ingest, jira, chat
└── frontend/
    └── src/
        ├── App.jsx             # routes
        ├── components/Sidebar.jsx
        ├── lib/api.js          # axios + EventSource helpers
        └── pages/              # one file per page (see docs/pages/)
```

## Production mapping

What each demo element stands in for in a real OEM deployment:

| Demo element | Production counterpart |
|---|---|
| `thermal_domain.py` FAILURE_RECORDS | Warranty claims system (e.g. SAP) + 8D/RCA reports |
| `thermal_domain.py` SIMULATIONS | SPDM platform (Ansys Minerva, Simcenter) |
| COMPONENTS + COMPONENT_EDGES | PLM BOM / MBSE system model |
| `POST /api/memory/import` (CSV) | Nightly ETL from the claims extract |
| `POST /api/ingest/claim` + PMS Console | The ticket system's webhook pushing claims continuously (KPM-style) |
| `POST /api/jira/import` / `/jira/ticket` | JIRA issue tracker — pull quality issues in, push risk findings out as tickets |
| ChromaDB local embeddings | Same, or a managed vector service |
| Neo4j | Same (graph DBs are standard for this: the reference production system used Cosmos Gremlin) |

The intelligence layer (retrieval, agent, scoring, write-back) is source-agnostic:
swapping the ingestion source changes nothing downstream.
