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
JIRA_ISSUE_TYPE = os.getenv("JIRA_ISSUE_TYPE", "Task")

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
    {"key": "QUAL-364", "component": "oil_cooler", "subsystem": "thermal", "platform": "P290 SUV",
     "severity": "high", "failure_mode": "oil_cooler_internal_leak",
     "summary": "Engine oil cooler internal leak cross-contaminating coolant and oil circuits",
     "root_cause": "Plate-stack braze joint fatigue under combined thermal and pressure cycling",
     "corrective_action": "Braze fillet geometry revised; burst-cycle validation extended to 4000 cycles"},
    {"key": "QUAL-379", "component": "egr_cooler", "subsystem": "thermal", "platform": "P290 SUV diesel",
     "severity": "critical", "failure_mode": "egr_cooler_bypass_stuck",
     "summary": "EGR cooler bypass valve sticking open causing high NOx and cooler thermal shock",
     "root_cause": "Soot accumulation on bypass shaft increases friction beyond actuator torque margin",
     "corrective_action": "Shaft coating upgraded; periodic bypass exercise routine added to ECU"},
    {"key": "QUAL-388", "component": "water_jacket", "subsystem": "thermal", "platform": "P310 sedan",
     "severity": "medium", "failure_mode": "core_plug_corrosion",
     "summary": "Engine water jacket core plug corrosion causing coolant seepage at high mileage",
     "root_cause": "Core plug coating breakdown accelerated by depleted coolant inhibitor package",
     "corrective_action": "Stainless core plugs adopted; coolant service interval revised by climate"},
    {"key": "QUAL-401", "component": "coolant_heater", "subsystem": "thermal", "platform": "E120 EV crossover",
     "severity": "medium", "failure_mode": "ptc_relay_weld",
     "summary": "PTC coolant heater relay contact welding leaving heater energized",
     "root_cause": "Inrush current on cold start exceeds relay contact rating over life",
     "corrective_action": "Soft-start pre-charge added; relay uprated"},
    {"key": "QUAL-412", "component": "crank_bearing", "subsystem": "powertrain", "platform": "P310 sedan turbo",
     "severity": "critical", "failure_mode": "bearing_cavitation",
     "summary": "Crankshaft main bearing cavitation erosion on high-output turbo variant",
     "root_cause": "Oil film pressure fluctuation at high BMEP induces cavitation at bearing groove edge",
     "corrective_action": "Groove edge chamfer added; oil feed timing adjusted"},
    {"key": "QUAL-425", "component": "radiator", "subsystem": "thermal", "platform": "P290 SUV",
     "severity": "high", "failure_mode": "radiator_tank_crack",
     "summary": "Radiator plastic end-tank cracking at inlet neck after thermal cycling",
     "root_cause": "Glass-fill nylon embrittlement at inlet boss from sustained over-temperature events",
     "corrective_action": "Boss wall thickness increased; high-temp nylon grade adopted"},
    {"key": "QUAL-433", "component": "thermostat", "subsystem": "thermal", "platform": "P310 sedan",
     "severity": "medium", "failure_mode": "thermostat_stuck_closed",
     "summary": "Thermostat sticking closed causing rapid overheat on highway pulls",
     "root_cause": "Wax element contamination from casting flash in coolant gallery",
     "corrective_action": "Gallery deburr step added; wax element supplier requalified"},
    {"key": "QUAL-447", "component": "cabin_blower", "subsystem": "thermal", "platform": "E120 EV crossover",
     "severity": "low", "failure_mode": "blower_bearing_noise",
     "summary": "HVAC cabin blower bearing noise at high speed reported on early build",
     "root_cause": "Sleeve bearing oil migration under repeated thermal soak",
     "corrective_action": "Sealed ball-bearing motor adopted for HVAC blower"},
    {"key": "QUAL-451", "component": "turbocharger", "subsystem": "powertrain", "platform": "P310 sedan turbo",
     "severity": "high", "failure_mode": "vnt_vane_sticking",
     "summary": "Variable-nozzle turbine vanes sticking from soot causing boost oscillation",
     "root_cause": "Vane clearance closes with carbon deposit build-up on cold-climate short trips",
     "corrective_action": "Vane clearance opened; ECU regeneration cycle frequency raised"},
    {"key": "QUAL-460", "component": "coolant_valve", "subsystem": "thermal", "platform": "E120 EV crossover",
     "severity": "high", "failure_mode": "valve_actuator_stall",
     "summary": "Multi-way coolant valve actuator stalling, blocking battery cooling loop",
     "root_cause": "Gear-train grease stiffening at low temperature exceeds motor torque",
     "corrective_action": "Low-temp grease spec; actuator torque margin increased"},
    {"key": "QUAL-468", "component": "water_jacket", "subsystem": "powertrain", "platform": "P310 sedan turbo",
     "severity": "critical", "failure_mode": "cylinder_head_hotspot_crack",
     "summary": "Cylinder head water jacket hot-spot cracking between exhaust valve seats",
     "root_cause": "Insufficient coolant flow at exhaust bridge under high-load sustained operation",
     "corrective_action": "Jacket core revised to raise bridge flow; drilled cooling passage added"},
    {"key": "QUAL-472", "component": "intercooler", "subsystem": "powertrain", "platform": "P290 SUV diesel",
     "severity": "medium", "failure_mode": "intercooler_condensate_ingest",
     "summary": "Charge-air cooler condensate ingestion causing hydraulic misfire on tip-in",
     "root_cause": "Condensate pooling in cooler tank in cold humid conditions without drain",
     "corrective_action": "Cooler drain slot added; ECU condensate purge strategy calibrated"},
    {"key": "QUAL-489", "component": "ect_sensor", "subsystem": "thermal", "platform": "P290 SUV",
     "severity": "medium", "failure_mode": "ect_sensor_drift_high",
     "summary": "Coolant temperature sensor reading drift high triggering false overheat derate",
     "root_cause": "Thermistor bead resin absorbs coolant over life shifting resistance curve",
     "corrective_action": "Hermetic thermistor bead adopted; plausibility window widened"},
    {"key": "QUAL-495", "component": "oil_pump", "subsystem": "powertrain", "platform": "P310 sedan",
     "severity": "critical", "failure_mode": "oil_pump_relief_stuck_open",
     "summary": "Oil pump pressure relief valve stuck open causing low oil pressure at idle hot",
     "root_cause": "Machining swarf lodging under relief plunger on early production lot",
     "corrective_action": "Bore cleanliness spec tightened; relief plunger edge deburred"},
    {"key": "QUAL-503", "component": "heater_core", "subsystem": "thermal", "platform": "P310 sedan",
     "severity": "high", "failure_mode": "heater_core_tube_leak",
     "summary": "Heater core tube-to-header joint leak wetting cabin carpet",
     "root_cause": "Header braze fillet voids at tube ends from flux starvation",
     "corrective_action": "Flux application controlled; leak test pressure raised"},
    {"key": "QUAL-511", "component": "vvt_solenoid", "subsystem": "powertrain", "platform": "P290 SUV",
     "severity": "medium", "failure_mode": "vvt_screen_clog",
     "summary": "Variable valve timing solenoid oil screen clogging setting cam correlation DTC",
     "root_cause": "Sludge from extended oil change interval blocks solenoid feed screen",
     "corrective_action": "Screen mesh area increased; oil interval guidance revised by duty"},
    {"key": "QUAL-520", "component": "cooling_fan", "subsystem": "thermal", "platform": "P310 sedan",
     "severity": "medium", "failure_mode": "fan_motor_brush_wear",
     "summary": "Cooling fan brushed motor commutator wear causing fan failure before target life",
     "root_cause": "Brush spring load loss at high underhood temperature accelerates wear",
     "corrective_action": "Brushless fan motor introduced on running change"},
    {"key": "QUAL-528", "component": "degas_bottle", "subsystem": "thermal", "platform": "E120 EV crossover",
     "severity": "low", "failure_mode": "degas_weld_seam_seep",
     "summary": "Coolant degas bottle weld seam micro-seep found on cold-climate fleet",
     "root_cause": "Vibration weld energy variation leaves thin bond at seam corners",
     "corrective_action": "Weld energy window tightened; corner geometry revised"},
    {"key": "QUAL-534", "component": "timing_chain", "subsystem": "powertrain", "platform": "P290 SUV",
     "severity": "high", "failure_mode": "chain_guide_wear",
     "summary": "Timing chain plastic guide wearing through causing chain slap and metal debris",
     "root_cause": "Guide material softening at sustained high oil temperature on towing duty",
     "corrective_action": "Guide material upgraded; oil cooler capacity increased on tow package"},
    {"key": "QUAL-542", "component": "chiller", "subsystem": "thermal", "platform": "E120 EV crossover",
     "severity": "critical", "failure_mode": "chiller_refrigerant_coolant_breach",
     "summary": "Battery chiller internal breach mixing refrigerant into coolant loop",
     "root_cause": "Plate braze fatigue at refrigerant-to-coolant interface under pressure cycling",
     "corrective_action": "Plate stack redesigned; proof-pressure and helium leak test added"},
    {"key": "QUAL-556", "component": "brake_master_cylinder", "subsystem": "braking", "platform": "P310 sedan",
     "severity": "critical", "failure_mode": "master_cylinder_internal_bypass",
     "summary": "Brake master cylinder internal seal bypass causing long pedal travel and reduced braking",
     "root_cause": "Primary cup seal wear from brake-fluid contamination allows internal fluid bypass",
     "corrective_action": "Seal compound upgraded; bore surface finish tightened"},
    {"key": "QUAL-563", "component": "brake_rotor", "subsystem": "braking", "platform": "P290 SUV",
     "severity": "medium", "failure_mode": "rotor_thermal_warp",
     "summary": "Front brake rotor thermal warp causing steering-wheel judder when braking from high speed",
     "root_cause": "Rotor vane design gives uneven cooling and localized hot spots under repeated hard stops",
     "corrective_action": "Directional-vane rotor adopted; pad compound revised for even deposition"},
    {"key": "QUAL-571", "component": "onboard_charger", "subsystem": "battery", "platform": "E120 EV crossover",
     "severity": "high", "failure_mode": "onboard_charger_thermal_derate",
     "summary": "Onboard AC charger derating to half power in warm ambient, doubling home charge time",
     "root_cause": "Charger power-module thermal-paste pump-out raises junction temperature and forces derate",
     "corrective_action": "Thermal interface material upgraded; heatsink contact pressure increased"},
    {"key": "QUAL-579", "component": "battery_contactor", "subsystem": "battery", "platform": "E120 EV crossover",
     "severity": "critical", "failure_mode": "contactor_contact_weld",
     "summary": "HV battery main contactor contact welding, leaving the pack unable to open (service risk)",
     "root_cause": "Repeated high-inrush closing without precharge completion pits and welds the contacts",
     "corrective_action": "Precharge-verification interlock added; contactor uprated for inrush"},
    {"key": "QUAL-588", "component": "starter_motor", "subsystem": "electrical", "platform": "T400 pickup",
     "severity": "medium", "failure_mode": "starter_solenoid_contact_wear",
     "summary": "Starter solenoid contact erosion causing intermittent no-crank on stop-start vehicles",
     "root_cause": "High stop-start cycle count erodes the copper solenoid contacts beyond life rating",
     "corrective_action": "Silver-alloy contacts for stop-start variant; contact area increased"},
    {"key": "QUAL-596", "component": "body_control_module", "subsystem": "electrical", "platform": "C240 hatchback",
     "severity": "high", "failure_mode": "bcm_sleep_drain",
     "summary": "Body control module failing to enter sleep, draining the 12V battery overnight",
     "root_cause": "CAN wake line held active by a chattering door-latch switch input",
     "corrective_action": "Input debounce and wake-source masking added in BCM software"},
    {"key": "QUAL-604", "component": "shift_solenoid", "subsystem": "transmission", "platform": "P290 SUV",
     "severity": "high", "failure_mode": "shift_solenoid_stuck",
     "summary": "Transmission shift solenoid sticking causing limp-home mode and harsh gear engagement",
     "root_cause": "Varnish build-up on the solenoid spool from overheated fluid on sustained grades",
     "corrective_action": "Solenoid bore coating added; auxiliary transmission cooler on tow package"},
    {"key": "QUAL-612", "component": "clutch_pack", "subsystem": "transmission", "platform": "P310 sedan turbo",
     "severity": "medium", "failure_mode": "clutch_pack_glazing",
     "summary": "Dual-clutch pack glazing causing slip and juddering launches on the high-torque variant",
     "root_cause": "Clutch adaptation limits exceeded under aggressive launch use, raising clutch temperature",
     "corrective_action": "Clutch clamp-load increased; adaptation and thermal-protection logic revised"},
    {"key": "QUAL-620", "component": "control_arm", "subsystem": "suspension", "platform": "P290 SUV",
     "severity": "medium", "failure_mode": "control_arm_bushing_wear",
     "summary": "Front lower control arm bushing premature wear causing clunk and alignment drift",
     "root_cause": "Bushing rubber ozone-cracks and voids under high-articulation off-road duty",
     "corrective_action": "Void-free hydro bushing adopted; rubber antiozonant loading increased"},
    {"key": "QUAL-628", "component": "steering_rack", "subsystem": "steering", "platform": "C240 hatchback",
     "severity": "medium", "failure_mode": "steering_rack_knock",
     "summary": "Steering rack knock over bumps traced to excessive yoke clearance developing over life",
     "root_cause": "Rack yoke spring relaxation lets clearance open beyond spec with wear",
     "corrective_action": "Auto-adjusting yoke mechanism adopted; spring spec locked"},
    {"key": "QUAL-636", "component": "condenser", "subsystem": "hvac", "platform": "T400 pickup",
     "severity": "medium", "failure_mode": "condenser_stone_impact_leak",
     "summary": "A/C condenser refrigerant leak from stone impact leaving the climate system inoperative",
     "root_cause": "Exposed lower condenser face lacks stone shielding in the grille opening",
     "corrective_action": "Stone-guard mesh added; micro-channel tube wall thickness increased"},
    {"key": "QUAL-644", "component": "blend_door_actuator", "subsystem": "hvac", "platform": "P310 sedan",
     "severity": "low", "failure_mode": "blend_door_gear_strip",
     "summary": "HVAC blend-door actuator gear stripping, causing stuck cabin temperature and a clicking noise",
     "root_cause": "Actuator plastic gear teeth wear when the door binds against a misaligned case seal",
     "corrective_action": "Actuator torque margin raised; case-half alignment dowels added"},
    {"key": "QUAL-652", "component": "catalytic_converter", "subsystem": "emissions", "platform": "P290 SUV diesel",
     "severity": "critical", "failure_mode": "catalyst_substrate_meltdown",
     "summary": "Catalytic converter substrate meltdown from raw-fuel exposure after an upstream misfire",
     "root_cause": "Sustained misfire dumps unburned fuel into the catalyst causing an exotherm and substrate melt",
     "corrective_action": "Misfire-detection catalyst-protection fuel cutoff added; substrate uprated"},
    {"key": "QUAL-660", "component": "radar_sensor", "subsystem": "adas", "platform": "P310 sedan",
     "severity": "high", "failure_mode": "radar_fascia_misalignment",
     "summary": "Front radar misalignment after minor fascia repair causing ACC and AEB fault codes",
     "root_cause": "Fascia bracket tolerance stack shifts radar boresight beyond self-alignment range",
     "corrective_action": "Radar mount indexing feature added; service recalibration procedure updated"},
    {"key": "QUAL-668", "component": "head_unit", "subsystem": "infotainment", "platform": "E120 EV crossover",
     "severity": "medium", "failure_mode": "head_unit_reboot_loop",
     "summary": "Infotainment head unit intermittent reboot loop leaving nav and backup camera unavailable",
     "root_cause": "Memory leak in the map-rendering process exhausts RAM after long drive cycles",
     "corrective_action": "Software patch fixes the leak; watchdog graceful-restart added"},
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


