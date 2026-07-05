# Failure Records (`/failures`)

**File:** `aeon/frontend/src/pages/Failures.jsx`
**Backend:** `GET /api/failures/`, `GET /api/failures/similar` (in `api/failures.py`)

The browsable view of the memory itself — the historical failures and warranty
RCA records the AI reasons from. Two access modes on one page:

## 1. Browse (structured)

`GET /api/failures/?subsystem=` lists records. Source priority:

- **Live ChromaDB** (`chroma.list_records`) when the store is up — this
  includes CSV-imported claims *and* agent-written analyses, so the list
  reflects everything the system currently knows.
- **Static seed fallback** (`thermal_domain.FAILURE_RECORDS`) when ChromaDB is
  down — the mock-fallback rule in action.

Each card shows: record id, severity chip (color-coded critical/high/medium/
low), component, subsystem, platform, claims count + warranty cost, the
description, root cause, and corrective action.

Subsystem dropdown filters thermal vs powertrain (client-triggered refetch).

## 2. Semantic search (the vector store, hands-on)

The search box calls `GET /api/failures/similar?q=` — the same two-stage
retrieval used by the agent ([../retrieval.md](../retrieval.md)). Results
render in a cyan "Memory search" panel with blended similarity % and root
cause.

This is the page where you can *feel* the vector store: search
**"coolant loss with white smoke"** — no record contains those exact words
together, but the EGR cooler record (`wf_seed_005`, coolant ingestion into
intake → white exhaust smoke) comes back on meaning alone. After a CSV import,
**"hose collapsing under suction"** finds `wc_2026_0116`, proving imported
data became live memory.

## Implementation notes

- Search state is separate from browse state — clearing search restores the
  full list without a refetch.
- Records written by the agent have `status=design_analysis` and appear here
  too (they're memory like everything else); the Risk Register is the curated
  view of just those.

## Demo script

Secondary beat, best used to answer "what data is this built on?": filter,
scroll two records, then run the white-smoke search to show semantic recall
in isolation from the AI.
