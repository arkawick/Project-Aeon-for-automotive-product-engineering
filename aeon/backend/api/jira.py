"""
JIRA endpoints — outbound ticket creation (human-in-the-loop: UI button only)
and inbound issue import into failure memory.
"""
from fastapi import APIRouter
from pydantic import BaseModel
from typing import Any

from services import jira_service
from services.ingest_service import store_claim

router = APIRouter(prefix="/jira", tags=["jira"])


@router.get("/status")
async def jira_status() -> dict[str, Any]:
    return jira_service.status()


class TicketRequest(BaseModel):
    summary: str
    description: str
    risk_level: str = "MEDIUM"
    record_id: str = ""          # aeon analysis id, added as a label for traceability
    labels: list[str] = []


@router.post("/ticket")
async def create_ticket(body: TicketRequest) -> dict[str, Any]:
    labels = ["aeon", "design-risk"] + body.labels
    if body.record_id:
        labels.append(body.record_id)
    return await jira_service.create_ticket(
        summary=body.summary,
        description=body.description,
        risk_level=body.risk_level,
        labels=labels,
    )


class ImportRequest(BaseModel):
    max_results: int = 60


@router.post("/seed")
async def seed_issues() -> dict[str, Any]:
    """Push the curated quality issues into the real Jira project (idempotent by
    summary) so a subsequent live import round-trips rich, graph-enriching data."""
    return await jira_service.seed_issues()


@router.post("/import")
async def import_issues(body: ImportRequest) -> dict[str, Any]:
    """Pull quality issues from JIRA and ingest them into failure memory."""
    issues = await jira_service.fetch_issues(max_results=body.max_results)
    claims = jira_service.issues_to_claims(issues)

    imported, chroma_ok, neo4j_ok = [], 0, 0
    for claim in claims:
        result = await store_claim(claim, source="jira")
        chroma_ok += result["chromadb_stored"]
        neo4j_ok += result["neo4j_stored"]
        imported.append(result["record_id"])

    return {
        "fetched": len(issues),
        "imported": len(imported),
        "chromadb_stored": chroma_ok,
        "neo4j_stored": neo4j_ok,
        "records": imported,
        "mock": not jira_service.configured(),
    }
