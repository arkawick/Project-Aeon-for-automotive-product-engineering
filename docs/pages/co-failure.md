# Co-Failure Coupling (`/cofailure`)

**File:** `aeon/frontend/src/pages/CoFailure.jsx`
**Backend:** `GET /api/cofailure/stream` → `services/cofailure_service.py`

Mines the warranty history for components that **fail together** — coupling
the BOM doesn't show. Adapted from the original Aeon's "Co-Change" (which
mined git commits for files that change together); the analogy holds exactly:
commits → warranty claims, files → components.

## Mining algorithm (`_pairs`)

Deterministic, no AI required:

1. Group failure records by `platform` (a P310 failure can't co-occur with a
   P290 failure).
2. Within each platform, every pair of records on *different* components whose
   `miles_at_failure` fall within **25,000 miles** of each other counts as one
   co-occurrence — proxy for "failing in the same life phase".
3. Coupling strength = `co_occurrences / min(failures_A, failures_B)`
   (confidence-style normalization: a pair scores 100% when the rarer
   component *always* fails alongside the other).
4. Pairs sorted by coupling desc, filterable by `min_coupling` and `subsystem`.

The math runs over whatever records exist — seeded, CSV-imported, and
agent-written alike.

## AI insight

After mining, one LLM call (via `core/llm.py` — Claude or Azure OpenAI)
summarizes the engineering significance of the top pairs (shared coolant loop,
common root causes like coolant chemistry or pressure cycling, DFMEA
implication). Static fallback text without a provider configured.

## UI structure

- Subsystem filter (`all` / `thermal` / `powertrain`) + mine button + stats.
- **AI coupling insight** card (cyan).
- **Pairs table** — component pair, co-occurrence count, coupling bar
  (red ≥80%, amber ≥50%, cyan below) with percentage.

## SSE events

`step:load` → `step:mine` → `step:pairs` (top 3 preview) → `step:insight` →
`result {pairs, nodes, edges, insight, stats}`. (`nodes`/`edges` are provided
for a future graph rendering; the current UI uses the table.)

## Demo script

Run with subsystem `powertrain` — this is the generality cameo: the same
mining works on a different subsystem because every record carries a
`subsystem` tag, answering "does this only work for cooling systems?" live.
Note honestly: with 16 seed records the co-occurrence counts are small;
importing more claims (CSV) densifies the couplings.
