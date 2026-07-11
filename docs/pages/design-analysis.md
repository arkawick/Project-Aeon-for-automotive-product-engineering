# Design Analysis (`/design`)

**File:** `aeon/frontend/src/pages/DesignAnalysis.jsx`
**Backend:** `GET /api/design/stream`, `GET /api/design/research/stream`
(the LangGraph agent — see [../agent.md](../agent.md))

The flagship page: describe a proposed design or design change in plain
language; the agent searches failure memory, warranty RCA, and simulations,
then returns a probabilistic risk assessment with recommendations.

## UI walkthrough

1. **Input card** — free-text query, `Quick` / `Deep review` mode toggle,
   example queries when idle. Enter runs; Shift+Enter newlines.
2. **Agent trace** — a live console of the agent's work, fed by SSE events:
   node starts ("Searching failure memory…"), memory results (cyan dot),
   memory write confirmation (green dot), and the model's token stream
   (`text_delta` events appended to a typing indicator). This panel is what
   makes the agent *legible* — judges watch it think.
3. **Risk banner** — level + score + confidence, the summary (which cites
   memory matches by id and age), then three probabilistic-safety elements:
   - **Failure probability distribution** — horizontal bars per cause
     (red ≥50%, amber ≥25%), parsed from `result.probability_distribution`.
   - **"Also consider"** — `alternative_possibilities` inline list.
   - **Caveat** — italic note: pattern analysis, not a diagnosis.
4. **Failure memory match card** — the recall moment: record id, blended
   similarity %, age, past root cause and fix.
5. **Predicted failure modes** — per mode: likelihood chip (high/medium/low),
   mode name, rationale.
6. **Design recommendations** — checklist of concrete improvements.
7. **Validation roadmap** (deep-review mode only) — the "where to start"
   section: tests to perform, simulations to re-run, components to review
   (each with HIGH/MEDIUM/LOW priority chip, frequency like "2/2 similar
   records", and rationale), plus experts to consult. Adopted from the
   reference production RCA system's diagnostic-roadmap concept, translated
   to design-freeze validation.
8. **Related records** — similar failure ids as links-of-record.

## Event handling (implementation)

`streamDesignAnalysis(query)` / `streamDesignResearch(query)` in `lib/api.js`
return an `EventSource`. The page reducer:

- `text_delta` → append to `liveText`
- `result` → set the structured result (renders sections 3-8)
- `error` → red trace line, state `error`
- anything with `message` → trace line (kind-colored dot)
- literal `[DONE]` → close, state `done`

The EventSource is closed on unmount/abort (`esRef` + cleanup effect).

## Mock vs live

Without an LLM provider configured (no Anthropic or Azure OpenAI key) the
backend streams a scripted but fully populated result (cavitation scenario) with
simulated token streaming — the page is indistinguishable in structure. With a
provider set (`LLM_PROVIDER` / auto-detect), everything is generated live from
recalled evidence via `core/llm.py` (Claude or Azure OpenAI). Both paths write
the analysis to memory, so the Risk Register gains a row either way.

Note: because live runs write the analysis back as an `aeon_*` record, repeated
runs of the same query can eventually out-rank the seed warranty records in
recall — run `reset-demo.ps1` before a demo to restore the `wf_seed_004` hero
match (see [../agent.md](../agent.md)).

## Demo script

Run "Increase coolant pump impeller speed by 15% to improve flow" in **Deep
review** mode. Narrate the trace ("it found the P310 cavitation campaign from
8 months ago"), the probability bars ("probabilistic, not oracular"), and end
on the validation roadmap ("this is what the design team does Monday morning").
Then jump to the Risk Register to show the analysis was remembered.