# --- structured field round-trip -------------------------------------------
# Real Jira issues are free-form, so a plain import can't recover the
# component / failure mode / root cause that failure memory needs. seed_issues()
# writes those into each issue's LABELS (machine fields, no spaces allowed) and
# DESCRIPTION (free-text fields); _parse_issue reads them back out. This is what
# lets a genuine live import produce graph-enriching records instead of a pile
# of "unclassified" ones.
SEED_LABEL = "aeon-quality"
_LABEL_KEYS = {"cmp": "component", "sub": "subsystem", "mode": "failure_mode", "sev": "severity"}


def _encode_labels(issue: dict) -> list[str]:
    return [
        SEED_LABEL,
        f"cmp__{issue['component']}",
        f"sub__{issue['subsystem']}",
        f"mode__{issue['failure_mode']}",
        f"sev__{issue['severity']}",
    ]


def _adf_to_text(adf: Any) -> str:
    """Flatten an Atlassian Document Format body to newline-joined paragraph text."""
    lines: list[str] = []

    def walk(node: Any) -> None:
        if not isinstance(node, dict):
            return
        if node.get("type") == "paragraph":
            lines.append("".join(
                c.get("text", "") for c in node.get("content", []) if isinstance(c, dict) and c.get("type") == "text"
            ))
        else:
            for child in node.get("content", []):
                walk(child)

    walk(adf or {})
    return "\n".join(lines)


