"""
LangGraph agent for design-stage failure risk analysis.

Graph shape (reused from Project Aeon):
  START → search_memory → call_claude → [execute_tools → call_claude (loop)]
        → synthesize → memory_writer → END

The differentiator is failure memory: every analysis searches historical
failures / warranty RCA in ChromaDB + the component-failure graph in Neo4j,
cites matches ("matches warranty record wf_seed_004 from 8 months ago"),
and writes its own result back so the system improves over time.
"""
import json
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncIterator, TypedDict, Annotated
import operator

import anthropic
from langgraph.graph import StateGraph, END, START

from core.instances import chroma as chroma_store, neo4j as neo4j_store
from data import thermal_domain
from services.rerank import recall

MODEL_ID = os.getenv("CLAUDE_MODEL_ID", "claude-opus-4-8")

# ---------------------------------------------------------------------------
# State definition
# ---------------------------------------------------------------------------

class AgentState(TypedDict):
    query: str
    context: dict                                      # {component, subsystem, ...}
    mode: str                                          # "quick" | "research"
    messages: list                                     # Claude message history
    memory_context: str                                # pre-fetched, injected into system prompt
    memory_hits: list                                  # raw ChromaDB results
    memory_matches: list                               # rich match objects for the response
    actions_taken: Annotated[list[str], operator.add]
    events: Annotated[list[dict], operator.add]
    result: dict                                       # final structured output
    iteration: int
    _claude_response: Any                              # passed between call_claude and routing

# ---------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------

def _time_ago(iso_str: str) -> str:
    """Convert an ISO timestamp to a human-readable relative string."""
    if not iso_str:
        return "some time ago"
    try:
        ts = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        delta = now - ts
        days = delta.days
        if days == 0:
            hours = delta.seconds // 3600
            return f"{hours} hour{'s' if hours != 1 else ''} ago" if hours else "just now"
        if days == 1:
            return "yesterday"
        if days < 7:
            return f"{days} days ago"
        weeks = days // 7
        if weeks < 5:
            return f"{weeks} week{'s' if weeks != 1 else ''} ago"
        months = days // 30
        if months < 12:
            return f"{months} month{'s' if months != 1 else ''} ago"
        return f"{days // 365} year{'s' if days // 365 != 1 else ''} ago"
    except Exception:
        return "some time ago"

def _extract_component_ids(query: str) -> list[str]:
    """Find component ids mentioned (by id or name) in a query string."""
    q = query.lower()
    hits = []
    for c in thermal_domain.COMPONENTS:
        if c["id"] in q or c["name"].lower() in q:
            hits.append(c["id"])
    return hits

# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

