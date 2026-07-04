"""
Co-Failure Coupling (adapted from Aeon's Co-Change)
===================================================
Mines warranty/failure history for components that fail together — same
platform, overlapping mileage band — surfacing hidden coupling the BOM
doesn't show ("water pump failures co-occur with thermostat failures").

SSE contract: async generator yielding {type: step|result|error} events.
"""

from __future__ import annotations

import json as _json
import os
from itertools import combinations
from typing import Any, AsyncIterator

import anthropic

from data.thermal_domain import FAILURE_RECORDS, get_component

MODEL_ID = os.getenv("CLAUDE_MODEL_ID", "claude-opus-4-8")

MILEAGE_BAND = 25_000  # records within this band on the same platform count as co-occurring


def _pairs(records: list[dict]) -> list[dict]:
    """Compute co-failure pairs with a simple support/confidence measure."""
    pair_hits: dict[tuple[str, str], int] = {}
    comp_hits: dict[str, int] = {}

    by_platform: dict[str, list[dict]] = {}
    for r in records:
        by_platform.setdefault(r["platform"], []).append(r)
        comp_hits[r["component"]] = comp_hits.get(r["component"], 0) + 1

    for platform_records in by_platform.values():
        for a, b in combinations(platform_records, 2):
            if a["component"] == b["component"]:
                continue
            if abs(a["miles_at_failure"] - b["miles_at_failure"]) <= MILEAGE_BAND:
                key = tuple(sorted((a["component"], b["component"])))
                pair_hits[key] = pair_hits.get(key, 0) + 1

    pairs = []
    for (c1, c2), count in pair_hits.items():
        denom = min(comp_hits[c1], comp_hits[c2])
        pairs.append({
            "component_a": c1,
            "component_b": c2,
            "name_a": (get_component(c1) or {}).get("name", c1),
            "name_b": (get_component(c2) or {}).get("name", c2),
            "co_occurrences": count,
            "coupling": round(count / denom, 2) if denom else 0.0,
        })
    pairs.sort(key=lambda p: (-p["coupling"], -p["co_occurrences"]))
    return pairs


async def _ai_coupling_insight(pairs: list[dict]) -> str:
    fallback = (
        "The strongest coupling is thermal-circuit-driven: components sharing the same coolant "
        "loop and platform fail in the same mileage band, suggesting shared root causes "
        "(coolant chemistry, pressure cycling, control calibration) rather than independent wear. "
        "Treat the top pairs as a single review unit in DFMEA."
    )
    if not os.getenv("ANTHROPIC_API_KEY", "").strip() or not pairs:
        return fallback
    try:
        client = anthropic.AsyncAnthropic()
        msg = await client.messages.create(
            model=MODEL_ID, max_tokens=512,
            messages=[{
                "role": "user",
                "content": (
                    "You are a reliability engineer. In 3-4 sentences, explain the engineering "
                    "significance of these co-failure couplings from warranty data and what a "
                    "design team should do about them:\n" + _json.dumps(pairs[:6], indent=2)
                ),
            }],
        )
        return next((b.text for b in msg.content if hasattr(b, "text")), fallback)
    except Exception:
        return fallback


async def analyze_cofailure(subsystem: str = "", min_coupling: float = 0.0) -> AsyncIterator[dict[str, Any]]:
    records = FAILURE_RECORDS
    if subsystem:
        records = [r for r in records if r["subsystem"] == subsystem]

    yield {"type": "step", "step": "load",
           "message": f"Loaded {len(records)} failure record(s)" + (f" for subsystem '{subsystem}'" if subsystem else ".")}

    if not records:
        yield {"type": "error", "message": f"No failure records for subsystem '{subsystem}'."}
        return

    yield {"type": "step", "step": "mine",
           "message": f"Mining co-occurrences (same platform, within {MILEAGE_BAND:,} miles)..."}
    pairs = [p for p in _pairs(records) if p["coupling"] >= min_coupling]

    yield {"type": "step", "step": "pairs",
           "message": f"Found {len(pairs)} coupled pair(s).",
           "top": pairs[:3]}

    yield {"type": "step", "step": "insight", "message": "Generating AI coupling insight..."}
    insight = await _ai_coupling_insight(pairs)

    # Graph view: components as nodes, coupling strength as edges
    nodes: dict[str, dict] = {}
    edges: list[dict] = []
    for p in pairs:
        for cid, name in ((p["component_a"], p["name_a"]), (p["component_b"], p["name_b"])):
            if cid not in nodes:
                comp = get_component(cid) or {}
                nodes[cid] = {"id": cid, "label": name, "type": comp.get("type", "Component"),
                              "subsystem": comp.get("subsystem", "")}
        edges.append({"source": p["component_a"], "target": p["component_b"],
                      "coupling": p["coupling"], "co_occurrences": p["co_occurrences"]})

    yield {
        "type": "result",
        "pairs": pairs,
        "nodes": list(nodes.values()),
        "edges": edges,
        "insight": insight,
        "stats": {"records_analyzed": len(records), "coupled_pairs": len(pairs)},
    }
