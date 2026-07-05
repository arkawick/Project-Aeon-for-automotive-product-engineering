"""
Live ingestion endpoints — the external-facing write API.

POST /ingest/claim is the webhook a problem-management / warranty system
would call in production. The feed endpoints control the built-in simulator
that stands in for that external system during a demo.
"""
from fastapi import APIRouter
from pydantic import BaseModel
from typing import Any

from services.ingest_service import store_claim, feed, INGEST_LOG

router = APIRouter(prefix="/ingest", tags=["ingest"])


class ClaimIn(BaseModel):
    component: str
    description: str
    root_cause: str
    id: str = ""
    subsystem: str = "thermal"
    failure_mode: str = "unclassified"
    symptoms: str = ""
    corrective_action: str = ""
    severity: str = "medium"
    platform: str = "unknown"
    claims: int = 0
    warranty_cost_usd: int = 0
    miles_at_failure: int = 0
    detected_stage: str = "field"


@router.post("/claim")
async def ingest_claim(claim: ClaimIn) -> dict[str, Any]:
    """Webhook: ingest one claim from an external system. Upserts by id."""
    return await store_claim(claim.model_dump(), source="webhook")


@router.post("/feed/start")
async def feed_start() -> dict[str, Any]:
    return feed.start()


@router.post("/feed/stop")
async def feed_stop() -> dict[str, Any]:
    return feed.stop()


@router.get("/feed/status")
async def feed_status() -> dict[str, Any]:
    return feed.status()


@router.get("/log")
async def ingest_log(limit: int = 50) -> list[dict[str, Any]]:
    """Most recent ingest events, newest first."""
    return list(INGEST_LOG)[:limit]
