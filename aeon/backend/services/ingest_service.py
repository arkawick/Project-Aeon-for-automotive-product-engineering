"""
Ingestion service — the single write path for external claim data.

Three entry points share store_claim():
  - POST /api/ingest/claim   (webhook — what a problem-management system calls)
  - POST /api/memory/import  (CSV batch upload)
  - the built-in feed simulator (stand-in for the external system's push feed)

Every stored claim is appended to an in-memory ingest log (ring buffer) that
the Data Sources page tails.
"""

from __future__ import annotations

import asyncio
import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Any

from core.instances import chroma, neo4j

# Defaults for EVERY field store_claim() reads — so a source that legitimately
# omits one (e.g. a JIRA issue with no extracted root cause) can't KeyError.
CLAIM_DEFAULTS = {
    "id": "",                      # auto-generated when blank
    "component": "unclassified",
    "description": "",
    "root_cause": "",
    "symptoms": "",
    "corrective_action": "",
    "subsystem": "thermal",
    "failure_mode": "unclassified",
    "severity": "medium",
    "platform": "unknown",
    "claims": 0,
    "warranty_cost_usd": 0,
    "miles_at_failure": 0,
    "detected_stage": "field",
}

# Ring buffer of recent ingest events for the UI log
INGEST_LOG: deque[dict] = deque(maxlen=100)


def _log(source: str, record_id: str, rec: dict, stored: bool) -> None:
    INGEST_LOG.appendleft({
        "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "source": source,                      # webhook | csv | live_feed
        "record_id": record_id,
        "component": rec.get("component", ""),
        "subsystem": rec.get("subsystem", ""),
        "description": (rec.get("description") or "")[:90],
        "stored": stored,
    })


def _int(value: Any) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


async def store_claim(rec: dict, source: str = "webhook") -> dict[str, Any]:
    """Normalize one claim and upsert it into both memory stores."""
    rec = {**CLAIM_DEFAULTS, **{k: v for k, v in rec.items() if v not in (None, "")}}
    record_id = rec["id"] or f"wc_{uuid.uuid4().hex[:8]}"

    chroma_ok = await chroma.store_failure(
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
            "claims": _int(rec["claims"]),
            "warranty_cost_usd": _int(rec["warranty_cost_usd"]),
            "miles_at_failure": _int(rec["miles_at_failure"]),
            "detected_stage": rec["detected_stage"],
            "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        },
    )
    neo4j_ok = await neo4j.store_failure(
        record_id=record_id,
        component_id=rec["component"],
        subsystem=rec["subsystem"],
        failure_mode=rec["failure_mode"],
        corrective_action=rec["corrective_action"] or "none recorded",
        severity=rec["severity"],
    )

    stored = bool(chroma_ok or neo4j_ok)
    _log(source, record_id, rec, stored)
    return {"record_id": record_id, "chromadb_stored": bool(chroma_ok), "neo4j_stored": bool(neo4j_ok)}


# ---------------------------------------------------------------------------
# Feed simulator — stand-in for the external problem-management system.
# One pass over a fixed pool (bounded, predictable for a live demo), fixed
# record ids so re-runs upsert instead of piling up duplicates.
# ---------------------------------------------------------------------------

FEED_INTERVAL_SECONDS = 4

