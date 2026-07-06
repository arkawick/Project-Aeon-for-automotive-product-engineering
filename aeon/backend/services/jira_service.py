"""
JIRA integration — both directions, mock-fallback everywhere.

Outbound: create_ticket() files a design-risk finding as a JIRA issue
          (human-in-the-loop: only ever called from an explicit button).
Inbound:  fetch_issues() pulls quality issues from a JIRA project so they
          can be ingested into failure memory.

Without JIRA_BASE_URL/JIRA_EMAIL/JIRA_API_TOKEN configured, both directions
return demo-quality mock data (fake ticket keys, canned issues) so the flow
always works live.
"""

from __future__ import annotations

import itertools
import os
from typing import Any

import httpx

JIRA_BASE_URL = os.getenv("JIRA_BASE_URL", "").rstrip("/")
JIRA_EMAIL = os.getenv("JIRA_EMAIL", "")
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN", "")
JIRA_PROJECT_KEY = os.getenv("JIRA_PROJECT_KEY", "AEON")

_mock_counter = itertools.count(101)

PRIORITY_BY_RISK = {"HIGH": "Highest", "CRITICAL": "Highest", "MEDIUM": "High", "LOW": "Medium"}


def configured() -> bool:
    return bool(JIRA_BASE_URL and JIRA_EMAIL and JIRA_API_TOKEN)


def status() -> dict[str, Any]:
    return {
        "status": "live" if configured() else "mock",
        "base_url": JIRA_BASE_URL or None,
        "project_key": JIRA_PROJECT_KEY,
    }


def _auth() -> tuple[str, str]:
    return (JIRA_EMAIL, JIRA_API_TOKEN)


def _adf(text: str) -> dict:
    """Minimal Atlassian Document Format body (one paragraph per line)."""
    return {
        "type": "doc",
        "version": 1,
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": line or " "}]}
            for line in text.split("\n")
        ],
    }


