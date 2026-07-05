# Risk Register (`/register`)

**File:** `aeon/frontend/src/pages/RiskRegister.jsx`
**Backend:** `GET /api/design/register` (in `api/design.py`)

A living, DFMEA-style register of **every design analysis Aeon has ever run**.
This page is the visible proof of the memory write-back loop: analyses aren't
transient chat answers — they're durable, auditable records that also feed
future recall.

## Where the rows come from

There is no separate database. The register reads ChromaDB records whose
metadata has `status == "design_analysis"` — exactly the records written by
`store_analysis_to_memory()` in `agents/graph.py` after every analysis
(real *and* mock mode). One store, two views: the same record is
simultaneously a register row here and a recall candidate in retrieval.

Row fields: analysis query (title), component, subsystem, top predicted
failure mode, risk level badge, risk score, confidence, date, plus the full
assessment summary and recommendations in the expandable detail row.

Older records written before `risk_score` persistence get a score derived
from severity (`critical→85, high→75, medium→50, low→25`) so nothing renders
blank.

## UI behavior

- **Sort toggle** — `Newest` (default, by `created_at`) or `Highest risk`
  (by score). Client-side sort over the fetched rows.
- **Expandable rows** — click any row to reveal the assessment text,
  recommendations, and confidence. Implemented as a second `<tr>` inside a
  keyed `<Fragment>`.
- **Refresh** button re-fetches (useful mid-demo after running an analysis in
  another tab).
- **Empty state** links to Design Analysis, since running one is the only way
  rows appear.

## Why it matters (the pitch argument)

Without this page, "the system learns from every analysis" is a claim.
With it, it's a 5-second proof: run an analysis on `/design`, click
`/register`, and the new row is already there. It also reframes Aeon from
"a chatbot for engineers" into "an organizational risk memory" — the register
is what a quality lead would actually audit.

## Demo script

Do this *after* the Design Analysis demo beat: "…and notice Aeon didn't just
answer — it filed the analysis. Here's the register: every assessment, its
risk score, and its recommendations, permanently on record and searchable by
the next engineer who touches this component."

## Resetting

The register accumulates across demo rehearsals. To wipe:
`docker compose down -v` (destroys both store volumes) → `up -d` → re-seed.
Or leave the history — a lived-in register demos the accumulation story well.
