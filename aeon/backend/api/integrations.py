"""
Integration status endpoint — which services are live vs. running in
mock-fallback mode. Used by the dashboard and the smoke test.
"""
from fastapi import APIRouter
from typing import Any

from core import llm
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
        "claude_api": {  # generic LLM slot — provider may be anthropic or azure
            "status": "live" if llm.available() else "mock",
            "provider": llm.provider() or "mock",
            "model": llm.model_name(),
        },
    }
