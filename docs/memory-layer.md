# Memory Layer — ChromaDB + Neo4j

Aeon's differentiator is **failure memory**. It is split across two databases
with complementary retrieval modes:

| | ChromaDB | Neo4j |
|---|---|---|
| Type | Vector database | Graph database |
| Answers | "Have we seen something **like this** before?" | "What is **connected to** what?" |
| Retrieval | Semantic similarity (cosine over embeddings) | Cypher graph traversal |
| Wrapper | `aeon/backend/memory/chroma_store.py` | `aeon/backend/memory/neo4j_store.py` |
| Port | 8001 (host) → 8000 (container) | 7474 (browser) / 7687 (bolt) |
| Volume | `chroma_data` | `neo4j_data` |

Both wrappers follow the same defensive pattern: connect once at startup (they
are singletons from `core/instances.py`), and **no-op gracefully** when the
service is unreachable — every public method returns an empty/False result
instead of raising, so the app keeps working.

---

## ChromaDB — semantic failure memory

### What gets stored

Collection: `failure_memory`, cosine distance (`{"hnsw:space": "cosine"}`).

Each failure record becomes one document. The embedded text is a composition
(`store_failure` in `chroma_store.py`):

```
Description: <description>
Root cause: <root_cause>
Corrective action: <corrective_action>
Symptoms: <symptoms[:500]>
```

ChromaDB embeds this with its built-in local model (all-MiniLM-L6-v2, 384-dim)
— **no external API is involved in embedding or recall**, which is why memory
recall works without any API key.

### Metadata schema

Stored alongside each document and used by the re-ranker and the UI:

| Key | Example | Notes |
|---|---|---|
| `record_id` | `wf_seed_004` | |
| `component` | `coolant_pump` | field re-rank signal |
| `subsystem` | `thermal` / `powertrain` | field re-rank signal, UI filter |
| `failure_mode` | `pump_cavitation_erosion` | field re-rank signal |
| `platform` | `P310 sedan` | field re-rank signal |
| `severity` | `critical` | |
| `root_cause`, `corrective_action`, `symptoms` | truncated copies | UI display + evidence filter |
| `claims`, `warranty_cost_usd`, `miles_at_failure` | ints | UI display |
| `created_at` | ISO 8601 | recency scoring |
| `detected_stage` | `field` / `design` | |
| `status` | `resolved` / `imported` / `design_analysis` | `design_analysis` rows = Risk Register |
| `risk_score`, `risk_level`, `confidence` | on agent-written rows | Risk Register columns |

### Write paths (four)

1. **Seed** — `POST /api/memory/seed` upserts the 16 records from
   `data/thermal_domain.py`. Idempotent (upsert by id).
2. **CSV import** — `POST /api/memory/import` parses a warranty-claims CSV
   (required columns: `component`, `description`, `root_cause`; everything else
   defaulted). Tolerates Excel BOM, generates ids, skips bad rows with
   per-line errors.
3. **Live ingestion webhook** — `POST /api/ingest/claim`, one JSON claim per
   call. This is the external-system integration (PMS Console, feed simulator,
   curl, and the **JIRA import** `POST /api/jira/import` all use it). JIRA issues
   are first seeded into a real project by `POST /api/jira/seed` (structured
   fields encoded in labels + description) so a live import returns rich records.
4. **Agent write-back** — `store_analysis_to_memory()` in `agents/graph.py`
   stores every design analysis (real or mock mode) with
   `status=design_analysis` (`aeon_*` ids). Note: these are *predictions*, not
   evidence — see the grounding/self-reference note in [agent.md](agent.md) and
   the `reset-demo.ps1` helper.

Paths 2, 3, and the JIRA import share `store_claim()` in
`services/ingest_service.py` (normalize → upsert both stores → append to the
ingest log); `created_at` is set to ingestion time, which feeds the re-ranker's
recency bonus. Seed records span thermal/powertrain; ingested claims broaden the
graph to 12 subsystems.

### Read paths

- `search_similar(query, top_k)` — raw cosine query. Always accessed through
  the two-stage `recall()` wrapper in practice ([retrieval.md](retrieval.md)).
- `list_records(limit)` — backs `/api/failures/` and `/api/design/register`.
- `count()` — dashboard status.

### Failure mode

ChromaDB down → all methods return `[]`/`False`/`0`; `/api/failures/` falls back
to the static seed list; recall banners simply don't fire. `docker compose down -v`
wipes the volume → re-seed.

---

## Neo4j — the failure graph

### Schema

```
(FailureRecord {id, severity})─[:OCCURRED_IN]→(Component {id})─[:PART_OF]→(Subsystem {name})
(FailureRecord)─[:HAS_MODE]→(FailureMode {name})
(FailureRecord)─[:RESOLVED_BY]→(CorrectiveAction {description, use_count})
(FailureMode)─[:MITIGATED_BY]→(CorrectiveAction)
```

All writes go through one `MERGE`-based Cypher statement (`_sync_store_failure`)
so re-seeding/re-importing never duplicates nodes; `use_count` on a corrective
action increments each time another record resolves to it.

### Queries (public async API of `neo4j_store.py`)

| Method | Cypher intent | Used by |
|---|---|---|
| `find_failure_modes(component_id)` | all failure modes + corrective actions + occurrence counts for a component | agent tool `query_failure_graph` |
| `get_mode_history(failure_mode)` | all records + fixes for a mode | available to future features |
| `get_full_graph()` | every node + edge, normalized to `{nodes, edges}` | Knowledge Graph page |
| `get_top_failure_modes(limit)` | modes ranked by record count | `/api/memory/top-modes`, dashboard |
| `get_record_graph(record_id)` | one record's neighborhood | available to future features |

The driver runs synchronously; every call is wrapped in `asyncio.to_thread` so
the FastAPI event loop never blocks.

### Neo4j cold-start race (now self-healing)

Known gotcha (inherited from the original Aeon): on the **first boot with fresh
volumes**, Neo4j's bolt port comes up *after* the backend singleton tried to
connect, so `Neo4jStore` initially enters no-op mode. Symptom: `POST
/api/memory/seed` reports `neo4j_stored: 0` while `chromadb_stored: 16`.

`Neo4jStore` now **self-heals**: `_ensure_driver()` retries the connection
(throttled to once every 5 s) on the next store/read call, so the graph recovers
on its own without a backend restart — every public async method guards on
`self.driver is None and not await asyncio.to_thread(self._ensure_driver)`. If it
still reports 0, check the backend log for `[Neo4jStore] Connection failed`.

### Failure mode

Neo4j down → graph queries return empty; the agent tool falls back to the static
records in `thermal_domain.py`; the Knowledge Graph page renders the static
component graph built by `/api/memory/graph`'s `_mock_graph()`.

---

## Why two databases (the judge answer)

Vector search finds **similar-sounding** failures — it caught
"increase impeller speed" ≈ "NPSH margin erased by increased speed map" without
any shared keywords. But it cannot answer structural questions: *which corrective
actions fixed failure modes on components downstream of the pump?* That's a
multi-hop traversal — the graph's job. One store finds *what it's like*; the
other explains *how it connects*. The production reference system used the same
pairing (Azure AI Search + Cosmos Gremlin).

The Assistant makes this concrete via **GraphRAG** (`services/graphrag.py`,
see [pages/assistant.md](pages/assistant.md)): a question's vector matches are
the *anchors*, then the graph is traversed from them to pull in known failure
modes, cross-platform sibling records, proven mitigations, and downstream
components. In testing, a question whose top-3 vector hits *missed* the
canonical cavitation record still surfaced it through the graph expansion —
the clearest demonstration of why both stores exist.
