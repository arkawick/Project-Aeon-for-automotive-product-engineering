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

- Backend: FastAPI, Python 3.11 in Docker (`aeon/backend/`); LLM via the provider-agnostic `core/llm.py` (Claude or Azure OpenAI) with streaming + tool-calling
- Agent: LangGraph StateGraph — search_memory → call_claude → execute_tools (loop) → synthesize → memory_writer
- Frontend: React + Vite + Tailwind (`aeon/frontend/`), react-force-graph-2d for graphs; sidebar sections Overview / Ingestion / Engineering / AI Intelligence
- Ports: backend 8000 (also serves the PMS console at /pms), frontend 3000, ChromaDB 8001, Neo4j 7474/7687
- **Provider-agnostic LLM layer** (`core/llm.py`): every AI call site goes through it, so Aeon runs on **Anthropic (Claude) or Azure OpenAI** (e.g. `gpt-5-mini`), selected by `LLM_PROVIDER` env (blank = auto-detect: Azure key wins, else Anthropic, else mock). Neutral Anthropic-shaped messages/tools are translated to OpenAI format for Azure. Exposes `available()` / `provider()` / `model_name()`, `complete()`, `stream_text()`, and `run_turn()` (tool-calling → normalized `LLMTurn`). Model ids via `CLAUDE_MODEL_ID` / `AZURE_OPENAI_DEPLOYMENT`.

## Running it

```powershell
cd aeon; docker compose up -d                                          # 4 containers
Invoke-RestMethod http://localhost:8000/api/memory/seed -Method Post   # seed 16 failure records
```

LLM key optional (mock without it). Add `ANTHROPIC_API_KEY` **or**
`AZURE_OPENAI_ENDPOINT`+`AZURE_OPENAI_API_KEY` to `aeon/backend/.env`, then
`docker compose up -d backend`. Adding a NEW dep (e.g. `openai`) needs a rebuild
(`docker compose build backend`).

`reset-demo.ps1` (repo root) clears the agent's `aeon_*` write-back records from
both stores and re-verifies the `wf_seed_004` hero match — run it before a demo
(see the write-back gotcha below).

Backend and frontend mount source with hot reload (uvicorn --reload / Vite dev server) — no rebuild for code edits.

Detailed docs live in `docs/` (architecture, memory layer, retrieval, agent,
API reference, one doc per page in `docs/pages/`). **Keep them in sync when
changing behavior** — they document event contracts and thresholds.

## Key files

