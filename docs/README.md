# Aeon Documentation

Aeon is an AI-driven predictive engineering intelligence platform for the **design
stage**: it combines historical failure data, warranty RCA patterns, and simulation
outputs to predict failure modes, score risk, and recommend design improvements
for automotive subsystems (thermal management, with a powertrain cameo).

## Contents

### Core concepts

| Doc | What it covers |
|---|---|
| [architecture.md](architecture.md) | System overview, containers, data flow, the four architecture rules |
| [memory-layer.md](memory-layer.md) | ChromaDB (vector memory) + Neo4j (failure graph) — schemas, queries, seeding, CSV import, failure modes |
| [retrieval.md](retrieval.md) | Two-stage retrieval: vector recall → weighted field re-rank, thresholds, evidence filter |
| [agent.md](agent.md) | The LangGraph design-risk agent — graph shape, state, tools, prompts, mock mode |
| [pages/assistant.md](pages/assistant.md) | The Assistant chatbot's GraphRAG pipeline (vector anchors → graph expansion) |
| [api-reference.md](api-reference.md) | Every endpoint, including the SSE event contracts |

### Pages (one doc per UI page)

| Page | Route | Doc |
|---|---|---|
| Dashboard | `/` | [pages/dashboard.md](pages/dashboard.md) |
| Design Analysis | `/design` | [pages/design-analysis.md](pages/design-analysis.md) |
| Assistant (chatbot) | `/assistant` | [pages/assistant.md](pages/assistant.md) |
| Risk Register | `/register` | [pages/risk-register.md](pages/risk-register.md) |
| Change Impact | `/impact` | [pages/change-impact.md](pages/change-impact.md) |
| Co-Failure | `/cofailure` | [pages/co-failure.md](pages/co-failure.md) |
| Failure Records | `/failures` | [pages/failure-records.md](pages/failure-records.md) |
| Knowledge Graph | `/graph` | [pages/knowledge-graph.md](pages/knowledge-graph.md) |
| Data Sources | `/sources` | [pages/data-sources.md](pages/data-sources.md) |
| PMS Console (external demo app) | `http://localhost:8000/pms` | covered in [pages/data-sources.md](pages/data-sources.md) |

## Quick start

```bash
cd aeon
cp backend/.env.example backend/.env   # optionally add an LLM key (Anthropic or Azure OpenAI)
docker compose up -d                    # backend :8000, frontend :3000, chromadb :8001, neo4j :7474
curl -X POST http://localhost:8000/api/memory/seed
```

Open http://localhost:3000 (Aeon) and http://localhost:8000/pms (the external
ticket-system demo console). Everything works without an API key (mock mode);
with a key, all AI surfaces go live.

## The one-line pitch

> Failure risks are found at testing/production today. Aeon moves that to the
> design stage by making three dormant data sources — historical failures,
> warranty RCA, simulation outputs — active memory that every design decision
> is checked against. The differentiator: *"this design change matches warranty
> record wf_seed_004 from 8 months ago — same root cause, $291k in claims."*
