# Project Aeon — Predictive Engineering Intelligence for Automotive Design

> **Catch tomorrow's warranty failure today — at the design stage, before a single part is cut.**

Aeon is an AI design-reliability engineer that reads a proposed design change and tells you
*how it will most likely fail*, *which historical failure it resembles*, and *what to validate
before design freeze* — grounded in your own warranty history, not generic LLM guesswork.

---

## 1. The 30-second pitch

Automotive failures are discovered **too late** — in test, in production, or worst of all in the
field as warranty claims. By then a fix costs 10–100× more and the brand damage is done. The
knowledge to prevent them already exists, but it's trapped in PDFs, warranty databases, RCA
spreadsheets and tribal memory that no engineer can search at 2 a.m. before a design review.

**Aeon turns that scattered failure history into living, queryable memory.** Ask it about a design
change and it doesn't just reason like an LLM — it *remembers*:

> *"This +15% impeller-speed change matches warranty record **wf_seed_004** from 8 months ago —
> the same NPSH-margin loss that caused pump cavitation on the P310 (233 claims, $291k). CFD
> sim_cfd_012 independently predicts cavitation onset above 6200 rpm. **HIGH risk** without mitigation."*

That sentence — **cited, dated, dollar-quantified, cross-referenced against simulation** — is
something a generic ChatGPT wrapper physically cannot produce. **Failure memory is the moat.**

Under the hood it's an **Agentic-RAG** system: **hybrid retrieve-and-rerank** over a vector store fused
with **GraphRAG** multi-hop reasoning over a knowledge graph, a **ReAct** tool-calling loop on Claude,
**grounded / uncertainty-quantified** output, and a **self-improving memory write-back** loop.

---

## 2. The problem

