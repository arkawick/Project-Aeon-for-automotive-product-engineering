# Two-Stage Retrieval

`aeon/backend/services/rerank.py` — the quality core of memory recall, adopted
from a production RCA system's retrieval pipeline.

## Why not plain vector search

Pure cosine similarity finds records that *read* similar. Engineering wants
records that are *the same kind of problem on the same kind of part*. A
thermostat record can out-score a pump record on wording alone. The fix is the
classic two-stage pattern: wide vector recall, then a domain-aware re-rank.

## Stage 1 — wide recall

```python
hits = await chroma.search_similar(query_text, top_k=RECALL_K)  # RECALL_K = 10
```

Recall 10 candidates instead of the 3 we'll show, so stage 2 has something to
promote.

## Stage 2 — weighted re-rank

Each candidate is re-scored:

```
score = 0.60 · vector_cosine
      + 0.15 · soft_eq(query.component,    candidate.component)
      + 0.10 · soft_eq(query.failure_mode, candidate.failure_mode)
      + 0.05 · soft_eq(query.subsystem,    candidate.subsystem)
      + 0.05 · soft_eq(query.platform,     candidate.platform)
      + 0.05 · recency(candidate.created_at)
```

- `soft_eq(a, b)`: exact (case/space-insensitive) match → 1.0; otherwise
  Jaccard token overlap × 0.6 (weak fuzzy credit).
- `recency`: ≤90 days → 1.0, ≤1 year → 0.5, older → 0.2. Recent failures matter
  more; this also boosts freshly written agent analyses.
- **Missing context doesn't penalize:** if the caller didn't supply e.g.
  `platform`, that weight is redistributed onto Jaccard overlap between the
  query text and the candidate's stored document — so scores stay comparable
  with or without context.

Every returned hit carries three explainability fields:

| Field | Meaning |
|---|---|
| `similarity` | the blended score — what the UI shows and thresholds act on |
| `vector_similarity` | the raw cosine, kept for transparency |
| `match_reasons` | human-readable list, e.g. `["68% semantic", "same component"]` |

## Fix-evidence filter

`require_fix_evidence=True` drops candidates whose `corrective_action` is empty
— a record with no recorded fix shouldn't drive recommendations (pattern from
the reference system's `has_fix_evidence`). If the filter would empty the set,
it falls back to the unfiltered hits **and says so**: with `return_meta=True`,
`recall()` returns `(hits, meta)` where `meta.used_fallback` and
`meta.filter_message` let callers surface the degradation instead of hiding it
(shown in the impact page's progress step and the agent's memory event).

## Calibration — thresholds are on the blended scale

Blended scores run lower than raw cosine (vector is only 60% of the weight).
All thresholds were re-calibrated accordingly — **never compare them to cosine
values**:

| Consumer | Threshold | Meaning |
|---|---|---|
| Change Impact "strong match" banner | `similarity ≥ 0.45` | shows the recall banner |
| Agent best-match event + result `memory_match` | `similarity ≥ 0.5` | "Found strong match: …" |
| Agent prompt citation rule | ≥ 50% | the LLM must cite the record |

Reference behavior on the demo query ("Increase impeller speed by 15%...",
component=coolant_pump): `wf_seed_004` ≈ 0.58 blended (0.56 cosine),
`wf_seed_007` ≈ 0.47 blended (0.38 cosine — promoted by field agreement).

## Call sites

| Caller | Context passed | Evidence filter |
|---|---|---|
| Agent pre-flight (`search_memory_node`) | request context, else component mined from query text | ✅ |
| Agent tool `search_failure_memory` | none | ❌ |
| Impact analyzer (step 4) | `{component, subsystem}` | ✅ |
| `GET /api/failures/similar` | optional `component=` | ❌ |
| `GET /api/memory/search` | optional `component=`, `subsystem=` | ❌ |
