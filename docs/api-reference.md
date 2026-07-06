# API Reference

Base URL: `http://localhost:8000/api` (Vite dev server proxies `/api` → backend).
All SSE endpoints send `Content-Type: text/event-stream`, one JSON object per
`data:` line, terminated by `data: [DONE]` (design router) or stream close.

## Design (agent) — `api/design.py`

| Method | Path | Description |
|---|---|---|
| POST | `/design/analyze` | Body `{query, context?, mode?}` → full structured result (see [agent.md](agent.md)) |
| GET | `/design/stream?query=` | SSE — quick analysis, streams agent node events |
| GET | `/design/research/stream?query=` | SSE — deep review (validation roadmap included) |
| GET | `/design/register?limit=` | Risk Register rows: every stored analysis (`status=design_analysis`), sorted newest first. Fields: `id, query, component, subsystem, failure_mode, risk_level, risk_score, confidence, summary, recommendations, created_at`. Pre-`risk_score` records derive score from severity. |

## Change impact — `api/impact.py`

| Method | Path | Description |
|---|---|---|
| GET | `/impact/stream?component=&change=` | SSE — design change impact analysis |

Event sequence: `step:resolve` → `step:propagate` (impacted list) →
`step:history` (failure records + warranty cost) → `step:simulations` →
`step:memory_recall` (matches, `used_fallback`) → `step:risk` → `result`.

`result` payload: `{nodes, edges, stats{impacted_components, failure_records,
warranty_cost_usd, simulations, failing_simulations}, risk{risk_level,
risk_score, verdict, recommendation, mock, color}, memory_matches}`.
Nodes carry `{id, label, type, color}` for the force graph.

## Co-failure — `api/cofailure.py`

| Method | Path | Description |
|---|---|---|
| GET | `/cofailure/stream?subsystem=&min_coupling=` | SSE — mines co-occurring failures |

`result`: `{pairs[{component_a/b, name_a/b, co_occurrences, coupling}], nodes,
edges, insight, stats}`.

## Failures & catalog — `api/failures.py`

| Method | Path | Description |
|---|---|---|
| GET | `/failures/?subsystem=&limit=` | List records (live ChromaDB, falls back to static seed) |
| GET | `/failures/similar?q=&top_k=&component=` | Two-stage search (see [retrieval.md](retrieval.md)) |
| GET | `/failures/components?subsystem=` | Component catalog (UI dropdowns) |
| GET | `/failures/simulations?component=` | Simulation outputs |

## Memory — `api/memory.py`

| Method | Path | Description |
|---|---|---|
| GET | `/memory/status` | Store connectivity + counts |
| POST | `/memory/seed` | Upsert the 16 seed records into both stores (idempotent) |
| POST | `/memory/import` | Multipart CSV upload → both stores. Required columns: `component, description, root_cause`; the rest defaulted. Returns `{imported, chromadb_stored, neo4j_stored, records, errors[]}` |
| GET | `/memory/search?q=&top_k=&component=&subsystem=` | Two-stage search |
| GET | `/memory/top-modes?limit=` | Most frequent failure modes (Neo4j) |
| GET | `/memory/graph` | Full knowledge graph `{nodes, edges}` (static fallback when Neo4j empty/down) |

## Live ingestion — `api/ingest.py`

| Method | Path | Description |
|---|---|---|
| POST | `/ingest/claim` | Webhook for external systems: one JSON claim (required: `component`, `description`, `root_cause`; the rest defaulted). Upserts by `id` (generated when absent). Returns `{record_id, chromadb_stored, neo4j_stored}` |
| POST | `/ingest/feed/start` | Start the simulated external feed (1 claim / 4s, one pass of 8, auto-stops) |
| POST | `/ingest/feed/stop` | Stop the feed |
| GET | `/ingest/feed/status` | `{running, emitted, pool_size, interval_seconds}` |
| GET | `/ingest/log?limit=` | Recent ingest events (in-memory ring buffer, newest first) — sources: `webhook`, `csv`, `live_feed` |

All ingestion paths (webhook, CSV import, feed) share `store_claim()` in
`services/ingest_service.py`.

**Related non-API route:** `GET /pms` (backend root, not under `/api`) serves
the PMS Console — the standalone demo app that plays the external ticket
system and POSTs to `/ingest/claim`.

## Chat assistant — `api/chat.py`

| Method | Path | Description |
|---|---|---|
| GET | `/chat/stream?message=&session_id=` | SSE — one chat turn: `sources` event (recall matches) → `text_delta`* → `done` → `[DONE]`. History kept server-side per `session_id` (in-memory, 20-turn cap). Mock mode composes the answer from real recall results. |
| POST | `/chat/reset?session_id=` | Clear a session's history |

## JIRA — `api/jira.py`

| Method | Path | Description |
|---|---|---|
| GET | `/jira/status` | `{status: live\|mock, base_url, project_key}` — live requires `JIRA_BASE_URL`/`JIRA_EMAIL`/`JIRA_API_TOKEN` |
| POST | `/jira/ticket` | Outbound (human-in-the-loop — called only from UI buttons): body `{summary, description, risk_level, record_id?, labels?}` → creates an issue (priority mapped from risk level). Returns `{key, url, mock}`. Mock without credentials; degrades to mock on live failure. |
| POST | `/jira/import` | Inbound: body `{max_results}` → fetches project issues (canned mock issues without credentials), maps them to claims, ingests via the shared `store_claim()` path (source `jira` in the ingest log) |

**Connecting real Jira (free):** Jira Cloud's Free plan (up to 10 users) and its
REST API cost nothing. Create a free site at atlassian.com, a project, and an
API token (id.atlassian.com → Security → API tokens), then set `JIRA_BASE_URL`
(`https://you.atlassian.net`), `JIRA_EMAIL`, `JIRA_API_TOKEN`, `JIRA_PROJECT_KEY`
in `aeon/backend/.env` and `docker compose up -d backend`. Outbound uses
`POST /rest/api/3/issue`; inbound uses `POST /rest/api/3/search/jql` (the current
endpoint — the deprecated `GET /rest/api/3/search` is tried as a fallback for
older instances). Both degrade to mock on any failure, so the demo never breaks.

## Integrations — `api/integrations.py`

| Method | Path | Description |
|---|---|---|
| GET | `/integrations/status` | `{chromadb:{status,records}, neo4j:{status}, claude_api:{status,model}}` — `live` vs `mock` per dependency |

## Smoke test

```bash
curl -s http://localhost:8000/api/integrations/status
curl -sN "http://localhost:8000/api/impact/stream?component=coolant_pump&change=increase%20impeller%20speed" | grep -c '"type": "result"'
```