LIVE_FEED_POOL = [
    {"id": "wc_live_001", "subsystem": "thermal", "component": "thermostat",
     "failure_mode": "thermostat_housing_crack",
     "description": "Thermostat housing hairline crack reported by dealer, coolant weep at housing seam",
     "symptoms": "Coolant smell after cold start; crusty residue at housing; torque check passed",
     "root_cause": "Housing boss over-torqued at plant after torque tool recalibration drift",
     "corrective_action": "Torque tool audit cycle shortened; boss rib added in next revision",
     "severity": "medium", "platform": "P310 sedan", "claims": 12, "warranty_cost_usd": 8400, "miles_at_failure": 9200},
    {"id": "wc_live_002", "subsystem": "thermal", "component": "cooling_fan",
     "failure_mode": "fan_connector_corrosion",
     "description": "Fan power connector corrosion in coastal markets causing intermittent fan dropout",
     "symptoms": "Fan stops intermittently in humid weather; green corrosion on connector pins",
     "root_cause": "Connector seal spec insufficient for salt-air exposure",
     "corrective_action": "Sealed connector variant; dielectric grease added at assembly",
     "severity": "high", "platform": "P290 SUV", "claims": 31, "warranty_cost_usd": 27900, "miles_at_failure": 18100},
    {"id": "wc_live_003", "subsystem": "thermal", "component": "battery_plate",
     "failure_mode": "coolant_fitting_leak",
     "description": "Battery plate quick-connect fitting weeping after winter, micro-leak at O-ring",
     "symptoms": "Coolant level drop over weeks; UV dye trace at plate inlet fitting",
     "root_cause": "O-ring compression set at low temperature; material not rated for -35C",
     "corrective_action": "Low-temp elastomer O-ring; fitting torque spec revised",
     "severity": "high", "platform": "E120 EV crossover", "claims": 9, "warranty_cost_usd": 41300, "miles_at_failure": 12800},
    {"id": "wc_live_004", "subsystem": "powertrain", "component": "fuel_injector",
     "failure_mode": "injector_connector_chafe",
     "description": "Injector harness chafing against rail bracket causing misfire codes",
     "symptoms": "Random single-cylinder misfire; harness insulation worn at bracket edge",
     "root_cause": "Harness routing clip deleted in cost-down left harness resting on bracket",
     "corrective_action": "Routing clip reinstated; bracket edge radiused",
     "severity": "medium", "platform": "P310 sedan", "claims": 22, "warranty_cost_usd": 15600, "miles_at_failure": 26400},
    {"id": "wc_live_005", "subsystem": "thermal", "component": "hose_upper",
     "failure_mode": "hose_ozone_cracking",
     "description": "Upper hose surface ozone cracking in high-smog regions ahead of schedule",
     "symptoms": "Surface crazing at 2 years; no leak yet; durometer within spec",
     "root_cause": "Antiozonant package depleted faster under high ground-level ozone",
     "corrective_action": "EPDM compound antiozonant loading increased for affected regions",
     "severity": "low", "platform": "P290 SUV", "claims": 48, "warranty_cost_usd": 9600, "miles_at_failure": 30500},
    {"id": "wc_live_006", "subsystem": "thermal", "component": "ect_sensor",
     "failure_mode": "sensor_connector_fretting",
     "description": "ECT sensor signal dropout from connector fretting corrosion under vibration",
     "symptoms": "Intermittent implausible-signal DTC; resistance spikes on wiggle test",
     "root_cause": "Micro-motion at tin-plated contacts under engine vibration",
     "corrective_action": "Gold-flash contact variant for high-vibration position",
     "severity": "medium", "platform": "P310 sedan", "claims": 17, "warranty_cost_usd": 6200, "miles_at_failure": 21700},
    {"id": "wc_live_007", "subsystem": "powertrain", "component": "turbocharger",
     "failure_mode": "boost_hose_clamp_slip",
     "description": "Charge-air hose slipping off under peak boost after clamp change",
     "symptoms": "Sudden power loss with hiss; hose found detached at intercooler outlet",
     "root_cause": "New clamp supplier part has lower retained load at temperature",
     "corrective_action": "Clamp retained-load spec added to drawing; supplier requalified",
     "severity": "high", "platform": "P310 sedan turbo", "claims": 14, "warranty_cost_usd": 11200, "miles_at_failure": 8900},
    {"id": "wc_live_008", "subsystem": "thermal", "component": "coolant_heater",
     "failure_mode": "ptc_element_degradation",
     "description": "PTC coolant heater output fading in cold climates, slow cabin warmup complaints",
     "symptoms": "Heater output 30% low at 60k km; element resistance drifted high",
     "root_cause": "PTC element aging accelerated by repeated max-power cold soaks",
     "corrective_action": "Element derating curve added; warranty threshold redefined",
     "severity": "medium", "platform": "E120 EV crossover", "claims": 26, "warranty_cost_usd": 33800, "miles_at_failure": 37600},
]


class FeedSimulator:
    def __init__(self):
        self._task: asyncio.Task | None = None
        self.emitted = 0

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def status(self) -> dict:
        return {
            "running": self.running,
            "emitted": self.emitted,
            "pool_size": len(LIVE_FEED_POOL),
            "interval_seconds": FEED_INTERVAL_SECONDS,
        }

    async def _run(self):
        self.emitted = 0
        for claim in LIVE_FEED_POOL:
            await store_claim(dict(claim), source="live_feed")
            self.emitted += 1
            await asyncio.sleep(FEED_INTERVAL_SECONDS)
        # one pass then auto-stop: bounded and predictable for a live demo

    def start(self) -> dict:
        if not self.running:
            self._task = asyncio.get_event_loop().create_task(self._run())
        return self.status()

    def stop(self) -> dict:
        if self.running:
            self._task.cancel()
        self._task = None
        return self.status()


feed = FeedSimulator()