async def _search_failure_memory(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    return await recall(query, top_k=top_k)

async def _query_failure_graph(component_id: str) -> dict[str, Any]:
    result = await neo4j_store.find_failure_modes(component_id)
    if not result.get("records"):
        # Graceful fallback to static domain data when Neo4j is empty/down
        records = [
            {"failure_mode": r["failure_mode"], "occurrence_count": 1,
             "corrective_actions": [r["corrective_action"]]}
            for r in thermal_domain.records_for_component(component_id)
        ]
        result = {"component_id": component_id, "records": records}
    return result

async def _get_component_info(component_id: str) -> dict[str, Any]:
    comp = thermal_domain.get_component(component_id)
    if not comp:
        return {"error": f"Unknown component: {component_id}"}
    return {
        "component": comp,
        "downstream_impacts": thermal_domain.downstream_of(component_id),
    }

async def _get_simulation_results(component_id: str) -> list[dict[str, Any]]:
    return thermal_domain.simulations_for_component(component_id)

async def _get_warranty_stats(component_id: str) -> dict[str, Any]:
    records = thermal_domain.records_for_component(component_id)
    return {
        "component_id": component_id,
        "total_claims": sum(r["claims"] for r in records),
        "total_warranty_cost_usd": sum(r["warranty_cost_usd"] for r in records),
        "failure_modes": [r["failure_mode"] for r in records],
        "avg_miles_at_failure": (
            sum(r["miles_at_failure"] for r in records) // len(records) if records else None
        ),
    }

TOOL_MAP = {
    "search_failure_memory": _search_failure_memory,
    "query_failure_graph": _query_failure_graph,
    "get_component_info": _get_component_info,
    "get_simulation_results": _get_simulation_results,
    "get_warranty_stats": _get_warranty_stats,
}

TOOL_SCHEMAS = [
    {
        "name": "search_failure_memory",
        "description": "Semantic search over historical failures and warranty RCA records in ChromaDB. Call this first — always.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "top_k": {"type": "integer", "default": 3},
            },
            "required": ["query"],
        },
    },
    {
        "name": "query_failure_graph",
        "description": "Query the component-failure graph for known failure modes and corrective actions of a component.",
        "input_schema": {
            "type": "object",
            "properties": {
                "component_id": {"type": "string", "description": "e.g. coolant_pump, radiator, egr_cooler"},
            },
            "required": ["component_id"],
        },
    },
    {
        "name": "get_component_info",
        "description": "Get a component's metadata and what it impacts downstream in the system graph.",
        "input_schema": {
            "type": "object",
            "properties": {
                "component_id": {"type": "string"},
            },
            "required": ["component_id"],
        },
    },
    {
        "name": "get_simulation_results",
        "description": "Fetch CFD / FEA / thermal-cycle simulation outputs for a component.",
        "input_schema": {
            "type": "object",
            "properties": {
                "component_id": {"type": "string"},
            },
            "required": ["component_id"],
        },
    },
    {
        "name": "get_warranty_stats",
        "description": "Aggregate warranty statistics (claims, cost, failure modes) for a component.",
        "input_schema": {
            "type": "object",
            "properties": {
                "component_id": {"type": "string"},
            },
            "required": ["component_id"],
        },
    },
]

# ---------------------------------------------------------------------------
# System prompts
# ---------------------------------------------------------------------------

RESULT_SCHEMA_SNIPPET = """\
{
  "summary": "2-3 sentence engineering assessment of the proposed design/change",
  "risk_score": 78,
  "risk_level": "HIGH",
  "confidence": 60,
  "predicted_failure_modes": [
    {"mode": "pump_cavitation_erosion", "likelihood": "high", "rationale": "..."}
  ],
  "probability_distribution": {"pump_cavitation_erosion": "60%", "control_oscillation": "25%", "other_causes": "15%"},
  "alternative_possibilities": ["other possible failure path 1", "other possible failure path 2"],
  "caveat": "Pattern analysis from N similar historical records — hypotheses to validate, not a diagnosis.",
  "design_recommendations": ["recommendation 1", "recommendation 2"],
  "similar_failures": ["wf_seed_004"],
  "memory_match": {"id": "wf_seed_004", "time_ago": "8 months ago", "corrective_action": "..."},
  "affected_components": ["coolant_pump", "water_jacket"],
  "actions_taken": []
}"""

PROBABILISTIC_RULES = """\
CRITICAL SAFETY RULES — USE PROBABILISTIC LANGUAGE:
- NEVER state "the failure will be X" — say "MOST LIKELY failure mode is X (seen in N of M similar records)"
- Attach a frequency or probability to every predicted failure mode
- Fill probability_distribution so the shares sum to ~100% (include "other_causes")
- Always list alternative_possibilities and include the caveat field
- confidence must be MODERATE at best (<=70) — this is pattern analysis over historical records, not a diagnosis
- Base every claim on the provided evidence with record ids; do NOT invent failures or fixes
- Historical corrective actions: the METHODOLOGY is timeless, but specific values (pressures, speeds, part revisions) may be stale — recommend re-validating them, citing whether the source record is recent or old
"""

SYSTEM_PROMPT = f"""\
You are Aeon, an AI design-reliability engineer for automotive thermal-management
and powertrain subsystems. You analyze proposed designs and design changes at the
DESIGN STAGE, before testing or production, using three evidence sources:
historical failure records, warranty RCA patterns, and simulation outputs.

Your job:
1. Use available tools to gather evidence (failure memory, component graph, simulations, warranty stats).
2. Predict likely failure modes for the proposed design/change with a risk score (0-100).
3. Recommend concrete design improvements to prevent the predicted failures.

IMPORTANT — Memory matching:
If the pre-loaded failure memory below contains a match with similarity >= 50%,
you MUST reference it explicitly in the summary using this exact format:
  "This matches warranty record {{id}} from {{timeago}} — {{brief description of what matched}}"
Example: "This matches warranty record wf_seed_004 from 8 months ago — same pump
speed increase that erased NPSH margin and caused cavitation erosion on P310."

{PROBABILISTIC_RULES}

When you have sufficient evidence, respond with ONLY a JSON object (no markdown
fences, no prose) with these exact keys:
{RESULT_SCHEMA_SNIPPET}
risk_level is HIGH (>=70), MEDIUM (40-69) or LOW (<40).
Set memory_match to null if no strong match was found.
"""

