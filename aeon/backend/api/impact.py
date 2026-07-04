from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse
import json
import asyncio

from services.design_impact_service import analyze_design_impact

router = APIRouter(prefix="/impact", tags=["design-impact"])


@router.get("/stream")
async def impact_stream(
    component: str = Query(..., description="Component id, e.g. coolant_pump"),
    change:    str = Query(..., description="Proposed design change description"),
):
    """SSE stream — progress steps, memory recall, risk event, then final graph result."""
    async def generate():
        try:
            async for event in analyze_design_impact(component, change):
                yield f"data: {json.dumps(event)}\n\n"
                await asyncio.sleep(0)
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
