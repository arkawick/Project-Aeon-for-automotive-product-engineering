<!-- A3 POSTER — single page. Print landscape or portrait A3. -->

# ⚙️ PROJECT AEON

## **A**nticipatory · **E**ngineering · **O**racle · **N**etwork

### Predictive Engineering Intelligence for Automotive Design

> **Catch tomorrow's warranty failure today — at the design stage, before a single part is cut.**

---

### 🎯 THE PROBLEM
Automotive failures are found **too late** — in test, production, or the field as warranty claims,
where a fix costs **10–1000× more**. The knowledge to prevent them already exists, but it's trapped in
PDFs, warranty databases and tribal memory that **no engineer can search** before a design review.

### 💡 THE SOLUTION — *Failure Memory, not "AI analysis"*
Aeon turns scattered failure history into **living, queryable memory.** Ask about a design change and it
doesn't just reason like an LLM — it **remembers, cites, and quantifies:**

> *"This +15% impeller-speed change matches warranty record **wf_seed_004** from 8 months ago — the same
> NPSH-margin loss that caused pump cavitation on the P310 (**233 claims, $291k**). CFD sim_cfd_012
> predicts cavitation above 6200 rpm. **HIGH risk** without mitigation."*

**The moat, in one line: Aeon cites `wf_seed_004`. A chatbot cites nothing.**

---

### 🔑 WHAT IT DOES
| | |
|---|---|
| **Change Impact** | Risk + cited memory match + downstream blast-radius |
| **Design Analysis** | Risk score · probability distribution · **Validation Roadmap** |
| **Risk Register** | Every analysis auto-filed — institutional memory grows |
| **Co-Failure Mining** | Which components fail *together* |
| **Knowledge Graph** | Live view of failures → components → fixes |
| **GraphRAG Assistant** | Chat that expands the graph per turn |
| **4-Door Ingestion** | Webhook · CSV · **JIRA (bidirectional)** · PMS console |

---

### 🧠 TECHNICAL WORKFLOW IN DETAIL
A LangGraph **state machine** wraps a probabilistic LLM in a deterministic, evidence-cited pipeline —
five stages, every claim traceable to a record ID.

```
 DESIGN QUERY  ("increase impeller speed 15%",  component=coolant_pump)
      │
      ▼
┌─ [1] SEARCH MEMORY ── pre-flight RAG ─────────────────────────────────────────┐
│  • mine component IDs from query text  → build retrieval context               │
│  • STAGE 1  ChromaDB dense-vector recall → top-10 candidates (ANN)             │
│  • STAGE 2  weighted re-rank (blended 0–1 score):                              │
│       0.60·cosine + 0.15·component + 0.10·failure_mode + 0.05·subsystem        │
│       + 0.05·platform + 0.05·recency   (temporal decay: ≤90d=1 · ≤1y=.5)       │
│  • fix-evidence filter (only records with a real corrective action)           │
│  • Neo4j lookup: known failure modes + fixes per component                    │
│  ⇒ inject FAILURE-MEMORY + GRAPH-KNOWLEDGE blocks into the system prompt       │
└───────────────────────────────────────────────────────────────────────────────┘
      │  (evidence pre-loaded, each hit tagged: "58% semantic · same component")
      ▼
┌─ [2] CLAUDE AGENT — ReAct loop ⇄ 5 TOOLS ─────────────────────────────────────┐
│      call_claude  ──(stop_reason=tool_use)──▶  execute_tools ──┐               │
│           ▲                                                     │               │
│           └─────────────────  loop  ◀────────────────────────────┘             │
│      bounded: 8 iterations (quick) / 15 (deep-research)                        │
│      TOOLS: search_failure_memory · query_failure_graph · get_component_info   │
│            · get_simulation_results · get_warranty_stats                       │
│      streamed token-by-token over SSE  (live "thinking" in the UI)            │
└───────────────────────────────────────────────────────────────────────────────┘
      │  (Claude decides "enough evidence")
      ▼
┌─ [3] SYNTHESIZE — structured, honest output ──────────────────────────────────┐
│  strict JSON: risk_score 0–100 · risk_level · confidence (≤70 cap)            │
│  · probability_distribution (Σ≈100%) · alternative_possibilities · caveat     │
│  · predicted_failure_modes · design_recommendations · memory_match            │
│  · (deep mode) VALIDATION ROADMAP: tests · sims to re-run · components         │
│  guardrails: probabilistic language · cite record IDs · flag stale fixes      │
└───────────────────────────────────────────────────────────────────────────────┘
      │
      ▼
┌─ [4] WRITE BACK — self-improving loop ────────────────────────────────────────┐
│  analysis re-ingested as a NEW record → ChromaDB + Neo4j (status=design)       │
│  ⇒ today's prediction becomes tomorrow's retrievable memory (Risk Register)    │
└───────────────────────────────────────────────────────────────────────────────┘

 INGESTION (feeds the memory)   4 doors → ONE write path  store_claim()
   PMS webhook · CSV · live feed · JIRA  →  normalize → upsert Chroma + Neo4j → log
   JIRA is bidirectional: seed (encode fields in labels+desc) ⇄ import (decode → graph)
```
**Neo4j knowledge graph:** `(FailureRecord)-[:OCCURRED_IN]->(Component)-[:PART_OF]->(Subsystem)` ·
`(FailureRecord)-[:HAS_MODE]->(FailureMode)-[:MITIGATED_BY]->(CorrectiveAction)`
**Resilience:** every stage has a demo-quality mock fallback · self-healing auto-reconnect on the graph
store · fully async + streamed end-to-end.

