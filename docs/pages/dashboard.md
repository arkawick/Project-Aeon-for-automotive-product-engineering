# Dashboard (`/`)

**File:** `aeon/frontend/src/pages/Dashboard.jsx`

The landing page — a pure **overview**: system health, live memory count,
navigation, and the demo script. All ingestion *actions* (seed, CSV upload,
live feed) live on the [Data Sources](data-sources.md) page; the Dashboard
links there instead of duplicating buttons.

## Sections

1. **System status pills** — one per dependency (ChromaDB, Neo4j, and the LLM
   provider — Claude or Azure OpenAI), each showing `live` or `mock`. Backed by
   `GET /api/integrations/status` (which also reports the active LLM `provider`
   and `model`) and `GET /api/memory/status`. This is the honest-mode indicator:
   the demo works either way, and judges can see exactly what's real.
2. **Failure memory summary** — the live record count with a
   "Manage data sources →" link. **Polls every 3 seconds**, so if the live
   feed is running on another page, the count visibly climbs here too.
3. **Feature cards, grouped like the sidebar** — Ingestion / Engineering /
   AI Intelligence, one card per page with a one-line description. The
   grouping mirrors the nav so the mental model is consistent.
4. **Demo flow card** — the five-step rehearsal script with in-app links:
   Data Sources (seed + feed + curl) → Change Impact (recall moment) →
   Design Analysis (deep review) → Risk Register (auditable memory) →
   Co-Failure (generality).

## Implementation notes

- All fetches are non-blocking with `.catch()` fallbacks — a dead backend
  renders the page with `mock` pills rather than crashing.
- The 3-second polling interval is cleared on unmount.

## Demo script

Open here for 20 seconds: point at the status pills ("every dependency
degrades gracefully — nothing in this demo can hard-fail"), note the record
count, then follow the demo-flow card links in order.
