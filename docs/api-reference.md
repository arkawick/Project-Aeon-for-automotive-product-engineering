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
| POST | `/jira/seed` | Pushes the curated quality issues (`MOCK_JIRA_ISSUES`) into the real Jira project, encoding component/subsystem/failure_mode/severity in **labels** (`cmp__`/`sub__`/`mode__`/`sev__`) and root-cause/corrective-action/platform in the **description**. Idempotent by summary. Returns `{configured, created, skipped, keys, errors, project}`. Enables a rich live round-trip. |
| POST | `/jira/import` | Inbound: body `{max_results}` (default 60) → JQL-fetches project issues **filtered to the `aeon-quality` label** so only seeded issues import (canned mock issues without credentials, or if none seeded yet), decodes their labels/description back into structured claims, ingests via the shared `store_claim()` path (source `jira` in the ingest log). Returns `{fetched, imported, chromadb_stored, neo4j_stored, records, mock}`. |

**Connecting real Jira (free):** Jira Cloud's Free plan (up to 10 users) and its
REST API cost nothing. Create a free site at atlassian.com, a project, and an
API token (id.atlassian.com → Security → API tokens), then set `JIRA_BASE_URL`
(`https://you.atlassian.net`), `JIRA_EMAIL`, `JIRA_API_TOKEN`, `JIRA_PROJECT_KEY`
in `aeon/backend/.env` and `docker compose up -d backend`. Outbound uses
`POST /rest/api/3/issue`; inbound uses `POST /rest/api/3/search/jql` (the current
endpoint — the deprecated `GET /rest/api/3/search` is tried as a fallback for
older instances). Because a real project is full of generic tickets that carry no
engineering fields, seed first (`POST /api/jira/seed`) then import — the
structured label/description round-trip is what makes a live import enrich the
graph. Both degrade to mock on any failure, so the demo never breaks.

## Integrations — `api/integrations.py`

| Method | Path | Description |
|---|---|---|
| GET | `/integrations/status` | `{chromadb:{status,records}, neo4j:{status}, claude_api:{status,provider,model}}` — `live` vs `mock` per dependency. The `claude_api` slot is the generic LLM: `provider` is `anthropic`/`azure`/`mock` and `model` the active model id. |

**Choosing an LLM provider:** set one of the following in `aeon/backend/.env`
(then `docker compose up -d backend`), or leave everything blank for mock mode:

- **Anthropic:** `ANTHROPIC_API_KEY` (+ optional `CLAUDE_MODEL_ID`, default `claude-opus-4-8`).
- **Azure OpenAI:** `AZURE_OPENAI_ENDPOINT` + `AZURE_OPENAI_API_KEY` (+ `AZURE_OPENAI_DEPLOYMENT`, default `gpt-5-mini`; `AZURE_OPENAI_API_VERSION`, default `2024-12-01-preview`). The endpoint may be a standard `*.openai.azure.com` resource or a custom API-Management gateway URL up to the deployment segment — either works.
- `LLM_PROVIDER=azure|anthropic` forces one; blank auto-detects (Azure key wins).

## Smoke test

```bash
curl -s http://localhost:8000/api/integrations/status
curl -sN "http://localhost:8000/api/impact/stream?component=coolant_pump&change=increase%20impeller%20speed" | grep -c '"type": "result"'
```