---

### 🧬 AI / ML TECHNIQUES ENGINEERED IN
| Technique | Where it lives in Aeon |
|---|---|
| **Agentic RAG** | LLM autonomously plans tool calls to gather evidence before answering |
| **GraphRAG** (graph retrieval-augmented generation) | Assistant does **multi-hop graph traversal** — modes · mitigations · siblings · downstream — per turn |
| **Hybrid Retrieve-and-Rerank** | Dense **vector (semantic) search** fused with **structured field agreement** — late-fusion, weighted |
| **ReAct loop** (Reason + Act) | Agent alternates reasoning ⇄ tool execution until evidence is sufficient |
| **LLM tool / function calling** | 5 typed tools with JSON schemas |
| **Vector embeddings + ANN search** | ChromaDB approximate-nearest-neighbour recall |
| **Property-graph knowledge base** | Neo4j entities + relationships, Cypher `MERGE` upserts |
| **Grounding & provenance** | Every claim cites a record ID — no unsourced output |
| **Recency-weighted (temporal-decay) scoring** | Recent failures rank higher |
| **Uncertainty quantification** | Probability distribution + confidence ceiling ≤70 + honesty caveat |
| **Memory write-back (self-improving loop)** | Each analysis re-ingested → corpus compounds |
| **Dependency-graph blast-radius analysis** | Downstream-impact traversal of the component graph |
| **Co-occurrence mining** | Components that fail together (association analysis) |
| **Human-in-the-loop (HITL)** | Design-risk findings filed to Jira only on explicit approval |
| **Streaming inference (SSE)** | Token-by-token agent transparency, async end-to-end |
| **Graceful degradation & self-healing** | Mock fallback everywhere · auto-reconnecting graph store |
| **Provider-agnostic LLM layer** | Swap Claude ↔ Azure OpenAI (gpt-5-mini) via one env var — no vendor lock-in |

---

### 🛠️ TECH STACK STATEMENT
> **Project Aeon is a fully-async FastAPI (Python 3.11) platform orchestrating an Agentic-RAG
> LangGraph agent that reasons with Anthropic's Claude (`claude-opus-4-8`) via a ReAct tool-calling
> loop over a hybrid two-store memory layer — ChromaDB for dense-vector failure recall (retrieve-and-
> rerank) and a Neo4j property graph for GraphRAG multi-hop reasoning — with grounded, uncertainty-
> quantified outputs streamed to a React + Vite + Tailwind UI over Server-Sent Events, a self-improving
> memory-write-back loop, human-in-the-loop bidirectional Jira Cloud integration, and four
> hot-reloading Docker containers.**

| Layer | Technology |
|---|---|
| **LLM** | **Provider-agnostic** — Claude `claude-opus-4-8` *or* Azure OpenAI `gpt-5-mini` (one env var) |
| **Agent** | LangGraph `StateGraph` — 5 tools, bounded reasoning loop |
| **Retrieval** | ChromaDB vectors + custom 2-stage weighted re-rank |
| **Knowledge Graph** | Neo4j 5 · Cypher `MERGE` upserts |
| **Backend** | FastAPI · Python 3.11 · async · SSE streaming |
| **Frontend** | React · Vite · Tailwind · react-force-graph-2d |
| **Integrations** | Jira Cloud REST v3 (in + out) · webhook · CSV |
| **Infra** | Docker Compose — 4 containers, source hot-reload |

**Domain:** 19 components · 8 CFD/FEA/thermal simulations · 16 warranty records · thermal-management
demo with a **powertrain generality cameo** (same schema, zero code change).

---

### 🏆 WHY AEON WINS
✅ **A real differentiator** — cited, dated, dollar-quantified failure memory a chatbot can't fake
✅ **Demo-proof** — deterministic hero match + full mock fallback → runs offline, no wifi risk
✅ **Closes the loop** — design → predict → validate → file ticket → new data → back into memory
✅ **Honest AI** — probabilistic language, confidence capped ≤70, flags stale fixes
✅ **Generalizes** — any subsystem is more *data*, not more *code*
✅ **Production-minded** — self-healing stores, single write path, graceful degradation

### 📈 IMPACT
**Design review 1× → Test 10× → Production 100× → Warranty ~1000× + brand damage.**
Aeon moves failure discovery **left**. One prevented campaign pays for the platform many times over.

---

*Project Aeon — Anticipatory Engineering Oracle Network · Failure memory as the moat.*
