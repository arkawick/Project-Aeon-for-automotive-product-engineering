# Project Aeon for Automotive Product Engineering

AI-driven **predictive engineering intelligence at the design stage**. Aeon combines
historical failure data, warranty RCA patterns, and simulation outputs to identify
risks, predict failure modes, and recommend design improvements — before testing or
production. Demo subsystem: **thermal management** (with a powertrain cameo proving
the schema generalizes).

**The differentiator is failure memory:** every analysis is checked against a vector
store of past failures ("this matches warranty record wf_seed_004 from 8 months ago —
87% similar"), and every analysis is written back so the system gets smarter.

## Problem

- Failure risks are identified late (testing / production stage)
- Historical failure, warranty, and simulation data sit unused in silos
- Result: high rework, warranty costs, and repeated failures across platforms

## Features

| Page | What it does |
|---|---|
| **Design Analysis** | LangGraph agent: describe a design change → predicted failure modes, risk score, design recommendations, cited warranty history |
| **Change Impact** | Propagates a change through the component graph → impacted components, historical failure modes, warranty cost at stake, simulation evidence |
| **Co-Failure Coupling** | Mines warranty data for components that fail together (same platform, same mileage band) |
| **Failure Records** | Browse + semantic search over the failure / RCA memory |
| **Knowledge Graph** | The component–failure–fix graph (Neo4j) |

## Stack

FastAPI + LangGraph + Claude API (backend) · ChromaDB (vector memory) · Neo4j (failure graph) · React + Vite + Tailwind (frontend)

## Quick start

```bash
cd aeon
cp backend/.env.example backend/.env      # add ANTHROPIC_API_KEY (optional — mock mode works without)
docker compose up -d                      # backend :8000, frontend :3000, chromadb :8001, neo4j :7474
curl -X POST http://localhost:8000/api/memory/seed   # load 16 historical failure records
```

Open http://localhost:3000 — the Dashboard's demo flow walks the guaranteed
memory-recall scenario (coolant pump impeller speed increase → cavitation history).

Every integration degrades gracefully: no API key → mock AI output; ChromaDB/Neo4j
down → no-op memory. The demo always runs.

## Architecture

```
React UI ── SSE ──> FastAPI ──> LangGraph agent (search_memory → Claude → tools → synthesize → memory_writer)
                        │                             │
                        ├──> ChromaDB  (failure/RCA vector memory — recall + write-back)
                        ├──> Neo4j     (component–failure–fix graph)
                        └──> data/thermal_domain.py (component graph, simulations, warranty seed)
```

Architecture reused from the original [Project Aeon](https://github.com/arkawick) DevOps
workspace — same memory layer, agent shape, and SSE streaming pattern, retargeted from
CI/CD incidents to automotive failure engineering.