- `aeon/backend/data/thermal_domain.py` — the SEED domain: 19 components, component graph edges, 8 simulations, 16 thermal/powertrain failure/warranty records. Ingested PMS samples (`pms_console.html`) + JIRA issues (`jira_service.MOCK_JIRA_ISSUES`, 39 across 12 subsystems) broaden the graph beyond the seed to braking/battery/electrical/transmission/suspension/steering/hvac/emissions/adas/infotainment.
- `aeon/backend/core/instances.py` — shared singletons (chroma, neo4j) — never instantiate per-request
- `aeon/backend/core/llm.py` — provider-agnostic LLM layer (see stack section); all AI call sites route through it
- `aeon/backend/agents/graph.py` — LangGraph design-risk agent (tools: failure memory, failure graph, component info, simulations, warranty stats)
- `aeon/backend/memory/{chroma_store,neo4j_store}.py` — memory layer; both no-op gracefully when down
- `aeon/backend/services/{design_impact,cofailure}_service.py` — SSE graph features
- `aeon/backend/services/rerank.py` — two-stage retrieval: ChromaDB vector recall (top-10) → weighted re-rank (0.60 cosine + component/failure_mode/subsystem/platform field agreement + recency) + fix-evidence filter. **All similarity thresholds are on the blended scale** (impact "strong" ≥ 0.45, agent best-match ≥ 0.5) — don't compare them to raw cosine.
- Frontend pages: Dashboard, DesignAnalysis, RiskRegister, ImpactAnalysis, CoFailure, Failures, GraphView, DataSources
- Live ingestion (`/sources`): `POST /api/ingest/claim` webhook + feed simulator (`services/ingest_service.py` — shared `store_claim()` write path for webhook/CSV/feed, in-memory ingest log). Feed is off by default, one bounded pass of 8 fixed-id claims.
- PMS Console (`http://localhost:8000/pms`, sidebar "PMS Console ↗"): standalone light-themed HTML app (`backend/pms_console.html`) posing as the external KPM-style ticket system; its form POSTs to /api/ingest/claim. Served on :8000 so it reads as a separate site.
- Assistant (`/assistant`, `api/chat.py`): GraphRAG chat — recall anchors + `services/graphrag.py` graph expansion (modes/mitigations/siblings/downstream) both injected per turn; server-side sessions (in-memory); mock mode composes answers from real recall + graph results.
- JIRA (`services/jira_service.py`, `api/jira.py`): real bidirectional, verified live. Outbound `POST /api/jira/ticket` → Jira `POST /rest/api/3/issue` (buttons on Design Analysis + Risk Register — human-in-the-loop only). Inbound `POST /api/jira/import` → Jira `POST /rest/api/3/search/jql` (the current endpoint; deprecated `GET /rest/api/3/search` tried as legacy fallback; 4th Data Sources card, source `jira` in ingest log). Set `JIRA_BASE_URL`/`JIRA_EMAIL`/`JIRA_API_TOKEN`/`JIRA_PROJECT_KEY` (+ optional `JIRA_ISSUE_TYPE`, default `Task`) in `.env` (free Jira Cloud tier works); mock without them, and any live failure degrades to mock. Sidebar shows a live/mock JIRA status dot.
  - **Structured round-trip (why live import enriches the graph):** a real Jira project is full of generic tickets that carry no component/failure data — a naive import stores them all as `component: unclassified`, so the graph barely grows. Fix: `POST /api/jira/seed` (`jira_service.seed_issues()`) pushes the 24 curated `MOCK_JIRA_ISSUES` INTO the real project, encoding machine fields in **labels** (`cmp__`/`sub__`/`mode__`/`sev__`, no spaces allowed) and free-text fields (root cause / corrective action / platform) in the **description**. `_parse_issue` decodes both back. Import JQL filters to `labels = "aeon-quality"` so only seeded issues are pulled (falls back to the same curated set as mock if none seeded yet). Seed is idempotent by summary. Import cap default raised to 30 (`api/jira.py`, `frontend/src/lib/api.js`).
  - **Gotcha:** `store_claim()` merges incoming fields over `CLAIM_DEFAULTS` after dropping empty values, so `CLAIM_DEFAULTS` must contain a default for EVERY field it reads (component/description/root_cause included) — a JIRA issue with no extracted root cause KeyError'd until this was fixed.
- Risk Register (`/register`, `GET /api/design/register`): lists every stored analysis (chroma records with `status=design_analysis`). Analyses are written back in BOTH real and mock mode (`store_analysis_to_memory` in graph.py) so the register fills without an API key.

## Architecture rules (inherited from original Aeon)

- Mock fallback everywhere: every AI surface returns demo-quality output when no LLM provider is configured (`llm.available()` false); memory stores no-op when ChromaDB/Neo4j are down
- Every AI analysis is written back to memory (memory_writer) — the agent improves over time
- New backend features follow the SSE pattern: async generator yielding `{type: step|result|error}` events, router wraps in StreamingResponse
- Neo4j schema: `(FailureRecord)-[:OCCURRED_IN]->(Component)-[:PART_OF]->(Subsystem)`, `(FailureRecord)-[:HAS_MODE]->(FailureMode)-[:MITIGATED_BY]->(CorrectiveAction)`

## Gotchas (carried over from the original project — each cost real debugging time)