VALIDATION_ROADMAP_SNIPPET = """\
  "validation_roadmap": {
    "tests_to_perform": [
      {"name": "NPSH margin rig test at 105C coolant", "frequency": "2/3 similar records", "priority": "HIGH", "rationale": "..."}
    ],
    "simulations_to_rerun": [
      {"name": "sim_cfd_012 at new operating point", "priority": "HIGH", "rationale": "..."}
    ],
    "components_to_review": [
      {"component": "hose_lower", "priority": "MEDIUM", "reason": "suction-side pressure sensitivity"}
    ],
    "experts_to_consult": ["role or team implied by past records, e.g. pump supplier quality team"]
  },"""

DEEP_RESEARCH_PROMPT = f"""\
You are Aeon, an AI design-reliability research agent conducting a DEEP DESIGN REVIEW.

Your mission is exhaustive — do NOT stop at the first answer. You must:
1. Search failure memory with at least 3 different query angles (failure mode, component, symptom)
2. Query the failure graph and warranty stats for every affected component
3. Pull simulation results for the primary component
4. Cross-reference ALL findings before concluding

{PROBABILISTIC_RULES}

Your report must tell an engineer NEW to this design WHERE TO START and HOW TO
VALIDATE — that is the validation_roadmap: concrete tests, simulations to re-run,
and components to review before design freeze, each with priority and a rationale
grounded in how often that check mattered in the similar records (frequency).

When fully investigated, respond with ONLY a JSON object with the keys below, plus
"title", "executive_summary", and "validation_roadmap" fields:
{VALIDATION_ROADMAP_SNIPPET}
{RESULT_SCHEMA_SNIPPET}

IMPORTANT — Memory matching:
If failure memory contains a match with similarity >= 50%, you MUST cite it:
  "This matches warranty record {{id}} from {{timeago}} — {{what matched}}"
Set memory_match to null if no strong match was found.
"""

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _extract_json(text: str) -> dict | None:
    """Extract JSON from Claude's response, handling markdown code fences."""
    text = text.strip()
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if match:
        text = match.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
    return None

def _summarize_tool_result(name: str, result: Any) -> str:
    if isinstance(result, list):
        return f"{len(result)} result(s)"
    if isinstance(result, dict):
        if "error" in result:
            return f"error: {str(result['error'])[:80]}"
        if "records" in result:
            return f"{len(result['records'])} failure mode(s)"
        if "total_claims" in result:
            return f"{result['total_claims']} claims, ${result['total_warranty_cost_usd']:,}"
        keys = list(result.keys())[:3]
        return f"{{{', '.join(keys)}, ...}}"
    return str(result)[:80]

def _build_memory_match(hit: dict) -> dict:
    """Convert a raw ChromaDB hit into a rich memory match object."""
    meta = hit.get("metadata", {})
    created_at = meta.get("created_at", "")
    return {
        "id": hit.get("id", ""),
        "time_ago": _time_ago(created_at),
        "created_at": created_at,
        "root_cause": meta.get("root_cause", ""),
        "corrective_action": meta.get("corrective_action", ""),
        "failure_mode": meta.get("failure_mode", ""),
        "component": meta.get("component", ""),
        "platform": meta.get("platform", ""),
        "similarity": hit.get("similarity", 0.0),
    }

# ---------------------------------------------------------------------------
# Graph nodes
# ---------------------------------------------------------------------------

