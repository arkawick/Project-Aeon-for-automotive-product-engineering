# Data Sources (`/sources`)

**File:** `aeon/frontend/src/pages/DataSources.jsx`
**Backend:** `api/ingest.py` + `services/ingest_service.py`

The ingestion page: shows the ways data enters failure memory and proves
the ingestion API is **live** — records stream in while you watch, and the
memory count climbs.

## The sources (one shared write path)

The memory-write doors all converge on `store_claim()` in
`services/ingest_service.py` — normalize → upsert into ChromaDB + Neo4j →
append to the ingest log. (**JIRA seed** is the exception: it writes *to Jira*,
not to memory — a one-time setup so the subsequent JIRA import returns rich
records.) One code path, many doors:

| Source | Trigger | Production counterpart |
|---|---|---|
| **Batch seed** | button → `POST /api/memory/seed` | initial historical backfill |
| **CSV import** | file upload → `POST /api/memory/import` | periodic claims-export drop |
| **JIRA seed** | `POST /api/jira/seed` | pushes the curated quality issues into the real JIRA project (labels + description encode component/failure/root-cause), so a live import round-trips graph-enriching data instead of `unclassified` records; idempotent by summary |
| **JIRA import** | button → `POST /api/jira/import` | quality issues pulled from the JIRA project — JQL filters to the `aeon-quality` label so only seeded issues import (canned mock issues without credentials, or if nothing is seeded yet) |
| **Live ingestion API** | `POST /api/ingest/claim` (webhook) | the problem-management / warranty system pushing claims continuously |

## The live feed simulator — labeled honesty

There is no real external ticket system at a hackathon, so the page includes a
**simulated feed**: Start feed → the backend emits one synthetic claim every
4 seconds from a fixed pool of 8 (`LIVE_FEED_POOL`), through the same
`store_claim()` path, then auto-stops after one pass. Design choices that
matter for a live demo:

- **Bounded** (one pass of 8, then auto-stop) — no runaway background writes
  changing your rehearsed numbers.
- **Fixed record ids** (`wc_live_001…008`) — re-running the feed upserts
  instead of piling up duplicates.
- **Off by default, button-controlled** — nothing mutates state until you
  flip it on during its demo beat.
- **Labeled** in the UI as a simulated stand-in for the external system's
  webhook. The endpoint is real; only the caller is simulated.

## The PMS Console — the "external application"

`http://localhost:8000/pms` serves a small standalone web app styled as a
corporate **Problem Management System** (light enterprise theme — deliberately
nothing like Aeon's dark UI). It's linked from the sidebar's Ingestion section
as **PMS Console ↗** (external-link icon + live online dot, the same pattern
the original Aeon used for Odysseus). Implementation: one self-contained HTML
file (`aeon/backend/pms_console.html`) served by a FastAPI route in `main.py`
— being on port 8000 instead of 3000 makes it read as a genuinely separate
site.

A quality engineer "files a ticket" there (component, description, root cause,
severity, platform, costs — with a *Fill sample ticket* button cycling through
a large prepared set spanning many subsystems: thermal, powertrain, braking,
battery, electrical, transmission, suspension, steering, hvac, emissions, adas),
and on submit the console POSTs to `/api/ingest/claim` and shows the returned
record id. Switch back to Aeon → the ticket is in the
ingest log, memory count up, immediately searchable. Demo line: "this is the
KPM-style ticket system on the left, Aeon on the right — the integration is
the same webhook a production system would use."

## The curl proof (the genuinely external client)

The page shows a copyable `curl` for `POST /api/ingest/claim`. Running it from
any terminal — outside the app, outside Docker — makes the claim appear in the
ingest log within 2 seconds (the page polls every 2s). This is the strongest
possible answer to "is the API real?": the audience watches an external
process feed the memory. Claims sent without an `id` get one generated;
sending the source system's own id makes ingestion idempotent (upsert).

## Ingestion API health indicator

The page header shows a live status chip — **"Ingestion API online — accepting
claims"** (green, pulsing) or **"Ingestion API offline"** (red). It is not
cosmetic: the page polls `GET /api/ingest/feed/status` every 2 seconds anyway,
and the chip reflects whether that poll *actually succeeds*. If the backend
goes down mid-demo, the chip flips to red within 2 seconds. Demo line: "this
is the endpoint the external claims system points its webhook at — and you can
see it's up and accepting."

## Ingest log

`GET /api/ingest/log` returns the last 100 ingest events (in-memory ring
buffer, newest first): timestamp, source chip (API webhook / CSV import /
Live feed), record id, component, description. The page renders it as an
auto-refreshing tail. Note: the buffer is in-memory — a backend restart clears
the log (the *records* persist in the stores).

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/ingest/claim` | webhook — one JSON claim (required: `component`, `description`, `root_cause`) |
| POST | `/api/ingest/feed/start` / `/feed/stop` | control the simulator |
| GET | `/api/ingest/feed/status` | `{running, emitted, pool_size, interval_seconds}` |
| GET | `/api/ingest/log?limit=` | recent ingest events |

## Demo script

1. Point at the record counter. Press **Start feed** — claims tick into the
   log every 4s, counter climbs. "In production this is the ticket system's
   webhook; here it's simulated, but the API is real —"
2. **Copy curl**, run it in a visible terminal → the radiator claim appears in
   the log. "— that was an external process, live."
3. Stop the feed, then hop to Failure Records and semantic-search a phrase
   from a just-ingested claim (e.g. *"fan cutting out in humid coastal
   weather"* → `wc_live_002`). "Ingested thirty seconds ago, already
   recallable memory. The database improves continuously — no retraining, no
   redeploy."
