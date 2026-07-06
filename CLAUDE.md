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
- Frontend: React + Vite + Tailwind (`aeon/frontend/`), react-force-graph-2d for graphs; sidebar sections Overview / Ingestion / Engineering / AI Intelligence
- Ports: backend 8000 (also serves the PMS console at /pms), frontend 3000, ChromaDB 8001, Neo4j 7474/7687
- Model id: `claude-opus-4-8` via `CLAUDE_MODEL_ID` env (single constant, not hardcoded per-service)

## Running it

```powershell
cd aeon; docker compose up -d                                          # 4 containers
Invoke-RestMethod http://localhost:8000/api/memory/seed -Method Post   # seed 16 failure records
```

Backend and frontend mount source with hot reload (uvicorn --reload / Vite dev server) — no rebuild for code edits.

Detailed docs live in `docs/` (architecture, memory layer, retrieval, agent,
API reference, one doc per page in `docs/pages/`). **Keep them in sync when
changing behavior** — they document event contracts and thresholds.

## Key files

- `aeon/backend/data/thermal_domain.py` — the domain: 19 components, component graph edges, 8 simulations, 16 failure/warranty records (the memory seed)
- `aeon/backend/core/instances.py` — shared singletons (chroma, neo4j) — never instantiate per-request
- `aeon/backend/agents/graph.py` — LangGraph design-risk agent (tools: failure memory, failure graph, component info, simulations, warranty stats)
- `aeon/backend/memory/{chroma_store,neo4j_store}.py` — memory layer; both no-op gracefully when down
- `aeon/backend/services/{design_impact,cofailure}_service.py` — SSE graph features
- `aeon/backend/services/rerank.py` — two-stage retrieval: ChromaDB vector recall (top-10) → weighted re-rank (0.60 cosine + component/failure_mode/subsystem/platform field agreement + recency) + fix-evidence filter. **All similarity thresholds are on the blended scale** (impact "strong" ≥ 0.45, agent best-match ≥ 0.5) — don't compare them to raw cosine.
- Frontend pages: Dashboard, DesignAnalysis, RiskRegister, ImpactAnalysis, CoFailure, Failures, GraphView, DataSources
- Live ingestion (`/sources`): `POST /api/ingest/claim` webhook + feed simulator (`services/ingest_service.py` — shared `store_claim()` write path for webhook/CSV/feed, in-memory ingest log). Feed is off by default, one bounded pass of 8 fixed-id claims.
- PMS Console (`http://localhost:8000/pms`, sidebar "PMS Console ↗"): standalone light-themed HTML app (`backend/pms_console.html`) posing as the external KPM-style ticket system; its form POSTs to /api/ingest/claim. Served on :8000 so it reads as a separate site.
- Assistant (`/assistant`, `api/chat.py`): GraphRAG chat — recall anchors + `services/graphrag.py` graph expansion (modes/mitigations/siblings/downstream) both injected per turn; server-side sessions (in-memory); mock mode composes answers from real recall + graph results.
- JIRA (`services/jira_service.py`, `api/jira.py`): real bidirectional, verified live. Outbound `POST /api/jira/ticket` → Jira `POST /rest/api/3/issue` (buttons on Design Analysis + Risk Register — human-in-the-loop only). Inbound `POST /api/jira/import` → Jira `POST /rest/api/3/search/jql` (the current endpoint; deprecated `GET /rest/api/3/search` tried as legacy fallback; 4th Data Sources card, source `jira` in ingest log). Set `JIRA_BASE_URL`/`JIRA_EMAIL`/`JIRA_API_TOKEN`/`JIRA_PROJECT_KEY` in `.env` (free Jira Cloud tier works); mock without them, and any live failure degrades to mock. Sidebar shows a live/mock JIRA status dot.
  - **Gotcha:** `store_claim()` merges incoming fields over `CLAIM_DEFAULTS` after dropping empty values, so `CLAIM_DEFAULTS` must contain a default for EVERY field it reads (component/description/root_cause included) — a JIRA issue with no extracted root cause KeyError'd until this was fixed.
- Risk Register (`/register`, `GET /api/design/register`): lists every stored analysis (chroma records with `status=design_analysis`). Analyses are written back in BOTH real and mock mode (`store_analysis_to_memory` in graph.py) so the register fills without an API key.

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
| Design Analysis `/design` | same query, deep-review mode — result includes probability distribution + caveat (quick & deep) and the Validation Roadmap card (deep only) |
| Co-Failure `/cofailure` | subsystem `powertrain` (generality cameo) |
| Data Sources `/sources` | seed · "Import warranty CSV" (`aeon/sample_data/warranty_claims.csv`) · Start feed (8 claims @4s) · copyable curl — ingest log + API-online chip |
| PMS Console `:8000/pms` | "Fill sample ticket" → Submit → ticket appears in Aeon's ingest log within 2s (the external-system beat) |
| Risk Register `/register` | visit right after a Design Analysis — the analysis is already filed as a row |

**Guaranteed memory-recall moment:** the impeller-speed query matches `wf_seed_004`
(pump cavitation, P310) at ~58% blended similarity and `wf_seed_007` (same mode
recurring on P290) at ~47%, plus failing CFD `sim_cfd_012`. Match reasons shown:
"same component, same subsystem". Re-seed after any volume wipe
(`POST /api/memory/seed`, idempotent upserts).

Quick smoke test after any change:

```bash
curl -s http://localhost:8000/api/integrations/status   # all "live" except claude_api without key
curl -sN "http://localhost:8000/api/impact/stream?component=coolant_pump&change=increase%20impeller%20speed" | grep -c '"type": "result"'
```

## Known gaps

- `ANTHROPIC_API_KEY` unset → all AI surfaces return mock/fallback output (by design)
- No automated tests; verification is the smoke-curl pattern above
- Co-failure mining runs on the 16 seed records — counts are small; enrich `FAILURE_RECORDS` if the demo needs denser coupling