async def search_memory_node(state: AgentState) -> dict:
    """Pre-flight: search ChromaDB + Neo4j and inject context into system prompt."""
    query = state["query"]
    events: list[dict] = [{"type": "node_start", "node": "search_memory", "message": "Searching failure memory..."}]

    # Two-stage retrieval: use explicit context when given, else mine the
    # component from the query text so field re-ranking still applies.
    component_ids = _extract_component_ids(query)
    ctx = dict(state.get("context") or {})
    if "component" not in ctx and component_ids:
        ctx["component"] = component_ids[0]
        comp = thermal_domain.get_component(component_ids[0])
        if comp:
            ctx.setdefault("subsystem", comp["subsystem"])
    chroma_hits, recall_meta = await recall(
        query, context=ctx, top_k=3, require_fix_evidence=True, return_meta=True
    )
    graph_results: list[dict] = []
    for cid in component_ids[:3]:
        r = await neo4j_store.find_failure_modes(cid)
        if r.get("records"):
            graph_results.extend(r["records"])

    memory_matches = [_build_memory_match(h) for h in chroma_hits]

    memory_parts: list[str] = []
    if memory_matches:
        memory_parts.append("=== FAILURE MEMORY (pre-loaded, cite these if relevant) ===")
        for m in memory_matches:
            sim_pct = int(m["similarity"] * 100)
            memory_parts.append(
                f"• [{m['id']}] {m['time_ago']} | similarity={sim_pct}% | component={m['component']} | platform={m['platform']}\n"
                f"  root_cause: {m['root_cause'][:150]}\n"
                f"  corrective_action: {m['corrective_action'][:150]}"
            )

    if graph_results:
        memory_parts.append("\n=== GRAPH KNOWLEDGE (component failure modes) ===")
        seen: set[str] = set()
        for r in graph_results[:5]:
            fm = r.get("failure_mode", "")
            if fm in seen:
                continue
            seen.add(fm)
            actions = r.get("corrective_actions", [])
            count = r.get("occurrence_count", 0)
            memory_parts.append(
                f"• failure_mode={fm} | {count} record(s) | actions: {'; '.join(a for a in actions[:2] if a)}"
            )

    memory_context = "\n".join(memory_parts)

    # Threshold on the blended (vector+field) rerank scale, not raw cosine
    best_match = memory_matches[0] if memory_matches and memory_matches[0]["similarity"] >= 0.5 else None
    events.append({
        "type": "memory_results",
        "chroma_hits": len(chroma_hits),
        "graph_patterns": len(graph_results),
        "best_match": best_match,
        "similar_failure_ids": [m["id"] for m in memory_matches],
        "used_fallback": recall_meta["used_fallback"],
        "message": (
            f"Found strong match: {best_match['id']} ({best_match['time_ago']})"
            if best_match else
            f"Found {len(chroma_hits)} related failure record(s) in memory."
        ) + (f" — {recall_meta['filter_message']}" if recall_meta["used_fallback"] else ""),
    })

    return {
        "memory_hits": chroma_hits,
        "memory_matches": memory_matches,
        "memory_context": memory_context,
        "events": events,
    }


async def call_claude_node(state: AgentState) -> dict:
    """Call Claude API with streaming — yields text_delta events per token."""
    client = anthropic.AsyncAnthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    system = DEEP_RESEARCH_PROMPT if state.get("mode") == "research" else SYSTEM_PROMPT
    if state.get("memory_context"):
        system += f"\n\n{state['memory_context']}"

    messages = list(state.get("messages", []))
    if not messages:
        context_str = json.dumps(state.get("context", {}))
        messages = [{"role": "user", "content": f"Design query: {state['query']}\nContext: {context_str}"}]

    events: list[dict] = [{"type": "node_start", "node": "call_claude", "message": "Consulting AI..."}]

    async with client.messages.stream(
        model=MODEL_ID,
        max_tokens=4096,
        system=system,
        tools=TOOL_SCHEMAS,
        messages=messages,
    ) as stream:
        async for text in stream.text_stream:
            if text:
                events.append({"type": "text_delta", "text": text, "message": text})
        response = await stream.get_final_message()

    messages.append({"role": "assistant", "content": response.content})

    tool_names = [b.name for b in response.content if hasattr(b, "name") and b.type == "tool_use"]
    events.append({
        "type": "claude_response",
        "stop_reason": response.stop_reason,
        "tool_calls": tool_names,
        "message": f"AI wants to call: {', '.join(tool_names)}" if tool_names else "AI is synthesizing...",
    })

    return {
        "messages": messages,
        "events": events,
        "_claude_response": response,
        "iteration": state.get("iteration", 0) + 1,
    }


