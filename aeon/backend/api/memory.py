"""
Memory management endpoints — status, seed, search, and graph views.
Seeds ChromaDB + Neo4j with the historical failure / warranty RCA records.
"""
import csv
import io
import uuid
from fastapi import APIRouter, UploadFile, File, HTTPException
from typing import Any

from core.instances import chroma, neo4j
from data.thermal_domain import FAILURE_RECORDS, COMPONENTS, COMPONENT_EDGES

router = APIRouter(prefix="/memory", tags=["memory"])


@router.get("/status")
async def memory_status() -> dict[str, Any]:
    """Check connectivity and document counts for both memory stores."""
    chroma_count = await chroma.count()
    top_modes = await neo4j.get_top_failure_modes(limit=5)

    return {
        "chromadb": {
            "connected": chroma.collection is not None,
            "record_count": chroma_count,
        },
        "neo4j": {
            "connected": neo4j.driver is not None,
            "top_failure_modes": top_modes,
        },
    }


@router.post("/seed")
async def seed_memory() -> dict[str, Any]:
    """
    Seed both memory stores with historical failure records.
    Safe to call multiple times (upserts, not inserts).
    """
    chroma_ok = 0
    neo4j_ok = 0

    for rec in FAILURE_RECORDS:
        c_result = await chroma.store_failure(
            record_id=rec["id"],
            description=rec["description"],
            symptoms=rec["symptoms"],
            root_cause=rec["root_cause"],
            corrective_action=rec["corrective_action"],
            extra_metadata={
                "title": rec["description"][:80],
                "severity": rec["severity"],
                "status": "resolved",
                "component": rec["component"],
                "subsystem": rec["subsystem"],
                "failure_mode": rec["failure_mode"],
                "platform": rec["platform"],
                "claims": rec["claims"],
                "warranty_cost_usd": rec["warranty_cost_usd"],
                "miles_at_failure": rec["miles_at_failure"],
                "detected_stage": rec["detected_stage"],
                "created_at": "2025-11-01T00:00:00Z",
            },
        )
        if c_result:
            chroma_ok += 1

        n_result = await neo4j.store_failure(
            record_id=rec["id"],
            component_id=rec["component"],
            subsystem=rec["subsystem"],
            failure_mode=rec["failure_mode"],
            corrective_action=rec["corrective_action"],
            severity=rec["severity"],
        )
        if n_result:
            neo4j_ok += 1

    return {
        "seeded": len(FAILURE_RECORDS),
        "chromadb_stored": chroma_ok,
        "neo4j_stored": neo4j_ok,
        "records": [r["id"] for r in FAILURE_RECORDS],
    }


# Columns a warranty-claims export must carry. Extra columns are ignored;
# optional ones get sensible defaults so real-world messy exports still load.
REQUIRED_COLUMNS = {"component", "description", "root_cause"}
OPTIONAL_DEFAULTS = {
    "id": "",                      # auto-generated when blank
    "subsystem": "thermal",
    "failure_mode": "unclassified",
    "symptoms": "",
    "corrective_action": "",
    "severity": "medium",
    "platform": "unknown",
    "claims": "0",
    "warranty_cost_usd": "0",
    "miles_at_failure": "0",
    "detected_stage": "field",
}


@router.post("/import")
async def import_failures_csv(file: UploadFile = File(...)) -> dict[str, Any]:
    """
    Ingest a warranty-claims CSV into failure memory (ChromaDB + Neo4j).

    This is the production ingestion path in miniature — in a real deployment
    the same pipeline is fed by the warranty system extract (e.g. SAP) instead
    of an uploaded file. Upserts by id, so re-importing is safe.
    """
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")  # tolerate Excel's BOM
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File must be UTF-8 encoded CSV.")

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="Empty CSV.")
    headers = {h.strip().lower() for h in reader.fieldnames}
    missing = REQUIRED_COLUMNS - headers
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Missing required column(s): {', '.join(sorted(missing))}. "
                   f"Required: {', '.join(sorted(REQUIRED_COLUMNS))}",
        )

    imported: list[str] = []
    errors: list[str] = []
    chroma_ok = 0
    neo4j_ok = 0

    for line_no, row in enumerate(reader, start=2):
        rec = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        if not rec.get("component") or not rec.get("description"):
            errors.append(f"line {line_no}: missing component or description — skipped")
            continue
        for key, default in OPTIONAL_DEFAULTS.items():
            rec.setdefault(key, default)
            if not rec[key]:
                rec[key] = default

        record_id = rec["id"] or f"wc_{uuid.uuid4().hex[:8]}"

        def _int(field: str) -> int:
            try:
                return int(float(rec[field]))
            except ValueError:
                return 0

        c_ok = await chroma.store_failure(
            record_id=record_id,
            description=rec["description"],
            symptoms=rec["symptoms"],
            root_cause=rec["root_cause"],
            corrective_action=rec["corrective_action"],
            extra_metadata={
                "title": rec["description"][:80],
                "severity": rec["severity"],
                "status": "imported",
                "component": rec["component"],
                "subsystem": rec["subsystem"],
                "failure_mode": rec["failure_mode"],
                "platform": rec["platform"],
                "claims": _int("claims"),
                "warranty_cost_usd": _int("warranty_cost_usd"),
                "miles_at_failure": _int("miles_at_failure"),
                "detected_stage": rec["detected_stage"],
                "created_at": "2026-01-01T00:00:00Z",
            },
        )
        n_ok = await neo4j.store_failure(
            record_id=record_id,
            component_id=rec["component"],
            subsystem=rec["subsystem"],
            failure_mode=rec["failure_mode"],
            corrective_action=rec["corrective_action"] or "none recorded",
            severity=rec["severity"],
        )
        chroma_ok += bool(c_ok)
        neo4j_ok += bool(n_ok)
        imported.append(record_id)

    return {
        "imported": len(imported),
        "chromadb_stored": chroma_ok,
        "neo4j_stored": neo4j_ok,
        "records": imported,
        "errors": errors,
    }


@router.get("/top-modes")
async def top_failure_modes(limit: int = 10) -> list[dict[str, Any]]:
    """Return most frequent failure modes from Neo4j."""
    return await neo4j.get_top_failure_modes(limit)


@router.get("/search")
async def search_memory(q: str, top_k: int = 3) -> list[dict[str, Any]]:
    """Direct ChromaDB semantic search over failure memory."""
    return await chroma.search_similar(q, top_k)


def _mock_graph() -> dict[str, Any]:
    """Knowledge graph built from static domain data (Neo4j-down fallback)."""
    nodes = [{"id": c["id"], "label": c["type"]} for c in COMPONENTS]
    edges = [{"source": e["source"], "target": e["target"], "type": e["type"]} for e in COMPONENT_EDGES]
    for r in FAILURE_RECORDS:
        nodes.append({"id": r["id"], "label": "FailureRecord"})
        if not any(n["id"] == r["failure_mode"] for n in nodes):
            nodes.append({"id": r["failure_mode"], "label": "FailureMode"})
        edges.append({"source": r["id"], "target": r["component"], "type": "OCCURRED_IN"})
        edges.append({"source": r["id"], "target": r["failure_mode"], "type": "HAS_MODE"})
    return {"nodes": nodes, "edges": edges}


@router.get("/graph")
async def get_full_graph() -> dict[str, Any]:
    """Return the full failure knowledge graph (nodes + edges) for visualization."""
    data = await neo4j.get_full_graph()
    if not data["nodes"]:
        return _mock_graph()
    return data
