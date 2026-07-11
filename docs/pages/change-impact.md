# Change Impact (`/impact`)

**File:** `aeon/frontend/src/pages/ImpactAnalysis.jsx`
**Backend:** `GET /api/impact/stream` → `services/design_impact_service.py`

The blast-radius view for a design change: pick a component, describe the
change, and watch it propagate through the system graph with historical
failure evidence and an AI risk verdict layered on top. Adapted from the
original Project Aeon's "Blast Radius" (which analyzed GitHub PRs); the graph
schema translation is:

```
(PR)-[:CHANGED]->(File)-[:IMPACTS]->(Service|Test|Config)          # original
(DesignChange)-[:MODIFIES]->(Component)-[:AFFECTS]->(Component...) # Aeon automotive
(Component)-[:HAS_FAILURE_MODE]->(FailureMode)-[:EVIDENCED_BY]->(FailureRecord|Simulation)
```

## The five analysis steps (SSE `step` events)

The service is one async generator (`analyze_design_impact`) yielding progress
as it builds the graph:

1. **resolve** — validate the component against `thermal_domain.COMPONENTS`.
2. **propagate** — BFS over `COMPONENT_EDGES` (`downstream_of`, max 2 hops):
   which components does this change reach? Each hop becomes an `AFFECTS` edge.
3. **history** — attach every historical failure record on the impacted set:
   `HAS_FAILURE_MODE` and `EVIDENCED_BY` edges, plus the aggregate warranty
   cost ("$761k at stake").
4. **memory_recall** — the signature moment: two-stage retrieval
   ([../retrieval.md](../retrieval.md)) with `{component, subsystem}` context
   and the fix-evidence filter. Matches ≥ 0.45 blended similarity trigger the
   cyan Failure Memory banner and add `RECALLS` edges from the change node.
   If the evidence filter had to fall back, the step message says so
   (`used_fallback`).
5. **risk** — the LLM renders a verdict (`risk_level`, `risk_score`, `verdict`,
   `recommendation`) from the assembled evidence JSON; deterministic mock
   fallback without a key (HIGH if historical failures exist on the impacted
   set, MEDIUM otherwise).

## UI structure

- **Left panel** — component dropdown (from `/api/failures/components`),
  change textarea, four example changes, live progress list, impact stats
  (components reached / past failures / warranty $ / simulations), legend.
- **Risk banner** — colored by level, shows verdict + recommendation, flags
  `(mock — no API key)` honestly.
- **Failure Memory banner** — recalled records with blended similarity % and
  platform/root-cause context.
- **Force graph** (`react-force-graph-2d`) — custom canvas node painter
  (halo around the DesignChange node, labels at zoom ≥ 0.9), edge colors by
  type (orange MODIFIES, red HAS_FAILURE_MODE, cyan RECALLS), click-to-inspect
  node detail panel (warranty cost, sim status, memory similarity, etc.).

## Demo script

`coolant_pump` + "Increase impeller speed by 15% to improve coolant flow":
propagates to ~10 components, attaches the two cavitation campaigns
(wf_seed_004/007) and failing CFD `sim_cfd_012`, recalls wf_seed_004 at ~58%
("same component, same subsystem"), risk HIGH 78. Narrate the warranty-cost
stat — "history says getting this wrong cost $529k across two platforms."