async def execute_tools_node(state: AgentState) -> dict:
    """Execute all tool calls from the last Claude response."""
    response = state["_claude_response"]
    messages = list(state["messages"])
    actions_taken: list[str] = []
    events: list[dict] = [{"type": "node_start", "node": "execute_tools", "message": "Gathering evidence..."}]
    tool_results = []

    for block in response.content:
        if block.type != "tool_use":
            continue

        tool_fn = TOOL_MAP.get(block.name)
        events.append({
            "type": "tool_call",
            "tool": block.name,
            "args": block.input,
            "message": f"Calling {block.name}...",
        })

        if tool_fn:
            result = await tool_fn(**block.input)
            actions_taken.append(f"{block.name}({json.dumps(block.input)[:60]})")
        else:
            result = {"error": f"Unknown tool: {block.name}"}

        summary = _summarize_tool_result(block.name, result)
        events.append({
            "type": "tool_result",
            "tool": block.name,
            "summary": summary,
            "message": f"{block.name} → {summary}",
        })
        tool_results.append({
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": json.dumps(result)[:8000],
        })

    messages.append({"role": "user", "content": tool_results})

    return {"messages": messages, "actions_taken": actions_taken, "events": events}


def _risk_level(score: int) -> str:
    return "HIGH" if score >= 70 else "MEDIUM" if score >= 40 else "LOW"


async def synthesize_node(state: AgentState) -> dict:
    """Parse Claude's final response into the structured result."""
    response = state["_claude_response"]
    actions_taken = state.get("actions_taken", [])
    memory_matches = state.get("memory_matches", [])
    events: list[dict] = [{"type": "node_start", "node": "synthesize", "message": "Synthesizing risk assessment..."}]

    result: dict | None = None
    for block in response.content:
        if hasattr(block, "text"):
            result = _extract_json(block.text)
            if result:
                break

    if not result:
        # Best-effort result from memory alone
        best = memory_matches[0] if memory_matches else None
        score = int(best["similarity"] * 100) if best else 40
        result = {
            "summary": (
                f"This matches warranty record {best['id']} from {best['time_ago']} — {best['root_cause']}"
                if best else "Unable to determine risk — insufficient evidence."
            ),
            "risk_score": score,
            "risk_level": _risk_level(score),
            "confidence": score,
            "predicted_failure_modes": (
                [{"mode": best["failure_mode"], "likelihood": "high", "rationale": best["root_cause"]}]
                if best else []
            ),
            "design_recommendations": [best["corrective_action"]] if best else [],
            "similar_failures": [m["id"] for m in memory_matches],
            "memory_match": best,
            "affected_components": [],
            "actions_taken": actions_taken,
        }

    result.setdefault("actions_taken", [])
    result["actions_taken"] = list(dict.fromkeys(result["actions_taken"] + actions_taken))
    result.setdefault("similar_failures", [m["id"] for m in memory_matches])
    result.setdefault("risk_level", _risk_level(int(result.get("risk_score", 40))))

    if "memory_match" not in result and memory_matches:
        best = memory_matches[0]
        if best["similarity"] >= 0.5:
            result["memory_match"] = best

    result["memory_matches"] = memory_matches

    events.append({"type": "result", "content": result, "message": "Risk assessment complete."})
    if result.get("memory_match"):
        m = result["memory_match"]
        events.append({
            "type": "memory_match_found",
            "record_id": m.get("id"),
            "time_ago": m.get("time_ago"),
            "message": f"Matched warranty record {m.get('id')} from {m.get('time_ago')}",
        })

    return {"result": result, "events": events}


