"""
Integration status endpoint — which services are live vs. running in
mock-fallback mode. Used by the dashboard and the smoke test.
"""
import os
from fastapi import APIRouter
from typing import Any

from core.instances import chroma, neo4j

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("/status")
async def integrations_status() -> dict[str, Any]:
    return {
        "chromadb": {
            "status": "live" if chroma.collection is not None else "mock",
            "records": await chroma.count(),
        },
        "neo4j": {
            "status": "live" if neo4j.driver is not None else "mock",
        },
        "claude_api": {
            "status": "live" if os.getenv("ANTHROPIC_API_KEY", "").strip() else "mock",
            "model": os.getenv("CLAUDE_MODEL_ID", "claude-opus-4-8"),
        },
    }