- **`docker compose restart backend` does NOT re-read env_file.** After editing `aeon/backend/.env`, use `docker compose up -d backend`.
- **Neo4j cold-start race:** on first boot with fresh volumes, Neo4j's bolt port comes up after the backend connected and gave up (Neo4jStore is a startup singleton). Symptom: seed reports `neo4j_stored: 0`. **Neo4jStore now self-heals** — `_ensure_driver()` retries the connection (throttled to every 5s) on the next store/read call, so the graph recovers without a restart. If it still shows 0, the graph write path silently no-op'd — check backend logs for `[Neo4jStore] Connection failed`.
- **PowerShell scripts must be ASCII** (BOM-less UTF-8 parses as ANSI in PS 5.1; em-dashes break strings). No `&&` / ternary in PS 5.1. Also: piping a string to a native command's stdin prepends a BOM (breaks `cypher-shell`) and `python -c` args get their double-quotes stripped — pipe python via `python -` (stdin) and pass Cypher as an argument (see `reset-demo.ps1`).
- **Write-back self-reference:** the agent writes each analysis back as an `aeon_*` `design_analysis` record, and after enough runs those near-duplicate the query and out-rank the seed warranty records in recall — the agent then cites its own past outputs and the `wf_seed_004` hero match is buried. `reset-demo.ps1` clears `aeon_*` from both stores; run it before demoing. (Durable fix, not yet applied: exclude `status=design_analysis` from grounding retrieval while keeping it in Risk Register + Assistant.)
- `.env` files are gitignored — keys never travel with the repo. `aeon/backend/.env.example` is the template.

## Demo cheat sheet

**Before demoing:** run `.\reset-demo.ps1` (repo root) — clears `aeon_*` write-back
records so `wf_seed_004` is the top match again. To grow the graph across
subsystems: `POST /api/jira/seed` then `POST /api/jira/import` (max_results 60).

| Page | Input |
|---|---|
| Change Impact `/impact` | component `coolant_pump`, change "Increase impeller speed by 15%" |
| Design Analysis `/design` | same query, deep-review mode — result includes probability distribution + caveat (quick & deep) and the Validation Roadmap card (deep only) |
| Co-Failure `/cofailure` | subsystem `powertrain` (generality cameo) |
| Data Sources `/sources` | seed · "Import warranty CSV" (`aeon/sample_data/warranty_claims.csv`) · Start feed (8 claims @4s) · copyable curl — ingest log + API-online chip |
| PMS Console `:8000/pms` | "Fill sample ticket" → Submit → ticket appears in Aeon's ingest log within 2s (the external-system beat) |
| Knowledge Graph `/graph` | after seed+import: ~370 nodes across 12 subsystems (dense multi-subsystem web) |
| Risk Register `/register` | visit right after a Design Analysis — the analysis is already filed as a row |

**Guaranteed memory-recall moment:** the impeller-speed query matches `wf_seed_004`
(pump cavitation, P310) at ~0.51 blended similarity (top match, ≥0.50 → cited) and
`wf_seed_007` (same mode recurring on P290) next, plus failing CFD `sim_cfd_012`.
Match reasons shown: "same component, same subsystem". Re-seed after any volume
wipe (`POST /api/memory/seed`, idempotent upserts), and run `reset-demo.ps1` if
practice runs have polluted recall with `aeon_*` records.

Quick smoke test after any change:

```bash
curl -s http://localhost:8000/api/integrations/status   # claude_api slot shows provider (anthropic/azure/mock) + model
curl -sN "http://localhost:8000/api/impact/stream?component=coolant_pump&change=increase%20impeller%20speed" | grep -c '"type": "result"'
```

## Known gaps

- No LLM provider configured (`llm.available()` false — neither Anthropic nor Azure key set) → all AI surfaces return mock/fallback output (by design). After editing `.env` to add a key, `docker compose up -d backend` (not `restart`). Azure needs `openai` in requirements (already added) — rebuild the image if upgrading from an older build.
- No automated tests; verification is the smoke-curl pattern above
- Co-failure mining reads the static `thermal_domain.FAILURE_RECORDS` (16 seed records), NOT the ChromaDB/Neo4j stores — so ingested PMS/JIRA claims enrich the knowledge graph and recall but do NOT feed co-failure. Enrich `FAILURE_RECORDS` directly if the demo needs denser coupling on new subsystems.