async def store_analysis_to_memory(result: dict, query: str, context: dict) -> str | None:
    """Write an analysis result back to ChromaDB + Neo4j. Returns the record id,
    or None when there was nothing to store / stores are down.

    Shared by the graph's memory_writer node AND the mock path, so the Risk
    Register fills up even without an API key."""
    summary = result.get("summary", "")
    recommendations = result.get("design_recommendations", [])
    if not summary or not recommendations:
        return None

    record_id = f"aeon_{uuid.uuid4().hex[:8]}"
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    modes = result.get("predicted_failure_modes", [])
    failure_mode = modes[0]["mode"] if modes else "design_risk_analysis"
    component = context.get("component", (result.get("affected_components") or ["unknown"])[0])
    subsystem = context.get("subsystem", "thermal")
    corrective = "; ".join(recommendations[:3])

    chroma_ok = await chroma_store.store_failure(
        record_id=record_id,
        description=query,
        symptoms=f"Predicted at design stage. Risk score {result.get('risk_score', 0)}.",
        root_cause=summary,
        corrective_action=corrective,
        extra_metadata={
            "title": query[:80],
            "severity": result.get("risk_level", "MEDIUM").lower(),
            "status": "design_analysis",
            "component": component,
            "subsystem": subsystem,
            "failure_mode": failure_mode,
            "platform": context.get("platform", "unreleased"),
            "confidence": result.get("confidence", 0),
            "risk_score": result.get("risk_score", 0),
            "risk_level": result.get("risk_level", "MEDIUM"),
            "created_at": now,
            "detected_stage": "design",
        },
    )
    neo4j_ok = await neo4j_store.store_failure(
        record_id=record_id,
        component_id=component,
        subsystem=subsystem,
        failure_mode=failure_mode,
        corrective_action=corrective,
        severity=result.get("risk_level", "MEDIUM").lower(),
    )
    return record_id if (chroma_ok or neo4j_ok) else None


async def memory_writer_node(state: AgentState) -> dict:
    """Store every analysis back to ChromaDB + Neo4j so the agent learns."""
    result = state.get("result", {})
    events: list[dict] = [{"type": "node_start", "node": "memory_writer", "message": "Storing analysis to memory..."}]

    record_id = await store_analysis_to_memory(result, state.get("query", ""), state.get("context", {}))
    if record_id:
        events.append({"type": "memory_written", "record_id": record_id, "stored": True,
                       "message": f"Stored as {record_id}"})
    else:
        events.append({"type": "memory_written", "stored": False, "message": "Nothing to store."})
    return {"events": events}

# ---------------------------------------------------------------------------
# Routing / compilation
# ---------------------------------------------------------------------------

MAX_ITERATIONS = 8
MAX_RESEARCH_ITERATIONS = 15

def _should_continue(state: AgentState) -> str:
    response = state.get("_claude_response")
    limit = MAX_RESEARCH_ITERATIONS if state.get("mode") == "research" else MAX_ITERATIONS
    if response and response.stop_reason == "tool_use" and state.get("iteration", 0) < limit:
        return "execute_tools"
    return "synthesize"


def _build_graph() -> Any:
    g = StateGraph(AgentState)
    g.add_node("search_memory", search_memory_node)
    g.add_node("call_claude", call_claude_node)
    g.add_node("execute_tools", execute_tools_node)
    g.add_node("synthesize", synthesize_node)
    g.add_node("memory_writer", memory_writer_node)

    g.add_edge(START, "search_memory")
    g.add_edge("search_memory", "call_claude")
    g.add_conditional_edges("call_claude", _should_continue, {
        "execute_tools": "execute_tools",
        "synthesize": "synthesize",
    })
    g.add_edge("execute_tools", "call_claude")
    g.add_edge("synthesize", "memory_writer")  # always write back to memory
    g.add_edge("memory_writer", END)

    return g.compile()


_graph = None

def get_graph():
    global _graph
    if _graph is None:
        _graph = _build_graph()
    return _graph

# ---------------------------------------------------------------------------
# Public API + mock fallbacks (demo-quality without an API key)
# ---------------------------------------------------------------------------