| Stage failure is caught | Relative cost to fix | Who pays |
|---|---|---|
| Design review (Aeon's zone) | **1×** | An engineer's afternoon |
| Physical test / validation | ~10× | Retooling, retest |
| Production | ~100× | Recalls, line stoppage |
| Field / warranty | **~1000× + brand damage** | Customers, then everyone |

The failure that will bite you next year has *almost certainly happened before* — on another
platform, another program, in a warranty campaign someone already root-caused. The problem isn't
lack of data; it's that **the data has no memory and no recall.**

---

## 3. The insight — *failure memory*, not "AI analysis"

Most "AI for engineering" demos are a prompt box in front of an LLM. They sound smart and cite
nothing. Aeon inverts that:

- **Every** analysis first **retrieves** from a corpus of historical failures + warranty RCA
  (vector search) and a **component-failure knowledge graph** (Neo4j).
- The LLM's job is to **reason over cited evidence**, attach probabilities, and stay honest
  ("pattern analysis, not diagnosis").
- **Every** analysis is **written back** to memory — so the system gets smarter with every use.

The differentiator, in one line: **Aeon cites `wf_seed_004`. A chatbot cites nothing.**

---

## 4. What it does — capabilities

| Capability | Route | What the judge sees |
|---|---|---|
| **Change Impact** | `/impact` | Enter a component + change → streamed risk assessment with cited memory matches and downstream component blast-radius |
| **Design Analysis** | `/design` | Quick or **deep-review** mode → risk score, **probability distribution**, honesty caveat, and (deep) a **Validation Roadmap**: exact tests/sims to run before freeze |
| **Risk Register** | `/register` | Every analysis auto-filed as a row — the system's growing institutional memory |
| **Co-Failure Mining** | `/cofailure` | Which components fail *together* — the powertrain cameo proves the schema generalizes beyond thermal |
| **Knowledge Graph** | `/graph` | Live force-directed view of `FailureRecord → Component → Subsystem`, `FailureMode → CorrectiveAction` |
| **Assistant (GraphRAG)** | `/assistant` | Chat that expands the graph per turn (modes / mitigations / siblings / downstream) |
| **Data Sources** | `/sources` | Four live ingestion doors + real-time ingest log |
| **PMS Console** | `:8000/pms` | A *separate-looking* external ticket system that pushes claims into Aeon live |

---

## 5. The live demo script (the money shot)

**Setup (once):** `docker compose up -d` → `POST /api/memory/seed` (16 failure records).

1. **Open `/impact`.** Component `coolant_pump`, change *"Increase impeller speed by 15%"*. Hit go.
2. **Watch the agent think** — SSE events stream: *Searching failure memory… Found strong match:
   wf_seed_004 (8 months ago)… Consulting AI… gathering evidence…*
3. **The result cites memory:** matches `wf_seed_004` (pump cavitation, P310) at **~58% blended
   similarity** and `wf_seed_007` (same mode recurring on P290) at **~47%**, plus failing CFD
   `sim_cfd_012`. Match reasons shown: *"same component, same subsystem."*
4. **Flip to `/design` deep-review** → same query returns a **Validation Roadmap**: NPSH rig test
   (*2/2 similar records*), re-run `sim_cfd_012` at the new operating point, review `hose_lower`
   suction-side pressure. *This is what tells a new engineer where to start.*
5. **Open `/register`** → the analysis you just ran is **already filed as a row.** "It remembered."
6. **The external-system beat:** open `:8000/pms` (looks like a different product) → *"Fill sample
   ticket" → Submit* → within 2s the claim appears in Aeon's ingest log on `/sources`. **Two
   systems, one nervous system.**
7. **The JIRA round-trip:** `POST /api/jira/seed` pushes curated quality issues into a *real* Jira
   Cloud project → click **Import** → they flow back **enriched** (real component, failure mode,
   root cause) and **the knowledge graph visibly grows** (hundreds of nodes across **12 subsystems** live).

> **Guaranteed to work on stage:** the impeller-speed match is deterministic, and **every AI
> surface has a demo-quality mock fallback** — Aeon runs a full, convincing demo *even with no API
> key and no databases up.* Nothing on stage depends on the wifi.

---

## 6. Technical architecture

```
                         ┌───────────────────────────────────────────────────────┐
                         │  React + Vite + Tailwind frontend  (:3000)             │
                         │  Dashboard · DesignAnalysis · Impact · CoFailure ·     │
                         │  RiskRegister · GraphView · Assistant · DataSources    │
                         └───────────────┬───────────────────────────────────────┘
                                         │  REST + Server-Sent Events (streaming)
                         ┌───────────────▼───────────────────────────────────────┐
                         │  FastAPI backend  (:8000, Python 3.11, async)          │
                         │                                                        │
                         │   ┌─────────────────────────────────────────────┐      │
   External systems ────▶│   │  Ingestion  (single write path)             │      │
   • PMS console  (/pms) │   │  store_claim()  → Chroma + Neo4j + log      │      │
   • JIRA (bidirectional)│   └─────────────────────────────────────────────┘      │
   • CSV / webhook / feed│                                                        │
                         │   ┌─────────────────────────────────────────────┐      │
                         │   │  LangGraph agent  (design-risk analysis)    │      │
                         │   │  search_memory → call_claude ⇄ tools →      │──────┼──▶ Claude
                         │   │  synthesize → memory_writer                 │      │   (claude-opus-4-8,
                         │   └─────────────────────────────────────────────┘      │    AsyncAnthropic,
                         │                                                        │    streaming)
                         │   ┌──────────────────┐   ┌───────────────────────┐     │
                         │   │ rerank.py        │   │ graphrag.py           │     │
                         │   │ 2-stage retrieval│   │ per-turn graph expand │     │
                         │   └──────────────────┘   └───────────────────────┘     │
                         └──────────┬─────────────────────────┬───────────────────┘
                                    │                          │
                       ┌────────────▼──────────┐   ┌───────────▼────────────┐
                       │ ChromaDB  (:8001)     │   │ Neo4j  (:7474 / :7687) │
                       │ vector failure memory │   │ component-failure graph│
                       └───────────────────────┘   └────────────────────────┘
```

**Four Docker containers, hot-reloading source.** Backend and frontend mount source (uvicorn
`--reload` / Vite dev) — no rebuild for code edits.

---

## 7. Technical workflow in detail

### 7.1 The agentic reasoning loop (LangGraph)

The core is a `StateGraph` — a deterministic state machine that wraps a non-deterministic LLM.

```
START
  │
  ▼
search_memory ──▶ call_claude ──┬─(stop_reason == tool_use)──▶ execute_tools ──┐
                                │                                              │
                                │◀─────────────────────────────────────────────┘
                                │        (loop, up to 8 quick / 15 research iters)
                                │
                                └─(else)──▶ synthesize ──▶ memory_writer ──▶ END
```

**Node by node:**

1. **`search_memory` (pre-flight retrieval).** Before the LLM says a word, Aeon mines the query for
   known component IDs, runs **two-stage retrieval** (§7.2) against ChromaDB, and pulls failure
   modes from Neo4j for each component. It formats the top hits into a `FAILURE MEMORY` block and
   `GRAPH KNOWLEDGE` block that get **injected into the system prompt**. This is retrieval-augmented
   generation done *first-class*, not bolted on.

2. **`call_claude` (reason + decide).** Claude (`claude-opus-4-8`) streams its response token-by-token
   (surfaced as `text_delta` SSE events). It has **five tools** and decides which to call:

   | Tool | Returns |
   |---|---|
   | `search_failure_memory` | Semantic search over historical failures + warranty RCA (always called first) |
   | `query_failure_graph` | Known failure modes + corrective actions for a component (Neo4j) |
   | `get_component_info` | Component metadata + **downstream impact** (system graph) |
   | `get_simulation_results` | CFD / FEA / thermal-cycle simulation outputs |
   | `get_warranty_stats` | Aggregate claims, cost, avg miles-at-failure, modes |

3. **`execute_tools` (gather evidence).** Runs every requested tool, appends results to the message
   history, loops back to `call_claude`. The conditional edge `_should_continue` keeps looping while
   Claude wants more evidence (bounded: **8 iterations quick, 15 deep-research**).

4. **`synthesize` (structured output).** Parses Claude's final JSON into a strict schema: `risk_score`
   (0–100), `risk_level`, `confidence`, `predicted_failure_modes`, **`probability_distribution`**
   (shares sum to ~100%), `alternative_possibilities`, a **`caveat`**, `design_recommendations`,
   `memory_match`, and (deep mode) a full **`validation_roadmap`**. If parsing fails, it degrades to a
   best-effort result built from the memory match alone — the demo never shows an error.

5. **`memory_writer` (learn).** Writes the analysis back to **both** stores as a new record
   (`status=design_analysis`, `detected_stage=design`). This is the flywheel: **today's prediction is
   tomorrow's retrievable memory,** and it's why the Risk Register fills up on its own.

**Safety by construction — the honesty layer.** The system prompt enforces *probabilistic* language:
never "it will fail as X" but "**most likely** X (seen in N of M records)"; confidence capped at ≤70
because this is pattern analysis, not diagnosis; every claim tied to a record ID; and old corrective
actions flagged as *"methodology timeless, specific values may be stale — re-validate."* Judges love
that the tool knows the limits of its own confidence.

### 7.2 Two-stage retrieval (why the matches are *good*)

Pure vector search finds text that *reads* the same. Field agreement confirms it's the *same kind of
problem*. Aeon blends both — a pattern lifted from a production ticket-RCA system.

```
Query ──▶ Stage 1: ChromaDB vector recall  (wide: top-10 candidates)
                       │
                       ▼
          Stage 2: weighted re-rank (blended score, 0–1)
             0.60 · cosine similarity
           + 0.15 · component agreement      ┐
           + 0.10 · failure-mode agreement   │ soft-equality:
           + 0.05 · subsystem agreement      │ exact = 1.0, else fuzzy token overlap
           + 0.05 · platform agreement       ┘
           + 0.05 · recency  (≤90d = 1.0, ≤1y = 0.5, older = 0.2)
                       │
                       ▼
          + fix-evidence filter  (only records with a real corrective action
                                  feed recommendations — announced, never silent)
                       │
                       ▼
                   top-k, each tagged with human match_reasons
                   ("87% semantic", "same component", "same subsystem")
```

**Key subtlety the judges should hear:** all thresholds are on the **blended** scale, not raw cosine
(impact "strong" ≥ 0.45; agent cites a match ≥ 0.5 / 50%). Absent query fields don't penalize a hit —
their weight is redistributed onto document text overlap, so scores stay comparable. The UI shows the
blended score *and* keeps the raw cosine for transparency.

### 7.3 The knowledge graph (Neo4j)

```
(FailureRecord)-[:OCCURRED_IN]->(Component)-[:PART_OF]->(Subsystem)
(FailureRecord)-[:HAS_MODE]->(FailureMode)-[:MITIGATED_BY]->(CorrectiveAction)
(FailureRecord)-[:RESOLVED_BY]->(CorrectiveAction)
```

Every ingested claim and every analysis `MERGE`s into this graph. It powers co-failure mining (which
components share failure modes), the GraphRAG assistant (per-turn expansion across modes / mitigations
/ siblings / downstream), and the live `/graph` visualization. **As data flows in, the graph literally
grows on screen** — the most visceral "it's learning" moment in the demo.

### 7.4 Ingestion — one write path, four doors

Everything funnels through a single `store_claim()` (normalize → upsert ChromaDB **and** Neo4j →
append to the in-memory ingest log). Four sources share it:

| Door | Trigger | Real-world counterpart |
|---|---|---|
| **Batch seed** | `POST /api/memory/seed` | Initial historical backfill (16 records) |
| **CSV import** | file upload | Periodic warranty-export drop |
| **Live webhook + feed** | `POST /api/ingest/claim` | Problem-management system pushing claims |
| **JIRA (bidirectional)** | seed → import | Quality/warranty issues in the tracker |

**The JIRA round-trip (built for this demo).** Real trackers are full of generic tickets that carry no
engineering fields — a naive import stores them all as `unclassified` and the graph never grows.
Aeon's fix is a genuine round-trip:

- **Seed** (`POST /api/jira/seed`) pushes curated quality issues *into a real Jira Cloud project*,
  encoding machine fields in **labels** (`cmp__coolant_pump`, `mode__pump_cavitation`, …) and free-text
  in the **description**.
- **Import** filters JQL to the `aeon-quality` label, and `_parse_issue` **decodes labels + description
  back** into structured claims — so a live import produces graph-enriching records, not noise.
- Verified end-to-end live: 39 curated issues seeded → imported back with real components → the graph
  grows to **~370 nodes / ~470 edges spanning 12 subsystems** (thermal · powertrain · braking · battery
  · electrical · transmission · suspension · steering · hvac · emissions · adas · infotainment).

Outbound is human-in-the-loop only: **file a design-risk finding as a Jira ticket** straight from the
Design Analysis / Risk Register buttons.

### 7.5 AI / ML techniques engineered in

Aeon isn't one trick — it's a composition of recognized AI patterns, each mapped to a concrete place in
the code (so every term below is defensible, not buzzword decoration):

| Technique | Where it lives in Aeon |
|---|---|
| **Agentic RAG** | The LLM autonomously *plans* which tools to call to gather evidence before answering — retrieval is agent-driven, not a fixed pre-fetch |
| **GraphRAG** (graph retrieval-augmented generation) | The Assistant does **multi-hop graph traversal** over Neo4j per turn — failure modes → mitigations → sibling components → downstream impacts — injected as context (`services/graphrag.py`) |
| **ReAct loop** (Reason + Act) | `call_claude ⇄ execute_tools` alternates reasoning and tool execution until evidence is sufficient (bounded: 8 quick / 15 deep) |
| **Hybrid Retrieve-and-Rerank** | Dense **vector (semantic) recall** fused with **structured field agreement** via weighted late fusion (§7.2) — semantic finds "reads the same", fields confirm "is the same problem" |
| **LLM tool / function calling** | Five typed tools with JSON input schemas the model invokes structurally (`TOOL_SCHEMAS`) |
| **Dense vector embeddings + ANN search** | ChromaDB approximate-nearest-neighbour recall over failure/RCA text |
| **Property-graph knowledge base** | Neo4j entities + typed relationships, idempotent Cypher `MERGE` upserts |
| **Grounding & provenance / citation** | Every claim is tied to a record ID (`wf_seed_004`) — no unsourced output; system prompt forbids inventing failures |
| **Recency-weighted (temporal-decay) scoring** | Recent failures rank higher (≤90d = 1.0, ≤1y = 0.5, older = 0.2) |
| **Uncertainty quantification / calibration** | Probability distribution summing to ~100%, confidence ceiling ≤70, explicit honesty caveat, listed alternatives |
| **Memory write-back (self-improving loop)** | Every analysis is re-ingested to both stores — the retrieval corpus compounds with use (`memory_writer`) |
| **Dependency-graph blast-radius analysis** | Downstream-impact traversal of the component dependency graph (`downstream_of`) |
| **Co-occurrence mining** (association analysis) | Which components share failure modes / fail together (`/cofailure`) |
| **Structured round-trip enrichment** | Jira issues encode engineering fields in labels + description and are decoded back on import — turns free-form tickets into graph-enriching records |
| **Human-in-the-loop (HITL)** | Design-risk findings are filed to Jira only on explicit human approval |
| **Streaming inference (SSE)** | Token-by-token agent transparency, fully async end-to-end |
| **Graceful degradation & self-healing** | Mock fallback on every AI surface; auto-reconnecting (throttled) Neo4j store; announced retrieval fallback |
| **Provider-agnostic LLM layer** | `core/llm.py` normalizes messages + tools so Aeon runs on Claude *or* Azure OpenAI (`gpt-5-mini`) via one env var — no vendor lock-in |

**One-line framing for the pitch:** *Aeon is an **Agentic-RAG** system that combines **hybrid
retrieve-and-rerank** over a vector store with **GraphRAG** multi-hop reasoning over a knowledge graph,
runs a **ReAct** tool-calling loop on Claude, produces **grounded, uncertainty-quantified** output, and
closes a **self-improving memory write-back** loop — with **HITL** Jira integration on top.*

---

## 8. Engineering quality (why this is production-minded, not a hack)

- **Mock-fallback everywhere.** Every AI surface returns demo-quality output with no LLM provider
  configured (Anthropic *or* Azure OpenAI); memory stores no-op gracefully when ChromaDB/Neo4j are
  down. **The demo is wifi-proof.**
- **Self-healing infrastructure.** The Neo4j store was a startup singleton that would silently die on a
  cold-start race (bolt port lags the backend) and no-op for the whole session. Now `_ensure_driver()`
  **lazily reconnects (throttled every 5s)** on the next call — the graph recovers with no restart.
- **Write-back learning loop.** The agent improves over time by design; nothing is a dead end.
- **Everything streams.** New features follow one SSE pattern — async generator yielding
  `{type: step|result|error}`, wrapped in a `StreamingResponse` — so the UI always shows the agent
  *thinking*, never a spinner.
- **Honest by policy.** Probabilistic language, confidence ceilings, staleness warnings, and an
  announced (never silent) retrieval fallback.

---

## 9. Tech stack

| Layer | Tech | Techniques |
|---|---|---|
| LLM | **Provider-agnostic** (`core/llm.py`) — Claude `claude-opus-4-8` **or** Azure OpenAI `gpt-5-mini`, one env var | ReAct tool-calling, function calling, no vendor lock-in |
| Agent | LangGraph `StateGraph` (5 tools, bounded tool loop) | Agentic RAG, state-machine orchestration |
| Retrieval | ChromaDB vectors + custom two-stage weighted re-rank | Hybrid retrieve-and-rerank, ANN, temporal decay |
| Graph | Neo4j 5 (`MERGE`-based upserts, Cypher) | GraphRAG, property-graph, multi-hop traversal |
| Backend | FastAPI, Python 3.11, fully async, SSE streaming | Streaming inference, graceful degradation |
| Frontend | React + Vite + Tailwind, `react-force-graph-2d` | Live agent-transparency UI |
| Infra | Docker Compose — 4 containers, hot-reload | Self-healing stores, mock fallback |
| Integrations | Jira Cloud REST v3 (bidirectional), webhook, CSV | HITL, structured round-trip enrichment |

**The domain (demo dataset):** 19 seed components, a component dependency graph, 8 simulations
(CFD/FEA/thermal-cycle), 16 seed failure/warranty records. Every record carries a `subsystem` tag —
**thermal management** is the demo star, and the graph enriches to **12 subsystems** (powertrain,
braking, battery, electrical, transmission, suspension, steering, hvac, emissions, adas, infotainment)
purely by importing JIRA quality issues and PMS claims — proving the schema generalizes with **data,
not code**.

---

## 10. Why Aeon wins

1. **A real differentiator, not a feature.** *Failure memory* — cited, dated, dollar-quantified recall —
   is something a prompt-in-a-box demo cannot fake. When a judge asks *"how is this different from
   ChatGPT?"*, the answer is one word: **it remembers.**
2. **The demo lands every time.** Deterministic hero match + mock fallback = no stage failure.
3. **It closes the loop.** Design → predict → validate → file ticket → new field data → back into
   memory. It's a *system*, not a screen.
4. **It's honest.** Probabilistic, self-aware of confidence, flags stale fixes. Engineers trust it
   *because* it hedges correctly.
5. **It generalizes.** Thermal today, powertrain in the same schema, any subsystem tomorrow. The moat
   deepens with every record ingested.
6. **The engineering is sound under the hood.** Self-healing stores, single write path, streaming
   everywhere, graceful degradation. This looks like something you could actually ship.

---

## 11. Roadmap

- **Ingest real warranty feeds** at scale (the memory gets stronger the more it sees).
- **Multi-subsystem depth** — brakes, battery, ADAS — same graph, same agent.
- **PLM/CAD hooks** — trigger an Aeon review automatically on an ECN (engineering change notice).
- **Confidence calibration** against realized outcomes — close the prediction→reality loop with metrics.
- **Team memory** — every engineer's analyses compound into shared institutional knowledge.

---

## 12. Anticipated judge Q&A

**"Isn't this just RAG over a chatbot?"** No — retrieval is first-class and *ranked by engineering field
agreement*, the LLM is constrained to cite record IDs with probabilities, and every output is written
back so the corpus grows. RAG is a component; the failure-memory flywheel is the product.

**"What if the LLM hallucinates a failure?"** The system prompt forbids inventing failures/fixes,
requires a record ID behind every claim, caps confidence at 70, and degrades to a memory-only result if
the model returns unparseable output. The retrieved evidence is real data, not generated.

**"Does it work without your API key / internet?"** Yes — full mock fallback on every surface, and the
memory stores no-op gracefully. We can run the entire demo offline.

**"How does it scale beyond thermal?"** Every record carries a `subsystem` tag and the graph schema is
subsystem-agnostic. The powertrain cameo runs the *same code path* — adding a subsystem is adding data,
not rewriting logic.

**"Where's the ROI?"** A failure caught at design review costs ~1×; the same failure caught as a
warranty campaign costs ~1000× plus brand damage. Aeon moves discovery left. One prevented campaign
pays for the platform many times over.

---

*Built on the Project Aeon architecture, adapted for automotive product engineering.
Thermal management demo · powertrain generality cameo · failure memory as the moat.*
