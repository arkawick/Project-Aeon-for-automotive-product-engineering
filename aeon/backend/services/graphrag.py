"""
GraphRAG expansion for the chat assistant.

Plain RAG stops at the vector matches. This module takes those matches as
ANCHORS and expands through the failure graph (Neo4j, static fallback):

  anchor record → component → all known failure modes on it (+ counts)
                → proven corrective actions (+ reuse counts)
                → sibling records (same component, other platforms)
                → downstream components the change/failure propagates to

The result is a compact text block for the prompt plus structured entities
for the UI ("graph context" chips).
"""

from __future__ import annotations

from typing import Any

from core.instances import neo4j
from data import thermal_domain

MAX_COMPONENTS = 3
MAX_MODES_PER_COMPONENT = 3


def _anchor_components(anchor_records: list[dict], query: str) -> list[str]:
    """Components to expand from: anchor metadata first, then query mentions."""
    comp_ids: list[str] = []
    for m in anchor_records:
        c = (m.get("metadata") or {}).get("component", "")
        if c and c not in comp_ids and thermal_domain.get_component(c):
            comp_ids.append(c)
    q = query.lower()
    for c in thermal_domain.COMPONENTS:
        if (c["id"] in q or c["name"].lower() in q) and c["id"] not in comp_ids:
            comp_ids.append(c["id"])
    return comp_ids[:MAX_COMPONENTS]


def _static_modes(component_id: str) -> list[dict]:
    """Neo4j-down fallback built from the seed records."""
    by_mode: dict[str, dict] = {}
    for r in thermal_domain.records_for_component(component_id):
        m = by_mode.setdefault(r["failure_mode"], {"failure_mode": r["failure_mode"],
                                                   "occurrence_count": 0, "corrective_actions": []})
        m["occurrence_count"] += 1
        if r["corrective_action"]:
            m["corrective_actions"].append(r["corrective_action"])
    return list(by_mode.values())


async def build_graph_context(anchor_records: list[dict], query: str) -> dict[str, Any]:
    comp_ids = _anchor_components(anchor_records, query)
    if not comp_ids:
        return {"text": "", "entities": None}

    anchor_ids = {m.get("id") for m in anchor_records}
    lines: list[str] = ["=== GRAPH KNOWLEDGE (multi-hop expansion from the matches above) ==="]
    entities: dict[str, Any] = {"components": [], "failure_modes": [], "related_records": [], "downstream": []}

    for cid in comp_ids:
        comp = thermal_domain.get_component(cid) or {"id": cid, "name": cid, "type": "?", "subsystem": "?"}
        entities["components"].append(cid)

        result = await neo4j.find_failure_modes(cid)
        modes = result.get("records") or _static_modes(cid)
        modes = sorted(modes, key=lambda m: -(m.get("occurrence_count") or 0))[:MAX_MODES_PER_COMPONENT]

        downstream = sorted({h["target"] for h in thermal_domain.downstream_of(cid, max_hops=1)})
        entities["downstream"].extend(d for d in downstream if d not in entities["downstream"])

        lines.append(f"• {comp['name']} ({comp['type']}, {comp['subsystem']})")
        for m in modes:
            mode = m.get("failure_mode", "")
            count = m.get("occurrence_count") or 0
            entities["failure_modes"].append({"mode": mode, "count": count})

            # Sibling records for this mode (cross-platform recurrence signal)
            history = await neo4j.get_mode_history(mode)
            if not history:
                history = [{"record_id": r["id"], "corrective_action": r["corrective_action"]}
                           for r in thermal_domain.records_for_component(cid)
                           if r["failure_mode"] == mode]
            sibling_ids = [h["record_id"] for h in history
                           if h.get("record_id") and h["record_id"] not in anchor_ids][:4]
            for s in sibling_ids:
                if s not in entities["related_records"]:
                    entities["related_records"].append(s)

            actions = [a for a in (m.get("corrective_actions") or []) if a][:2]
            line = f"  - failure mode: {mode} ({count} record(s)"
            if len(sibling_ids) > 0:
                line += f"; also in {', '.join(sibling_ids)}"
            line += ")"
            lines.append(line)
            for a in actions:
                lines.append(f"    proven mitigation: {a[:160]}")
        if downstream:
            lines.append(f"  - a change/failure here propagates to: {', '.join(downstream)}")

    return {"text": "\n".join(lines), "entities": entities}