async def create_ticket(summary: str, description: str, risk_level: str = "MEDIUM",
                        labels: list[str] | None = None) -> dict[str, Any]:
    labels = labels or ["aeon", "design-risk"]

    if not configured():
        key = f"{JIRA_PROJECT_KEY}-{next(_mock_counter)}"
        return {
            "key": key,
            "url": f"https://your-org.atlassian.net/browse/{key}",
            "mock": True,
        }

    payload = {
        "fields": {
            "project": {"key": JIRA_PROJECT_KEY},
            "issuetype": {"name": "Task"},
            "summary": summary[:250],
            "description": _adf(description),
            "labels": labels,
            "priority": {"name": PRIORITY_BY_RISK.get(risk_level.upper(), "High")},
        }
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(f"{JIRA_BASE_URL}/rest/api/3/issue",
                                     json=payload, auth=_auth())
            resp.raise_for_status()
            key = resp.json()["key"]
            return {"key": key, "url": f"{JIRA_BASE_URL}/browse/{key}", "mock": False}
    except Exception as exc:
        # Live call failed → degrade to mock rather than break the demo
        key = f"{JIRA_PROJECT_KEY}-{next(_mock_counter)}"
        return {"key": key, "url": f"https://your-org.atlassian.net/browse/{key}",
                "mock": True, "error": str(exc)[:200]}


# ---------------------------------------------------------------------------
# Inbound: JIRA issues → claim dicts ready for store_claim()
# ---------------------------------------------------------------------------

MOCK_JIRA_ISSUES = [
    {"key": "QUAL-311", "component": "thermostat", "subsystem": "thermal", "platform": "P310 sedan",
     "severity": "high", "failure_mode": "thermostat_seal_extrusion",
     "summary": "Thermostat housing seal extrusion at high coolant pressure on P310 durability fleet",
     "root_cause": "Seal groove volume insufficient at max pressure and temperature combination",
     "corrective_action": "Groove redesign released in rev C; interim torque reduction TSB"},
    {"key": "QUAL-327", "component": "battery_plate", "subsystem": "thermal", "platform": "E120 EV crossover",
     "severity": "critical", "failure_mode": "manifold_weld_porosity",
     "summary": "Cooling plate manifold weld porosity found in supplier audit batch",
     "root_cause": "Weld parameter drift after electrode change interval extended",
     "corrective_action": "Electrode interval reverted; leak test sampling raised to 100% for 90 days"},
    {"key": "QUAL-342", "component": "cooling_fan", "subsystem": "thermal", "platform": "P290 SUV",
     "severity": "medium", "failure_mode": "fan_hub_creep",
     "summary": "Fan hub plastic creep at high underhood temperature causing blade wobble",
     "root_cause": "Glass-fill percentage reduced by supplier substitution without approval",
     "corrective_action": "Material spec locked with CoA requirement; supplier audit"},
    {"key": "QUAL-358", "component": "fuel_injector", "subsystem": "powertrain", "platform": "P310 sedan",
     "severity": "high", "failure_mode": "injector_oring_swell",
     "summary": "Injector O-ring swelling with new fuel blend in market XYZ",
     "root_cause": "Elastomer compatibility not validated against E25 blend",
     "corrective_action": "Fluorocarbon O-ring released for affected markets"},
]


def _issue_to_claim(issue: dict) -> dict:
    """Map a JIRA-shaped issue to the claim schema store_claim() expects."""
    return {
        "id": f"jira_{issue['key'].lower().replace('-', '_')}",
        "component": issue.get("component") or "unclassified",
        "subsystem": issue.get("subsystem", "thermal"),
        "platform": issue.get("platform", "unknown"),
        "severity": issue.get("severity", "medium"),
        "failure_mode": issue.get("failure_mode", "unclassified"),
        "description": issue.get("summary", ""),
        "symptoms": "",
        "root_cause": issue.get("root_cause", ""),
        "corrective_action": issue.get("corrective_action", ""),
        "detected_stage": "field",
    }


def _parse_issue(it: dict) -> dict:
    """Map a raw JIRA v3 issue object to our issue shape."""
    f = it.get("fields", {})
    return {
        "key": it.get("key", ""),
        "summary": f.get("summary", ""),
        "root_cause": "",          # free-form in real projects; left for triage
        "corrective_action": "",
        "component": "", "subsystem": "thermal", "platform": "unknown",
        "severity": {"Highest": "critical", "High": "high"}.get(
            (f.get("priority") or {}).get("name", ""), "medium"),
        "failure_mode": "unclassified",
    }


async def fetch_issues(max_results: int = 10) -> list[dict[str, Any]]:
    """Fetch quality issues. Live: JQL search on the configured project.
    Mock: canned issues so the inbound demo works without credentials.

    Uses the current POST /rest/api/3/search/jql endpoint (the old
    GET /rest/api/3/search was deprecated by Atlassian in 2025); falls back to
    that legacy GET endpoint if the new one 404s on an older instance, then to
    mock issues on any failure."""
    if not configured():
        return [dict(i) for i in MOCK_JIRA_ISSUES[:max_results]]

    jql = f"project = {JIRA_PROJECT_KEY} ORDER BY created DESC"
    fields = ["summary", "description", "labels", "priority"]

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{JIRA_BASE_URL}/rest/api/3/search/jql",
                json={"jql": jql, "maxResults": max_results, "fields": fields},
                auth=_auth(),
                headers={"Accept": "application/json"},
            )
            # Legacy-instance fallback: older Jira/Data Center lacks /search/jql
            if resp.status_code == 404:
                resp = await client.get(
                    f"{JIRA_BASE_URL}/rest/api/3/search",
                    params={"jql": jql, "maxResults": max_results, "fields": ",".join(fields)},
                    auth=_auth(),
                )
            resp.raise_for_status()
            return [_parse_issue(it) for it in resp.json().get("issues", [])]
    except Exception:
        return [dict(i) for i in MOCK_JIRA_ISSUES[:max_results]]


def issues_to_claims(issues: list[dict]) -> list[dict]:
    return [_issue_to_claim(i) for i in issues if i.get("summary")]
