"""
Design Change Impact Analyzer (adapted from Aeon's Blast Radius)
================================================================
Given a proposed design change to a component, maps which components,
interfaces, and subsystems are impacted → pulls historical failure modes,
warranty stats, and simulation evidence → AI risk assessment with a
design recommendation.

Graph schema:
  (DesignChange)-[:MODIFIES]->(Component)-[:AFFECTS]->(Component...)
  (Component)-[:HAS_FAILURE_MODE]->(FailureMode)
  (FailureMode)-[:EVIDENCED_BY]->(FailureRecord|Simulation)

SSE contract (same as Aeon): async generator yielding
  {type: "step",   step, message, ...}
  {type: "result", nodes, edges, stats, risk, memory_matches}
  {type: "error",  message}
"""

from __future__ import annotations

import json as _json
import os
from typing import Any, AsyncIterator

import anthropic

from services.rerank import recall
from data.thermal_domain import (
    COMPONENTS, NODE_COLORS, RISK_COLOR,
    get_component, downstream_of, records_for_component, simulations_for_component,
)

MODEL_ID = os.getenv("CLAUDE_MODEL_ID", "claude-opus-4-8")


def _node(node_id: str, label: str, ntype: str, **extra) -> dict:
    return {"id": node_id, "label": label, "type": ntype,
            "color": NODE_COLORS.get(ntype, "#64748b"), **extra}


