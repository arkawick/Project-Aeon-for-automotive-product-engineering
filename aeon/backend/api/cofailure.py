from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
import json
import asyncio

from services.cofailure_service import analyze_cofailure

router = APIRouter(prefix="/cofailure", tags=["co-failure"])


@router.get("/stream")
async def cofailure_stream(
    subsystem:    str   = Query("", description="Filter: thermal | powertrain | '' for all"),
    min_coupling: float = Query(0.0, ge=0.0, le=1.0),
):
    """SSE stream — mining steps, coupled pairs, AI insight, final graph."""
    async def generate():
        try:
            async for event in analyze_cofailure(subsystem, min_coupling):
                yield f"data: {json.dumps(event)}\n\n"
                await asyncio.sleep(0)
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
