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

router = APIRouter(prefix="/design", tags=["design"])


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