async def _ai_risk_assessment(change: str, evidence: dict) -> dict[str, Any]:
    """Claude risk verdict; mock fallback without an API key (demo rule)."""
    fallback = {
        "risk_level": "HIGH" if evidence["failure_records"] else "MEDIUM",
        "risk_score": 78 if evidence["failure_records"] else 45,
        "verdict": (
            "Historical warranty evidence shows this component has field failure modes that this "
            "change directly aggravates. Do not release without mitigations from prior RCA."
            if evidence["failure_records"] else
            "No direct historical failures on this component, but downstream impacts warrant "
            "simulation coverage before design freeze."
        ),
        "recommendation": "Review linked failure records and re-run affected simulations before design freeze.",
        "mock": True,
    }
    if not os.getenv("ANTHROPIC_API_KEY", "").strip():
        return fallback
    try:
        client = anthropic.AsyncAnthropic()
        prompt = (
            "You are a design-reliability engineer. Assess the risk of this design change "
            "using the evidence. Respond with ONLY JSON: "
            '{"risk_level": "HIGH|MEDIUM|LOW", "risk_score": 0-100, "verdict": "2-3 sentences", '
            '"recommendation": "one concrete next step"}\n\n'
            f"Design change: {change}\n\nEvidence:\n{_json.dumps(evidence, indent=2)[:6000]}"
        )
        async with client.messages.stream(
            model=MODEL_ID, max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            msg = await stream.get_final_message()
        text = next((b.text for b in msg.content if hasattr(b, "text")), "")
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            parsed = _json.loads(text[start:end + 1])
            parsed["mock"] = False
            return parsed
        return fallback
    except Exception:
        return fallback


async def analyze_design_impact(component_id: str, change: str) -> AsyncIterator[dict[str, Any]]:
    comp = get_component(component_id)
    if not comp:
        known = ", ".join(c["id"] for c in COMPONENTS)
        yield {"type": "error", "message": f"Unknown component '{component_id}'. Known: {known}"}
        return

    yield {"type": "step", "step": "resolve", "message": f"Analyzing change to {comp['name']} ({comp['subsystem']})..."}

    nodes: list[dict] = []
    edges: list[dict] = []

    change_id = "design_change"
    nodes.append(_node(change_id, change[:60] or "Design change", "DesignChange"))
    nodes.append(_node(comp["id"], comp["name"], comp["type"], subsystem=comp["subsystem"]))
    edges.append({"source": change_id, "target": comp["id"], "type": "MODIFIES"})

    # 1. Downstream propagation through the component graph
    hops = downstream_of(component_id, max_hops=2)
    for h in hops:
        target = get_component(h["target"])
        if target and not any(n["id"] == target["id"] for n in nodes):
            nodes.append(_node(target["id"], target["name"], target["type"],
                               subsystem=target["subsystem"], depth=h["depth"]))
        edges.append({"source": h["source"], "target": h["target"], "type": "AFFECTS"})
    yield {"type": "step", "step": "propagate",
           "message": f"Change propagates to {len(hops)} downstream component(s).",
           "impacted": [h["target"] for h in hops]}

    # 2. Historical failure modes on the impacted set
    impacted_ids = [component_id] + [h["target"] for h in hops]
    failure_records: list[dict] = []
    for cid in impacted_ids:
        for r in records_for_component(cid):
            failure_records.append(r)
            mode_id = r["failure_mode"]
            if not any(n["id"] == mode_id for n in nodes):
                nodes.append(_node(mode_id, mode_id.replace("_", " "), "FailureMode"))
            edges.append({"source": cid, "target": mode_id, "type": "HAS_FAILURE_MODE"})
            if not any(n["id"] == r["id"] for n in nodes):
                nodes.append(_node(r["id"], f"{r['id']} ({r['claims']} claims)", "FailureRecord",
                                   platform=r["platform"], cost=r["warranty_cost_usd"]))
            edges.append({"source": mode_id, "target": r["id"], "type": "EVIDENCED_BY"})
    total_cost = sum(r["warranty_cost_usd"] for r in failure_records)
    yield {"type": "step", "step": "history",
           "message": f"Found {len(failure_records)} historical failure record(s), ${total_cost:,} warranty cost.",
           "records": [r["id"] for r in failure_records]}

    # 3. Simulation evidence for the primary component
    sims = simulations_for_component(component_id)
    for s in sims:
        nodes.append(_node(s["sim_id"], f"{s['type']}: {s['status']}", "Simulation", status=s["status"]))
        edges.append({"source": component_id, "target": s["sim_id"], "type": "SIMULATED_BY"})
    yield {"type": "step", "step": "simulations",
           "message": f"{len(sims)} simulation result(s) attached." if sims else "No simulations on file for this component.",
           "failing": [s["sim_id"] for s in sims if s["status"] == "fail"]}

    # 4. Memory recall — the signature moment (two-stage: vector + field re-rank)
    memory_matches, recall_meta = await recall(
        f"{comp['name']}: {change}",
        context={"component": comp["id"], "subsystem": comp["subsystem"]},
        top_k=3,
        require_fix_evidence=True,
        return_meta=True,
    )
    # Threshold on the blended (vector+field) scale — see services/rerank.py
    strong = [m for m in memory_matches if m.get("similarity", 0) >= 0.45]
    if strong:
        best = strong[0]
        msg = f"Failure memory recall: matches {best['id']} at {int(best['similarity']*100)}% similarity."
        if recall_meta["used_fallback"]:
            msg += f" ({recall_meta['filter_message']})"
        yield {"type": "step", "step": "memory_recall",
               "message": msg,
               "matches": strong,
               "used_fallback": recall_meta["used_fallback"]}
        for m in strong:
            if not any(n["id"] == m["id"] for n in nodes):
                nodes.append(_node(m["id"], f"memory: {m['id']}", "FailureRecord", similarity=m["similarity"]))
                edges.append({"source": change_id, "target": m["id"], "type": "RECALLS"})
    else:
        yield {"type": "step", "step": "memory_recall", "message": "No strong memory match.", "matches": []}

    # 5. AI risk assessment
    yield {"type": "step", "step": "risk", "message": "Running AI risk assessment..."}
    evidence = {
        "change": change,
        "component": comp,
        "downstream": [h["target"] for h in hops],
        "failure_records": [
            {k: r[k] for k in ("id", "failure_mode", "root_cause", "corrective_action", "claims", "warranty_cost_usd", "platform")}
            for r in failure_records
        ],
        "simulations": sims,
        "memory_matches": [
            {"id": m["id"], "similarity": m.get("similarity"), "metadata": m.get("metadata", {})}
            for m in strong
        ],
    }
    risk = await _ai_risk_assessment(change, evidence)
    risk["color"] = RISK_COLOR.get(risk.get("risk_level", "UNKNOWN"), RISK_COLOR["UNKNOWN"])

    yield {
        "type": "result",
        "nodes": nodes,
        "edges": edges,
        "stats": {
            "impacted_components": len(hops),
            "failure_records": len(failure_records),
            "warranty_cost_usd": total_cost,
            "simulations": len(sims),
            "failing_simulations": len([s for s in sims if s["status"] == "fail"]),
        },
        "risk": risk,
        "memory_matches": strong,
    }
