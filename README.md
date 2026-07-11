# Project Aeon for Automotive Product Engineering

AI-driven **predictive engineering intelligence at the design stage**. Aeon combines
historical failure data, warranty RCA patterns, and simulation outputs to identify
risks, predict failure modes, and recommend design improvements — before testing or
production. Demo subsystem: **thermal management** (with a powertrain cameo proving
the schema generalizes).

**The differentiator is failure memory:** every analysis is checked against a vector
store of past failures ("this matches warranty record wf_seed_004 from 8 months ago —
87% similar"), and every analysis is written back so the system gets smarter.

![Aeon Demo](demo.gif)

## Problem

- Failure risks are identified late (testing / production stage)
- Historical failure, warranty, and simulation data sit unused in silos
- Result: high rework, warranty costs, and repeated failures across platforms

## Features

| Page | What it does |
|---|---|
| **Design Analysis** | LangGraph agent: describe a design change → predicted failure modes with probability distribution, risk score, validation roadmap, cited warranty history — file the result as a JIRA ticket in one click |
| **Assistant** | GraphRAG chatbot — vector recall anchors + Neo4j graph expansion (failure modes, mitigations, cross-platform recurrence, downstream reach); multi-turn, streamed, citing record ids |
| **Risk Register** | Every analysis ever run, filed automatically — a living DFMEA-style register (auditable organizational memory) |
| **Data Sources** | Batch seed, warranty CSV import, JIRA issue import, and a live ingestion API (`POST /api/ingest/claim`) external systems push to — with feed simulator and live ingest log |
| **PMS Console** | Standalone demo app posing as the external problem-management system — files quality tickets straight into the ingestion API |
| **Change Impact** | Propagates a change through the component graph → impacted components, historical failure modes, warranty cost at stake, simulation evidence |
| **Co-Failure Coupling** | Mines warranty data for components that fail together (same platform, same mileage band) |
| **Failure Records** | Browse + semantic search (two-stage retrieval) over the failure / RCA memory |
| **Knowledge Graph** | The component–failure–fix graph (Neo4j) |

## Stack

FastAPI + LangGraph + a **provider-agnostic LLM layer** (Claude **or** Azure OpenAI — one env var) · ChromaDB (vector memory) · Neo4j (failure graph) · React + Vite + Tailwind (frontend)

## Quick start

```bash
cd aeon
cp backend/.env.example backend/.env      # add an LLM key (Anthropic OR Azure OpenAI) — optional, mock mode works without
docker compose up -d                      # backend :8000, frontend :3000, chromadb :8001, neo4j :7474
curl -X POST http://localhost:8000/api/memory/seed   # load 16 historical failure records
```

The seed loads 16 thermal/powertrain records; the graph enriches to **12
subsystems** (thermal · powertrain · braking · battery · electrical ·
transmission · suspension · steering · hvac · emissions · adas · infotainment)
as you import the JIRA quality issues and PMS/webhook claims.

Open http://localhost:3000 — the Dashboard's demo flow walks the guaranteed
memory-recall scenario (coolant pump impeller speed increase → cavitation history).
The external-system demo console lives at http://localhost:8000/pms.

Every integration degrades gracefully: no LLM key → mock AI output; ChromaDB/Neo4j
down → no-op memory; no JIRA credentials → mock tickets/issues. The demo always runs.

## Integrations

| Integration | Direction | Enable | Without config |
|---|---|---|---|
| **LLM (provider-agnostic)** | AI reasoning — Claude *or* Azure OpenAI | `LLM_PROVIDER` (auto-detect if blank) + `ANTHROPIC_API_KEY` **or** `AZURE_OPENAI_ENDPOINT`/`AZURE_OPENAI_API_KEY` in `backend/.env` | mock analyses / chat |
| **JIRA** | Bidirectional — file risk findings as tickets, seed + import quality issues as memory | `JIRA_BASE_URL` / `JIRA_EMAIL` / `JIRA_API_TOKEN` / `JIRA_PROJECT_KEY` | mock tickets/issues |
| **Ingestion webhook** | Inbound — external systems push claims | always on (`POST /api/ingest/claim`) | — |

**LLM provider layer** (`aeon/backend/core/llm.py`): every AI call site routes
through it, so Aeon runs on Claude (`claude-opus-4-8`) or Azure OpenAI
(`gpt-5-mini`), selected by `LLM_PROVIDER` (blank = auto-detect: Azure key wins,
else Anthropic, else mock). No vendor lock-in.

JIRA is a real, verified bidirectional integration and Jira Cloud's Free plan
(≤10 users) + REST API cost nothing — see
[docs/api-reference.md](docs/api-reference.md#jira--apijirapy) for the 10-minute
setup. Outbound uses `POST /rest/api/3/issue`; inbound uses
`POST /rest/api/3/search/jql`. A **seed round-trip** (`POST /api/jira/seed`)
pushes curated quality issues into a real Jira project (encoding engineering
fields in labels + description) so a live import returns graph-enriching records
instead of `unclassified` ones. The sidebar shows a live/mock JIRA status dot.

## Documentation

Full docs in [`docs/`](docs/README.md): [architecture](docs/architecture.md) ·
[memory layer (ChromaDB + Neo4j)](docs/memory-layer.md) ·
[two-stage retrieval](docs/retrieval.md) · [the agent](docs/agent.md) ·
[GraphRAG assistant](docs/pages/assistant.md) ·
[API reference](docs/api-reference.md) · per-page guides in [`docs/pages/`](docs/README.md#pages-one-doc-per-ui-page).

## Architecture

```
External systems ──ingest──┐  (PMS Console / JIRA seed+import / CSV / webhook / feed simulator)
                           ▼
React UI ── SSE ──> FastAPI ──> LangGraph agent (search_memory → LLM → tools → synthesize → memory_writer)
                        │       └─ LLM layer: Claude or Azure OpenAI (core/llm.py, provider-agnostic)
                        │       └─ Assistant: GraphRAG (vector anchors + graph expansion)
                        │       └─ JIRA: file risk findings as tickets (human-in-the-loop)
                        │
                        ├──> ChromaDB  (failure/RCA vector memory — two-stage recall + write-back)
                        ├──> Neo4j     (component–failure–fix graph — GraphRAG expansion, self-healing)
                        └──> data/thermal_domain.py (component graph, simulations, warranty seed)
```

Architecture reused from the original [Project Aeon](https://github.com/arkawick) DevOps
workspace — same memory layer, agent shape, and SSE streaming pattern, retargeted from
CI/CD incidents to automotive failure engineering.
