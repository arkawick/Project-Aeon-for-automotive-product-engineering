"""
Design analysis endpoints — the LangGraph agent surface.
POST /design/analyze          → full structured risk assessment
GET  /design/stream           → SSE stream of agent node events
GET  /design/research/stream  → deep design-review mode
"""
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Any
import json

from agents.graph import run_graph, stream_graph
from core.instances import chroma

router = APIRouter(prefix="/design", tags=["design"])

_SEVERITY_SCORE = {"critical": 85, "high": 75, "medium": 50, "low": 25}


@router.get("/register")
async def risk_register(limit: int = 200) -> list[dict[str, Any]]:
    """The living design risk register: every analysis the agent has run,
    read straight from failure memory (records with status=design_analysis)."""
    stored = await chroma.list_records(limit=limit)
    rows = []
    for item in stored:
        meta = item.get("metadata", {})
        if meta.get("status") != "design_analysis":
            continue
        severity = str(meta.get("severity", "medium")).lower()
        rows.append({
            "id": item["id"],
            "query": meta.get("title", ""),
            "component": meta.get("component", ""),
            "subsystem": meta.get("subsystem", ""),
            "failure_mode": meta.get("failure_mode", ""),
            "risk_level": meta.get("risk_level", severity.upper()),
            # Older records predate risk_score persistence — derive from severity
            "risk_score": meta.get("risk_score") or _SEVERITY_SCORE.get(severity, 50),
            "confidence": meta.get("confidence", 0),
            "summary": meta.get("root_cause", ""),
            "recommendations": meta.get("corrective_action", ""),
            "created_at": meta.get("created_at", ""),
        })
    rows.sort(key=lambda r: r["created_at"], reverse=True)
    return rows


class AnalyzeRequest(BaseModel):
    query: str
    context: dict = {}   # {component, subsystem, platform, ...}
    mode: str = "quick"  # "quick" | "research"


@router.post("/analyze")
async def analyze_endpoint(body: AnalyzeRequest) -> dict[str, Any]:
    return await run_graph(body.query, body.context, mode=body.mode)


def _sse(generator_factory):
    async def event_generator():
        try:
            async for event in generator_factory():
                yield f"data: {json.dumps(event)}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/stream")
async def stream_analysis(query: str = "Assess the risk of increasing coolant pump impeller speed by 15%"):
    """SSE endpoint streaming LangGraph node events in real-time."""
    return _sse(lambda: stream_graph(query, {}, mode="quick"))


@router.get("/research/stream")
async def research_stream(query: str = "Deep design review of the proposed coolant pump change"):
    """SSE endpoint for deep design-review mode — more iterations, richer report."""
    return _sse(lambda: stream_graph(query, {}, mode="research"))
