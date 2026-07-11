# The Design-Risk Agent (LangGraph)

`aeon/backend/agents/graph.py` — a LangGraph `StateGraph` that turns a
free-text design question into a structured, evidence-cited risk assessment.

## Graph shape

```
START → search_memory → call_claude ⇄ execute_tools   (tool loop, max 8/15 iters)
                             │
                             ▼
                        synthesize → memory_writer → END
```

| Node | What it does |
|---|---|
| `search_memory` | Pre-flight: two-stage recall from ChromaDB (+ Neo4j failure modes for components mentioned in the query). Formats matches with relative timestamps ("8 months ago") and similarity %, injects them into the system prompt so the model can cite them naturally. Mines the component from the query text when the request didn't specify one. |
| `call_claude` | Runs one LLM turn via the provider-agnostic layer (`llm.run_turn` in `core/llm.py` — Claude or Azure OpenAI, per `LLM_PROVIDER`) with the tool schemas. Emits `text_delta` events (from the turn's text chunks) for the live trace panel and appends the normalized assistant message to history. |
| `execute_tools` | Runs every tool call from the last `LLMTurn`, feeds `tool_result`s back (neutral format, translated per provider). Loops to `call_claude` while `stop_reason == "tool_use"` (cap: 8 iterations quick / 15 research). |
| `synthesize` | Extracts the JSON result from the model's final text (fence-tolerant regex). If parsing fails, builds a best-effort result from the memory matches alone. Merges `memory_matches`, dedupes `actions_taken`, enforces `risk_level` from score. |
| `memory_writer` | Persists the analysis via `store_analysis_to_memory()` — see Write-back below. |

State is a `TypedDict` (`AgentState`) with `Annotated[list, operator.add]`
accumulators for `events` and `actions_taken`, so every node can append
trace events that the SSE endpoint streams out in order.

## Tools (TOOL_MAP)

| Tool | Backing | Purpose |
|---|---|---|
| `search_failure_memory` | ChromaDB via `recall()` | semantic search over failures/RCA ("call this first — always") |
| `query_failure_graph` | Neo4j `find_failure_modes`, static fallback | known failure modes + fixes for a component |
| `get_component_info` | `thermal_domain.py` | component metadata + downstream impacts (BFS over edges) |
| `get_simulation_results` | `thermal_domain.py` | CFD/FEA/thermal-cycle outputs |
| `get_warranty_stats` | `thermal_domain.py` | claims, cost, modes, avg miles-at-failure |

## Result contract

Both modes return (see `RESULT_SCHEMA_SNIPPET` in the code):

```jsonc
{
  "summary": "...",                       // cites memory matches explicitly
  "risk_score": 78, "risk_level": "HIGH", // HIGH ≥70, MEDIUM 40-69, LOW <40
  "confidence": 62,                       // capped ≤70 by prompt rules
  "predicted_failure_modes": [{"mode", "likelihood", "rationale"}],
  "probability_distribution": {"cause": "60%", "other_causes": "15%"},
  "alternative_possibilities": ["..."],
  "caveat": "hypotheses to validate, not a diagnosis",
  "design_recommendations": ["..."],
  "similar_failures": ["wf_seed_004"],
  "memory_match": { "id", "time_ago", "similarity", ... } | null,
  "affected_components": ["..."]
}
```

**Research mode** (`mode="research"`, the "Deep review" toggle) additionally
returns `title`, `executive_summary`, and `validation_roadmap`
(`tests_to_perform` / `simulations_to_rerun` / `components_to_review` /
`experts_to_consult`, each entry with priority + frequency + rationale).

## Prompt design

Two system prompts (`SYSTEM_PROMPT` quick, `DEEP_RESEARCH_PROMPT` research),
both containing:

- **Memory citation rule** — matches ≥ 50% blended similarity *must* be cited as
  `"This matches warranty record {id} from {timeago} — {what matched}"`.
- **`PROBABILISTIC_RULES`** (adopted from the reference production system):
  never assert "the failure will be X"; attach frequency to every prediction;
  fill the probability distribution; always give alternatives + caveat;
  confidence capped at 70; methodology from old records is timeless but
  specific values may be stale.

## Mock mode (no LLM provider configured)

When `llm.available()` is false (neither an Anthropic nor an Azure OpenAI key is
set), `run_graph` / `stream_graph` short-circuit to `_MOCK_RESULT` /
`_MOCK_RESEARCH_RESULT` — fully populated results built around the
coolant-pump cavitation scenario, including the probability distribution,
caveat, and (research) the validation roadmap. The stream variant simulates
token-by-token `text_delta` events so the UI behaves identically.

**Important:** mock mode still calls `store_analysis_to_memory()`, so the
Risk Register and the learning loop work without a key.

## Write-back

`store_analysis_to_memory(result, query, context)` stores the analysis into
both stores with `status=design_analysis`, `detected_stage=design`, plus
`risk_score`/`risk_level`/`confidence` for the Risk Register. It is called by
the `memory_writer` node (real runs) *and* by both mock paths. Returns the new
record id (`aeon_<hex8>`), or `None` when there's nothing to store or the
stores are down.

**Grounding note (self-reference).** Because analyses are written back, running
the same query many times fills memory with `aeon_*` records that are near-
duplicates of the query and can out-rank the original warranty records — the
agent then cites its own past predictions instead of `wf_seed_004`. The repo
ships `reset-demo.ps1` (root) to clear `aeon_*` from both stores and re-verify
the hero match; run it before a demo. (A code-level fix — excluding
`status=design_analysis` from *grounding* retrieval while keeping it in the
Risk Register + Assistant — is the durable alternative.)

## SSE event vocabulary (agent streams)

`/api/design/stream` and `/api/design/research/stream` emit, in order:
`node_start` (per node) → `memory_results` (hits, best_match, used_fallback)
→ `text_delta`* → `claude_response` (tool_calls list) → [`tool_call` /
`tool_result`]* → `result` (the contract above) → `memory_match_found`
(if any) → `memory_written` → `data: [DONE]`.