def _parse_issue(it: dict) -> dict:
    """Map a raw JIRA v3 issue object to our issue shape, decoding the structured
    fields seed_issues() wrote into labels + description. Falls back to sane
    defaults for issues that weren't seeded (so a manual import still works)."""
    f = it.get("fields", {})

    meta: dict[str, str] = {}
    for label in (f.get("labels") or []):
        if "__" in label:
            prefix, value = label.split("__", 1)
            if prefix in _LABEL_KEYS:
                meta[_LABEL_KEYS[prefix]] = value

    desc: dict[str, str] = {}
    for line in _adf_to_text(f.get("description")).split("\n"):
        low = line.lower()
        for marker, key in (("root cause:", "root_cause"),
                            ("corrective action:", "corrective_action"),
                            ("platform:", "platform")):
            if low.startswith(marker):
                desc[key] = line.split(":", 1)[1].strip()

    return {
        "key": it.get("key", ""),
        "summary": f.get("summary", ""),
        "root_cause": desc.get("root_cause", ""),
        "corrective_action": desc.get("corrective_action", ""),
        "component": meta.get("component", ""),
        "subsystem": meta.get("subsystem", "thermal"),
        "platform": desc.get("platform", "unknown"),
        "severity": meta.get("severity") or {"Highest": "critical", "High": "high"}.get(
            (f.get("priority") or {}).get("name", ""), "medium"),
        "failure_mode": meta.get("failure_mode", "unclassified"),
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

    # Only pull issues Aeon seeded — a real project is full of unrelated tickets
    # that carry no component/failure data and would import as "unclassified".
    jql = f'project = {JIRA_PROJECT_KEY} AND labels = "{SEED_LABEL}" ORDER BY created DESC'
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
            issues = [_parse_issue(it) for it in resp.json().get("issues", [])]
            # Not seeded yet → fall back to the same curated set as mock so the
            # inbound demo still shows rich records.
            return issues or [dict(i) for i in MOCK_JIRA_ISSUES[:max_results]]
    except Exception:
        return [dict(i) for i in MOCK_JIRA_ISSUES[:max_results]]


# ---------------------------------------------------------------------------
# Seeding: push the curated quality issues INTO the real Jira project so a
# genuine live import round-trips rich data back. Idempotent by summary.
# ---------------------------------------------------------------------------

def _seed_description(issue: dict) -> str:
    return "\n".join([
        issue["summary"],
        "",
        f"Root cause: {issue['root_cause']}",
        f"Corrective action: {issue['corrective_action']}",
        f"Platform: {issue['platform']}",
    ])


async def _existing_seed_summaries(client: httpx.AsyncClient) -> set[str]:
    """Summaries already seeded (label = aeon-quality), so re-seeding is a no-op."""
    jql = f'project = {JIRA_PROJECT_KEY} AND labels = "{SEED_LABEL}" ORDER BY created DESC'
    try:
        resp = await client.post(
            f"{JIRA_BASE_URL}/rest/api/3/search/jql",
            json={"jql": jql, "maxResults": 200, "fields": ["summary"]},
            auth=_auth(), headers={"Accept": "application/json"},
        )
        if resp.status_code == 404:
            resp = await client.get(
                f"{JIRA_BASE_URL}/rest/api/3/search",
                params={"jql": jql, "maxResults": 200, "fields": "summary"}, auth=_auth(),
            )
        resp.raise_for_status()
        return {it.get("fields", {}).get("summary", "") for it in resp.json().get("issues", [])}
    except Exception:
        return set()


async def seed_issues() -> dict[str, Any]:
    """Create the curated MOCK_JIRA_ISSUES as real Jira issues (encoding the
    structured fields in labels + description). Skips issues already seeded."""
    if not configured():
        return {"configured": False, "created": 0, "skipped": 0, "errors": [],
                "detail": "Jira not configured; nothing seeded (mock import already returns these issues)."}

    created: list[str] = []
    skipped = 0
    errors: list[str] = []

    async with httpx.AsyncClient(timeout=20.0) as client:
        existing = await _existing_seed_summaries(client)
        for issue in MOCK_JIRA_ISSUES:
            if issue["summary"] in existing:
                skipped += 1
                continue
            payload = {
                "fields": {
                    "project": {"key": JIRA_PROJECT_KEY},
                    "issuetype": {"name": JIRA_ISSUE_TYPE},
                    "summary": issue["summary"][:250],
                    "description": _adf(_seed_description(issue)),
                    "labels": _encode_labels(issue),
                }
            }
            try:
                resp = await client.post(f"{JIRA_BASE_URL}/rest/api/3/issue",
                                         json=payload, auth=_auth())
                resp.raise_for_status()
                created.append(resp.json()["key"])
            except Exception as exc:
                detail = ""
                try:
                    detail = f" — {exc.response.text[:200]}"  # type: ignore[attr-defined]
                except Exception:
                    pass
                errors.append(f"{issue['summary'][:50]}: {str(exc)[:120]}{detail}")

    return {"configured": True, "created": len(created), "skipped": skipped,
            "keys": created, "errors": errors, "project": JIRA_PROJECT_KEY}


def issues_to_claims(issues: list[dict]) -> list[dict]:
    return [_issue_to_claim(i) for i in issues if i.get("summary")]
