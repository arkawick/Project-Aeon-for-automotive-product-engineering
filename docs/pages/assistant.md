# Assistant (`/assistant`)

**File:** `aeon/frontend/src/pages/Assistant.jsx`
**Backend:** `GET /api/chat/stream`, `POST /api/chat/reset` (in `api/chat.py`)

A conversational chatbot over failure memory — the free-form counterpart to
the structured Design Analysis page. Ask anything ("what do we know about
coolant pump failures?", "which components cost us the most warranty money?"),
get streamed answers that cite record ids, and follow up multi-turn.

## How a turn works — GraphRAG

This is a **GraphRAG** pipeline: vector retrieval finds anchors, graph
traversal expands them.

1. **Retrieve (vector):** the question triggers two-stage retrieval
   ([../retrieval.md](../retrieval.md)) — top-3 matches become the anchors,
   sent to the UI as cyan source chips (id + blended similarity %).
2. **Expand (graph):** `services/graphrag.py` walks outward from the anchors:
   anchor → component → all known failure modes on it (with occurrence
   counts, via Neo4j `find_failure_modes`, static fallback) → sibling records
   on other platforms (`get_mode_history` — the cross-platform recurrence
   signal) → proven mitigations → downstream components (1 hop over the
   component graph). Shown as purple graph chips in the UI.
3. **Generate:** both layers are injected under the question — the system
   prompt tells the model to use the memory layer for "what happened" and the
   graph layer for structural questions (recurrence, propagation, what else
   fails on this part) — and the answer streams token by token.
4. The turn is appended to the server-side session history (`session_id` →
   messages, in-memory, capped at 20 turns). Only the bare question is stored —
   context blocks are not, so they never compound across turns.

**Why it matters (observed):** for "what do we know about coolant pump
failures?", the vector anchors were a hose claim and two past analyses — but
the graph expansion surfaced `wf_seed_004`/`wf_seed_007` (the cavitation
campaigns) as graph-linked records plus 7 downstream components. The graph
finds what similarity misses.

**Mock mode** (no API key): the answer is composed deterministically from the
*actual* recall results — ChromaDB needs no API key, so even mock answers cite
real records with real similarity scores and past fixes, clearly tagged
"(mock mode)".

## UI behavior

- Chat bubbles (user right, assistant left) with a typing indicator during
  streaming; **source chips** under each assistant reply showing which records
  informed it.
- Four example questions on the empty state — click to send.
- **New chat** resets the server session and mints a fresh `session_id`
  (one per page load, `crypto.randomUUID()`).
- Enter sends, Shift+Enter newlines.

## Relationship to Design Analysis

Design Analysis = one structured deliverable (risk score, failure modes,
roadmap) that gets filed to the Risk Register. Assistant = exploratory Q&A
*around* that memory — triage before a formal analysis, or follow-up questions
after one ("why did wf_seed_007 recur on the P290?"). Answers are not written
back to memory (questions aren't analyses).

## Demo script

After the Design Analysis beat: "and engineers don't need the form — they can
just ask." Type *"has anything like this happened on the P290 before?"* — the
answer cites wf_seed_007 with its similarity chip. One question, one cited
answer, move on.