_MOCK_RESULT = {
    "summary": (
        "This matches warranty record wf_seed_004 from 8 months ago — the same coolant "
        "pump speed increase erased the NPSH margin at high coolant temperature and caused "
        "cavitation erosion on the P310 platform (233 claims, $291k). The proposed +15% "
        "impeller speed reproduces those conditions."
    ),
    "risk_score": 78,
    "risk_level": "HIGH",
    "confidence": 62,
    "probability_distribution": {
        "pump_cavitation_erosion": "60%",
        "control_oscillation_from_flow_instability": "25%",
        "other_causes": "15%",
    },
    "alternative_possibilities": [
        "Impeller supplier tolerance drift could produce similar flow loss without cavitation",
        "Air ingestion from a degraded expansion-tank cap can mimic cavitation symptoms (see wf_seed_012)",
    ],
    "caveat": (
        "Pattern analysis from 2 similar historical records — treat these as hypotheses "
        "to validate, not a diagnosis. This design may fail differently."
    ),
    "predicted_failure_modes": [
        {"mode": "pump_cavitation_erosion", "likelihood": "high",
         "rationale": "CFD sim_cfd_012 predicts inlet pressure below vapor pressure above 6200 rpm; identical field failure on P310 and P290."},
        {"mode": "ect_oscillation_control_hunting", "likelihood": "medium",
         "rationale": "Degraded flow produces ECT oscillation, driving thermostat/pump control hunting as seen in wf_seed_013."},
    ],
    "design_recommendations": [
        "Cap pump speed at 5800 rpm when coolant temperature exceeds 100C",
        "Raise system precharge pressure to 1.6 bar to restore NPSH margin",
        "Gate any pump speed map change on a suction-side pressure model check (per wf_seed_007 DFMEA update)",
    ],
    "similar_failures": ["wf_seed_004", "wf_seed_007"],
    "memory_match": {
        "id": "wf_seed_004",
        "time_ago": "8 months ago",
        "root_cause": "Impeller inlet pressure below vapor pressure at high speed commands with hot coolant; NPSH margin erased by increased speed map",
        "corrective_action": "Cap pump speed at 5800 rpm above 100C; raise precharge to 1.6 bar; revised impeller geometry",
        "failure_mode": "pump_cavitation_erosion",
        "component": "coolant_pump",
        "platform": "P310 sedan",
        "similarity": 0.87,
    },
    "memory_matches": [
        {
            "id": "wf_seed_004", "time_ago": "8 months ago",
            "root_cause": "NPSH margin erased by increased pump speed map — cavitation erosion",
            "corrective_action": "Cap pump speed at 5800 rpm above 100C; raise precharge to 1.6 bar",
            "failure_mode": "pump_cavitation_erosion", "component": "coolant_pump",
            "platform": "P310 sedan", "similarity": 0.87,
        },
        {
            "id": "wf_seed_007", "time_ago": "5 months ago",
            "root_cause": "Same cavitation mode recurred on P290 after the calibration was ported without NPSH re-check",
            "corrective_action": "Platform-specific pump speed maps gated by suction-side pressure model",
            "failure_mode": "pump_cavitation_erosion", "component": "coolant_pump",
            "platform": "P290 SUV", "similarity": 0.81,
        },
    ],
    "affected_components": ["coolant_pump", "water_jacket", "radiator", "battery_plate"],
    "actions_taken": [],
}

_MOCK_RESEARCH_RESULT = {
    **_MOCK_RESULT,
    "validation_roadmap": {
        "tests_to_perform": [
            {"name": "NPSH margin rig test at 105C coolant, full speed map", "frequency": "2/2 similar records",
             "priority": "HIGH", "rationale": "Both prior cavitation campaigns lacked a hot-coolant NPSH check before release"},
            {"name": "Suction-side pressure sweep across P290/P310 hose routings", "frequency": "1/2 similar records",
             "priority": "HIGH", "rationale": "wf_seed_007 recurred because the longer P290 suction run was never re-checked"},
            {"name": "200h erosion endurance at worst-case operating point", "frequency": "1/2 similar records",
             "priority": "MEDIUM", "rationale": "Confirms impeller material margin if cavitation onset is marginal"},
        ],
        "simulations_to_rerun": [
            {"name": "sim_cfd_012 at the proposed +15% speed and 1.6 bar precharge", "priority": "HIGH",
             "rationale": "Existing run already predicts cavitation onset at 6200 rpm — must be re-run with mitigations"},
        ],
        "components_to_review": [
            {"component": "hose_lower", "priority": "HIGH", "reason": "Suction-side pressure drop directly sets NPSH margin (see wc_2026_0116 liner collapse)"},
            {"component": "expansion_tank", "priority": "MEDIUM", "reason": "Precharge increase to 1.6 bar depends on cap holding spec (wf_seed_012)"},
            {"component": "thermal_ecu", "priority": "MEDIUM", "reason": "Speed-map gating logic is the software mitigation path"},
        ],
        "experts_to_consult": ["Pump supplier quality team (per wf_seed_004 RCA)", "P290 platform thermal calibration owner"],
    },
    "title": "Coolant Pump Impeller Speed Increase — Cavitation Risk Assessment",
    "executive_summary": (
        "The proposed 15% impeller speed increase for improved coolant flow reproduces the exact "
        "conditions behind two prior warranty campaigns (wf_seed_004 on P310, wf_seed_007 on P290): "
        "at high coolant temperature the inlet pressure falls below vapor pressure and the impeller "
        "erodes. CFD simulation sim_cfd_012 independently predicts cavitation onset above 6200 rpm. "
        "Combined field + simulation evidence puts this change at HIGH risk without NPSH mitigation."
    ),
}


