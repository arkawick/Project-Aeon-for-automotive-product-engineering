# Knowledge Graph (`/graph`)

**File:** `aeon/frontend/src/pages/GraphView.jsx`
**Backend:** `GET /api/memory/graph` (in `api/memory.py`)

Full-screen visualization of the Neo4j failure graph — the structural half of
Aeon's memory ([../memory-layer.md](../memory-layer.md)).

## What it renders

`GET /api/memory/graph` returns `{nodes: [{id, label}], edges: [{source,
target, type}]}`:

- **Live path** — `neo4j_store.get_full_graph()`: one Cypher `MATCH (n)-[r]->(m)`
  over the whole store, normalized to the nodes/edges shape. After seeding,
  that's FailureRecords → OCCURRED_IN → Components → PART_OF → Subsystems,
  HAS_MODE → FailureModes, RESOLVED_BY/MITIGATED_BY → CorrectiveActions —
  including CSV-imported claims and agent-written analyses.
- **Fallback path** — when Neo4j is empty or down, `_mock_graph()` builds the
  same shape from static `thermal_domain` data (components + edges + records),
  so the page never renders blank.

## UI

`react-force-graph-2d` force layout, custom canvas painter (node radius by
label, text labels when zoomed), color legend by node label:

| Label | Color |
|---|---|
| FailureRecord | orange |
| Component (+ typed variants: Actuator, HeatExchanger, Sensor, …) | blue |
| FailureMode | red |
| CorrectiveAction | green |
| Subsystem | purple |

Click a node for a detail card; refresh button refetches. The page uses the
full-height layout (`FullLayout` in `App.jsx`) since the canvas wants every
pixel.

## Reading the graph in a demo

Three stories are visible at a glance:

1. **Hub failure modes** — `pump_cavitation_erosion` has *two* FailureRecord
   neighbors (wf_seed_004, wf_seed_007): the same mode recurring across
   platforms. Recurrence is the problem statement, drawn as a picture.
2. **Shared corrective actions** — a CorrectiveAction node with multiple
   MITIGATED_BY in-edges is a proven fix pattern (`use_count` increments in
   the store each time).
3. **Multi-subsystem breadth** — the seed is thermal/powertrain, but after
   importing the JIRA quality issues and PMS/webhook claims the graph spans
   **12 subsystems** (braking, battery, electrical, transmission, suspension,
   steering, hvac, emissions, adas, infotainment, …), each a purple Subsystem
   hub with its own components and failure modes. Proves the schema generalizes
   with data alone, not code.

## Demo script

Optional closing beat: "everything you've seen — the recall, the impact
analysis, the register — is walking this graph and its vector twin. Here's
the whole organizational memory in one picture, and it grows with every
analysis and every imported claim."
