"""
Failure record endpoints — browse historical failures / warranty RCA and
the component catalog (used for UI dropdowns).
"""
from fastapi import APIRouter
from typing import Any

from core.instances import chroma
from services.rerank import recall
from data.thermal_domain import FAILURE_RECORDS, COMPONENTS, SIMULATIONS

router = APIRouter(prefix="/failures", tags=["failures"])


@router.get("/")
async def list_failures(subsystem: str = "", limit: int = 50) -> list[dict[str, Any]]:
    """List failure records. Prefers live ChromaDB (includes agent-written
    analyses); falls back to the static seed data when the store is down."""
    stored = await chroma.list_records(limit=limit)
    if stored:
        records = []
        for item in stored:
            meta = item.get("metadata", {})
            records.append({"id": item["id"], **meta, "document": item.get("document", "")})
        if subsystem:
            records = [r for r in records if r.get("subsystem") == subsystem]
        return records

    records = FAILURE_RECORDS
    if subsystem:
        records = [r for r in records if r["subsystem"] == subsystem]
    return records[:limit]


@router.get("/similar")
async def similar_failures(q: str, top_k: int = 5, component: str = "") -> list[dict[str, Any]]:
    """Two-stage search over failure memory (vector recall + field re-rank)."""
    context = {"component": component} if component else None
    return await recall(q, context=context, top_k=top_k)


@router.get("/components")
async def list_components(subsystem: str = "") -> list[dict[str, Any]]:
    comps = COMPONENTS
    if subsystem:
        comps = [c for c in comps if c["subsystem"] == subsystem]
    return comps


@router.get("/simulations")
async def list_simulations(component: str = "") -> list[dict[str, Any]]:
    sims = SIMULATIONS
    if component:
        sims = [s for s in sims if s["component"] == component]
    return sims