async def run_graph(query: str, context: dict = {}, mode: str = "quick") -> dict[str, Any]:
    """Run the full LangGraph agent and return the structured result."""
    if not os.getenv("ANTHROPIC_API_KEY", "").strip():
        mock = _MOCK_RESEARCH_RESULT if mode == "research" else _MOCK_RESULT
        try:
            await store_analysis_to_memory(mock, query, context)  # register still fills in mock mode
        except Exception:
            pass
        return mock

    try:
        initial: AgentState = {
            "query": query,
            "context": context,
            "mode": mode,
            "messages": [],
            "memory_context": "",
            "memory_hits": [],
            "memory_matches": [],
            "actions_taken": [],
            "events": [],
            "result": {},
            "iteration": 0,
            "_claude_response": None,
        }
        final = await get_graph().ainvoke(initial)
        return final.get("result") or (_MOCK_RESEARCH_RESULT if mode == "research" else _MOCK_RESULT)
    except Exception as exc:
        return {**(_MOCK_RESEARCH_RESULT if mode == "research" else _MOCK_RESULT), "error": str(exc)}


async def stream_graph(query: str, context: dict = {}, mode: str = "quick") -> AsyncIterator[dict[str, Any]]:
    """Stream LangGraph node events as they happen. Yields dicts for SSE."""
    mock_result = _MOCK_RESEARCH_RESULT if mode == "research" else _MOCK_RESULT
    if not os.getenv("ANTHROPIC_API_KEY", "").strip():
        yield {"type": "node_start", "node": "search_memory", "message": "Searching failure memory..."}
        yield {
            "type": "memory_results",
            "chroma_hits": 2,
            "graph_patterns": 1,
            "best_match": mock_result["memory_match"],
            "message": "Found strong match: wf_seed_004 (8 months ago)",
        }
        yield {"type": "node_start", "node": "call_claude", "message": "Consulting AI..."}
        mock_text = mock_result.get("executive_summary") or mock_result["summary"]
        for word in mock_text.split():
            yield {"type": "text_delta", "text": word + " ", "message": word + " "}
        yield {"type": "claude_response", "stop_reason": "end_turn", "tool_calls": [], "message": "AI is synthesizing..."}
        yield {"type": "node_start", "node": "synthesize", "message": "Synthesizing risk assessment..."}
        yield {"type": "result", "content": mock_result, "message": "Risk assessment complete (mock)."}
        try:
            record_id = await store_analysis_to_memory(mock_result, query, context)
        except Exception:
            record_id = None
        yield {"type": "memory_written", "stored": bool(record_id),
               "message": f"Stored as {record_id}" if record_id else "Memory store unavailable."}
        return

    try:
        initial: AgentState = {
            "query": query,
            "context": context,
            "mode": mode,
            "messages": [],
            "memory_context": "",
            "memory_hits": [],
            "memory_matches": [],
            "actions_taken": [],
            "events": [],
            "result": {},
            "iteration": 0,
            "_claude_response": None,
        }
        async for chunk in get_graph().astream(initial, stream_mode="updates"):
            for _node_name, node_output in chunk.items():
                for event in node_output.get("events", []):
                    yield event
    except Exception as exc:
        yield {"type": "error", "message": str(exc)}
