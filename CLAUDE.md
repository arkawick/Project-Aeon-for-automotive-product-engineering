# Project Aeon for Automotive Product Engineering — Claude Code Context

AI-driven predictive engineering intelligence at the **design stage** (hackathon project).
Uses historical failure data, warranty RCA patterns, and simulation outputs to predict
failure modes and recommend design improvements for a chosen subsystem — **thermal
management** is the demo star, with a powertrain cameo proving the schema generalizes
(every record carries a `subsystem` tag). **The differentiator is failure memory** —
"this design change matches warranty record wf_seed_004 from 8 months ago" — not generic
LLM analysis. Prioritize the demo scenario over feature completeness.

Architecture is reused from the original Project Aeon (DevOps) at
`C:\Users\Arkajyoti\Downloads\Project-Aeon\` — **that folder is READ-ONLY reference;
never modify it.** Copy from it, adapt here.

## Stack & ports

- Backend: FastAPI, Python 3.11 in Docker (`aeon/backend/`), Claude API via AsyncAnthropic + streaming
- Agent: LangGraph StateGraph — search_memory → call_claude → execute_tools (loop) → synthesize → memory_writer
- Frontend: React + Vite + Tailwind (`aeon/frontend/`), react-force-graph-2d for graphs
- Ports: backend 8000, frontend 3000, ChromaDB 8001, Neo4j 7474/7687
- Model id: `claude-opus-4-8` via `CLAUDE_MODEL_ID` env (single constant, not hardcoded per-service)

## Running it

```powershell
cd aeon; docker compose up -d                                          # 4 containers
Invoke-RestMethod http://localhost:8000/api/memory/seed -Method Post   # seed 16 failure records
```

Backend and frontend mount source with hot reload (uvicorn --reload / Vite dev server) — no rebuild for code edits.

## Key files

- `aeon/backend/data/thermal_domain.py` — the domain: 19 components, component graph edges, 8 simulations, 16 failure/warranty records (the memory seed)
- `aeon/backend/core/instances.py` — shared singletons (chroma, neo4j) — never instantiate per-request
- `aeon/backend/agents/graph.py` — LangGraph design-risk agent (tools: failure memory, failure graph, component info, simulations, warranty stats)
- `aeon/backend/memory/{chroma_store,neo4j_store}.py` — memory layer; both no-op gracefully when down
- `aeon/backend/services/{design_impact,cofailure}_service.py` — SSE graph features
- Frontend pages: Dashboard, DesignAnalysis, ImpactAnalysis, CoFailure, Failures, GraphView

## Architecture rules (inherited from original Aeon)

- Mock fallback everywhere: every AI surface returns demo-quality output without `ANTHROPIC_API_KEY`; memory stores no-op when ChromaDB/Neo4j are down
- Every AI analysis is written back to memory (memory_writer) — the agent improves over time
- New backend features follow the SSE pattern: async generator yielding `{type: step|result|error}` events, router wraps in StreamingResponse
- Neo4j schema: `(FailureRecord)-[:OCCURRED_IN]->(Component)-[:PART_OF]->(Subsystem)`, `(FailureRecord)-[:HAS_MODE]->(FailureMode)-[:MITIGATED_BY]->(CorrectiveAction)`

## Gotchas (carried over from the original project — each cost real debugging time)

- **`docker compose restart backend` does NOT re-read env_file.** After editing `aeon/backend/.env`, use `docker compose up -d backend`.
- **Neo4j cold-start race:** on first boot with fresh volumes, Neo4j's bolt port comes up after the backend connected and gave up (Neo4jStore is a startup singleton). Symptom: seed reports `neo4j_stored: 0`. Fix: restart backend, re-seed.
- **PowerShell scripts must be ASCII** (BOM-less UTF-8 parses as ANSI in PS 5.1; em-dashes break strings). No `&&` / ternary in PS 5.1.
- `.env` files are gitignored — keys never travel with the repo. `aeon/backend/.env.example` is the template.

## Demo cheat sheet

| Page | Input |
|---|---|
| Change Impact `/impact` | component `coolant_pump`, change "Increase impeller speed by 15%" |
| Design Analysis `/design` | same query, deep-review mode |
| Co-Failure `/cofailure` | subsystem `powertrain` (generality cameo) |
| Dashboard `/` | "Import warranty CSV" → `aeon/sample_data/warranty_claims.csv` (6 new claims become recallable memory live) |

**Guaranteed memory-recall moment:** the impeller-speed query matches `wf_seed_004`
(pump cavitation, P310) and `wf_seed_007` (same mode recurring on P290) in ChromaDB,
plus failing CFD `sim_cfd_012`. Re-seed after any volume wipe (`POST /api/memory/seed`,
idempotent upserts).

Quick smoke test after any change:

```bash
curl -s http://localhost:8000/api/integrations/status   # all "live" except claude_api without key
curl -sN "http://localhost:8000/api/impact/stream?component=coolant_pump&change=increase%20impeller%20speed" | grep -c '"type": "result"'
```

## Known gaps

- `ANTHROPIC_API_KEY` unset → all AI surfaces return mock/fallback output (by design)
- No automated tests; verification is the smoke-curl pattern above
- Co-failure mining runs on the 16 seed records — counts are small; enrich `FAILURE_RECORDS` if the demo needs denser coupling
