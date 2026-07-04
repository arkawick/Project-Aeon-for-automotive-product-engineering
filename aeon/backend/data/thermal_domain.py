"""
Domain model for the thermal-management subsystem (plus a small powertrain
set proving the schema generalizes — every record carries a `subsystem` tag).

Three datasets:
  COMPONENTS / COMPONENT_EDGES — the physical component graph
  SIMULATIONS                 — CFD / FEA / thermal-cycle outputs per component
  FAILURE_RECORDS             — historical failures + warranty RCA (seeded into
                                ChromaDB + Neo4j via /api/memory/seed)
"""

# ---------------------------------------------------------------------------
# Component graph
# ---------------------------------------------------------------------------

COMPONENTS = [
    # Thermal management
    {"id": "coolant_pump",       "name": "Electric Coolant Pump",      "subsystem": "thermal", "type": "Actuator",   "criticality": "high"},
    {"id": "thermostat",         "name": "Map-Controlled Thermostat",  "subsystem": "thermal", "type": "Valve",      "criticality": "high"},
    {"id": "radiator",           "name": "Main Radiator",              "subsystem": "thermal", "type": "HeatExchanger", "criticality": "high"},
    {"id": "cooling_fan",        "name": "PWM Cooling Fan",            "subsystem": "thermal", "type": "Actuator",   "criticality": "medium"},
    {"id": "hose_upper",         "name": "Upper Radiator Hose",        "subsystem": "thermal", "type": "Conduit",    "criticality": "medium"},
    {"id": "hose_lower",         "name": "Lower Radiator Hose",        "subsystem": "thermal", "type": "Conduit",    "criticality": "medium"},
    {"id": "expansion_tank",     "name": "Expansion Tank",             "subsystem": "thermal", "type": "Reservoir",  "criticality": "low"},
    {"id": "heater_core",        "name": "Heater Core",                "subsystem": "thermal", "type": "HeatExchanger", "criticality": "medium"},
    {"id": "water_jacket",       "name": "Engine Water Jacket",        "subsystem": "thermal", "type": "Structure",  "criticality": "high"},
    {"id": "ect_sensor",         "name": "Coolant Temp Sensor (ECT)",  "subsystem": "thermal", "type": "Sensor",     "criticality": "high"},
    {"id": "oil_cooler",         "name": "Engine Oil Cooler",          "subsystem": "thermal", "type": "HeatExchanger", "criticality": "medium"},
    {"id": "egr_cooler",         "name": "EGR Cooler",                 "subsystem": "thermal", "type": "HeatExchanger", "criticality": "medium"},
    {"id": "battery_plate",      "name": "Battery Cooling Plate",      "subsystem": "thermal", "type": "HeatExchanger", "criticality": "high"},
    {"id": "coolant_heater",     "name": "PTC Coolant Heater",         "subsystem": "thermal", "type": "Actuator",   "criticality": "medium"},
    {"id": "thermal_ecu",        "name": "Thermal Management ECU",     "subsystem": "thermal", "type": "Controller", "criticality": "high"},
    # Powertrain (generality cameo)
    {"id": "turbocharger",       "name": "Turbocharger",               "subsystem": "powertrain", "type": "Actuator",  "criticality": "high"},
    {"id": "fuel_injector",      "name": "Fuel Injector",              "subsystem": "powertrain", "type": "Actuator",  "criticality": "high"},
    {"id": "crank_bearing",      "name": "Crankshaft Main Bearing",    "subsystem": "powertrain", "type": "Structure", "criticality": "high"},
    {"id": "timing_chain",       "name": "Timing Chain",               "subsystem": "powertrain", "type": "Structure", "criticality": "high"},
]

# Directed edges: how a change/failure propagates through the system
COMPONENT_EDGES = [
    {"source": "coolant_pump",   "target": "water_jacket",   "type": "FEEDS"},
    {"source": "coolant_pump",   "target": "radiator",       "type": "FEEDS"},
    {"source": "water_jacket",   "target": "hose_upper",     "type": "FEEDS"},
    {"source": "hose_upper",     "target": "radiator",       "type": "FEEDS"},
    {"source": "radiator",       "target": "hose_lower",     "type": "FEEDS"},
    {"source": "hose_lower",     "target": "coolant_pump",   "type": "FEEDS"},
    {"source": "thermostat",     "target": "radiator",       "type": "REGULATES"},
    {"source": "thermal_ecu",    "target": "thermostat",     "type": "CONTROLS"},
    {"source": "thermal_ecu",    "target": "coolant_pump",   "type": "CONTROLS"},
    {"source": "thermal_ecu",    "target": "cooling_fan",    "type": "CONTROLS"},
    {"source": "thermal_ecu",    "target": "coolant_heater", "type": "CONTROLS"},
    {"source": "ect_sensor",     "target": "thermal_ecu",    "type": "SENSES_FOR"},
    {"source": "cooling_fan",    "target": "radiator",       "type": "COOLS"},
    {"source": "coolant_pump",   "target": "heater_core",    "type": "FEEDS"},
    {"source": "coolant_pump",   "target": "oil_cooler",     "type": "FEEDS"},
    {"source": "coolant_pump",   "target": "egr_cooler",     "type": "FEEDS"},
    {"source": "coolant_pump",   "target": "battery_plate",  "type": "FEEDS"},
    {"source": "expansion_tank", "target": "coolant_pump",   "type": "PRESSURIZES"},
    {"source": "coolant_heater", "target": "battery_plate",  "type": "HEATS"},
    {"source": "water_jacket",   "target": "crank_bearing",  "type": "COOLS"},
    {"source": "oil_cooler",     "target": "turbocharger",   "type": "COOLS"},
    {"source": "water_jacket",   "target": "egr_cooler",     "type": "FEEDS"},
]

NODE_COLORS = {
    "Component":      "#22c55e",
    "Actuator":       "#f97316",
    "HeatExchanger":  "#3b82f6",
    "Sensor":         "#a855f7",
    "Controller":     "#eab308",
    "Valve":          "#ec4899",
    "Conduit":        "#64748b",
    "Reservoir":      "#94a3b8",
    "Structure":      "#0ea5e9",
    "FailureMode":    "#ef4444",
    "FailureRecord":  "#9cdef2",
    "Simulation":     "#14b8a6",
    "DesignChange":   "#22c55e",
}

RISK_COLOR = {"HIGH": "#ef4444", "MEDIUM": "#f59e0b", "LOW": "#22c55e", "UNKNOWN": "#64748b"}

# ---------------------------------------------------------------------------
# Simulation outputs (CFD / FEA / thermal cycle) — design-stage evidence
# ---------------------------------------------------------------------------

SIMULATIONS = [
    {"sim_id": "sim_cfd_012", "component": "coolant_pump", "type": "CFD",
     "scenario": "Impeller speed +15% at 105°C coolant, 1.4 bar",
     "result": "Local static pressure at impeller inlet drops below vapor pressure at >6200 rpm — cavitation onset predicted.",
     "margin": -0.12, "status": "fail"},
    {"sim_id": "sim_cfd_013", "component": "radiator", "type": "CFD",
     "scenario": "40°C ambient, 120 km/h, full AC load",
     "result": "Core outlet temp 96.2°C, 3.8°C margin to derate threshold.",
     "margin": 0.04, "status": "marginal"},
    {"sim_id": "sim_fea_031", "component": "hose_upper", "type": "FEA",
     "scenario": "Pressure cycling 0.4–1.6 bar, 150k cycles, EPDM aged model",
     "result": "Peak strain at clamp interface 8% above endurance limit for aged material.",
     "margin": -0.08, "status": "fail"},
    {"sim_id": "sim_thc_007", "component": "egr_cooler", "type": "ThermalCycle",
     "scenario": "-30°C to 480°C, 3000 cycles",
     "result": "Thermal fatigue cracking of internal fins predicted at ~2400 cycles.",
     "margin": -0.20, "status": "fail"},
    {"sim_id": "sim_cfd_019", "component": "battery_plate", "type": "CFD",
     "scenario": "DC fast charge 150 kW, 35°C ambient",
     "result": "Max cell delta-T 4.8°C, within 5°C target.",
     "margin": 0.04, "status": "marginal"},
    {"sim_id": "sim_fea_044", "component": "water_jacket", "type": "FEA",
     "scenario": "Combustion pressure + thermal gradient, aluminum A380",
     "result": "Stress concentration between cylinders 2-3 at 92% of yield.",
     "margin": 0.08, "status": "marginal"},
    {"sim_id": "sim_thc_011", "component": "thermostat", "type": "ThermalCycle",
     "scenario": "Wax element response 10k open/close cycles",
     "result": "Response lag +1.8s after cycling — within spec.",
     "margin": 0.25, "status": "pass"},
    {"sim_id": "sim_fea_052", "component": "turbocharger", "type": "FEA",
     "scenario": "Turbine wheel 245k rpm overspeed, 950°C",
     "result": "Blade root stress within limits; oil coking risk at bearing housing if oil supply temp >135°C.",
     "margin": 0.10, "status": "marginal"},
]

# ---------------------------------------------------------------------------
# Historical failure + warranty RCA records (the memory seed)
# ---------------------------------------------------------------------------
# The recall pair for the demo: wf_seed_004 / wf_seed_007 are the same
# cavitation failure mode recurring on two platforms — analogous to the
# original Aeon inc_seed_003/004 Gradle pair.

FAILURE_RECORDS = [
    {
        "id": "wf_seed_001", "subsystem": "thermal", "component": "thermostat",
        "failure_mode": "thermostat_stuck_closed",
        "description": "Thermostat stuck closed after cold-climate operation, engine overheat warning at highway speed",
        "symptoms": "ECT rises to 118C within 8 min at load; radiator inlet stays cold; heater output normal",
        "root_cause": "Wax element contamination from silicate gel dropout in coolant blend; gel deposits jam the piston at low ambient temperatures",
        "corrective_action": "Switch to OAT coolant spec, add wax element seal lip; released TSB 21-044",
        "severity": "critical", "platform": "P310 sedan", "claims": 412, "warranty_cost_usd": 386000,
        "miles_at_failure": 28400, "detected_stage": "field",
    },
    {
        "id": "wf_seed_002", "subsystem": "thermal", "component": "radiator",
        "failure_mode": "radiator_tank_crack",
        "description": "Plastic radiator end-tank cracking at inlet neck, slow coolant loss over weeks",
        "symptoms": "Coolant level drop ~200ml/1000km; dried coolant traces at upper tank seam; no overheat until late stage",
        "root_cause": "Glass-fiber nylon end tank creep at inlet neck under sustained 1.5 bar + vibration; wall thickness reduced in cost-down revision",
        "corrective_action": "Restore 2.8mm wall at neck, add rib; revised PA66-GF30 grade with higher creep resistance",
        "severity": "high", "platform": "P310 sedan", "claims": 1240, "warranty_cost_usd": 812000,
        "miles_at_failure": 61200, "detected_stage": "field",
    },
    {
        "id": "wf_seed_003", "subsystem": "thermal", "component": "hose_upper",
        "failure_mode": "hose_clamp_seepage",
        "description": "Upper radiator hose seepage at spring clamp after thermal cycling",
        "symptoms": "Coolant smell after highway runs; crusty residue at clamp; pressure test passes when cold",
        "root_cause": "EPDM compression set combined with undersized clamp load window; joint loses seal force below -15C",
        "corrective_action": "Constant-tension clamp + hose ID tolerance tightened; supplier PPAP re-run",
        "severity": "medium", "platform": "P290 SUV", "claims": 890, "warranty_cost_usd": 214000,
        "miles_at_failure": 44100, "detected_stage": "field",
    },
    {
        "id": "wf_seed_004", "subsystem": "thermal", "component": "coolant_pump",
        "failure_mode": "pump_cavitation_erosion",
        "description": "Electric coolant pump impeller cavitation erosion causing flow loss and intermittent overheat",
        "symptoms": "Flow rate degrades 30% over 20k km; pump whine above 5500 rpm equivalent; ECT oscillation +/-6C at high load",
        "root_cause": "Impeller inlet pressure falls below vapor pressure at high speed commands with hot coolant; NPSH margin erased by increased speed map in software update",
        "corrective_action": "Cap pump speed at 5800 rpm above 100C coolant; raise system precharge to 1.6 bar; impeller geometry revised",
        "severity": "critical", "platform": "P310 sedan", "claims": 233, "warranty_cost_usd": 291000,
        "miles_at_failure": 33800, "detected_stage": "field",
    },
    {
        "id": "wf_seed_005", "subsystem": "thermal", "component": "egr_cooler",
        "failure_mode": "egr_cooler_thermal_fatigue",
        "description": "EGR cooler internal fin cracking from thermal fatigue, coolant ingestion into intake",
        "symptoms": "White exhaust smoke on cold start; coolant loss with no external leak; combustion gas traces in expansion tank",
        "root_cause": "Stainless fin-to-shell brazed joints crack under repeated -30C to 480C cycling; design validated only to 2000 cycles vs 3000 field-equivalent",
        "corrective_action": "Floating-core design decouples fin thermal expansion; validation spec raised to 4000 cycles",
        "severity": "critical", "platform": "P290 SUV diesel", "claims": 156, "warranty_cost_usd": 468000,
        "miles_at_failure": 72600, "detected_stage": "field",
    },
    {
        "id": "wf_seed_006", "subsystem": "thermal", "component": "ect_sensor",
        "failure_mode": "sensor_drift_high",
        "description": "ECT sensor drifts high with age, causing premature fan engagement and false overheat warnings",
        "symptoms": "Fan runs continuously; dash overheat warning while actual coolant 92C; drift +8C at 60k km",
        "root_cause": "NTC element epoxy encapsulation absorbs coolant glycol over time, shifting resistance curve",
        "corrective_action": "Glass-sealed NTC element; added rationality diagnostic comparing ECT vs oil temp model",
        "severity": "medium", "platform": "P310 sedan", "claims": 2100, "warranty_cost_usd": 189000,
        "miles_at_failure": 58900, "detected_stage": "field",
    },
    {
        "id": "wf_seed_007", "subsystem": "thermal", "component": "coolant_pump",
        "failure_mode": "pump_cavitation_erosion",
        "description": "Coolant pump cavitation recurrence on P290 SUV after flow-increase calibration, same mode as P310",
        "symptoms": "Identical signature to P310 campaign: flow degradation, pump whine, ECT oscillation at load",
        "root_cause": "Flow-increase calibration ported from P310 without re-checking NPSH margin; P290 has longer suction hose run = lower inlet pressure",
        "corrective_action": "Platform-specific pump speed maps gated by suction-side pressure model; DFMEA updated to flag any pump speed map change",
        "severity": "critical", "platform": "P290 SUV", "claims": 187, "warranty_cost_usd": 238000,
        "miles_at_failure": 29500, "detected_stage": "field",
    },
    {
        "id": "wf_seed_008", "subsystem": "thermal", "component": "battery_plate",
        "failure_mode": "cold_plate_delamination",
        "description": "EV battery cooling plate channel delamination causing cell temperature spread during fast charge",
        "symptoms": "Cell delta-T grows from 3C to 9C during 150kW charge; charge derate triggered; no coolant leak",
        "root_cause": "Brazing voids in roll-bonded plate channels expand under pressure cycling, creating flow dead zones",
        "corrective_action": "100% helium leak + flow distribution EOL test; braze process window tightened",
        "severity": "high", "platform": "E120 EV crossover", "claims": 67, "warranty_cost_usd": 402000,
        "miles_at_failure": 21000, "detected_stage": "field",
    },
    {
        "id": "wf_seed_009", "subsystem": "thermal", "component": "heater_core",
        "failure_mode": "heater_core_clogging",
        "description": "Heater core progressive clogging causing weak cabin heat, traced to coolant mixing",
        "symptoms": "Cabin heat weak below 0C ambient; heater core inlet/outlet delta-T under 4C; brown sediment in coolant",
        "root_cause": "Dealer top-offs mixed silicate and OAT coolants — precipitate accumulates in narrow heater core tubes first",
        "corrective_action": "Colored cap + label standardization; service tool VIN-locks coolant spec; flush procedure TSB",
        "severity": "low", "platform": "P310 sedan", "claims": 3400, "warranty_cost_usd": 246000,
        "miles_at_failure": 49700, "detected_stage": "field",
    },
    {
        "id": "wf_seed_010", "subsystem": "thermal", "component": "cooling_fan",
        "failure_mode": "fan_controller_overheat",
        "description": "PWM fan controller MOSFET failure in stop-and-go traffic during heat waves",
        "symptoms": "Fan stops at max load; controller heatsink discolored; overheat only in >38C ambient traffic",
        "root_cause": "Controller mounted in radiator exit airflow — receives pre-heated air exactly when duty is highest; junction temp exceeds rating",
        "corrective_action": "Relocate controller to fan shroud edge with dedicated airflow path; derate curve added",
        "severity": "high", "platform": "P290 SUV", "claims": 540, "warranty_cost_usd": 297000,
        "miles_at_failure": 38200, "detected_stage": "field",
    },
    {
        "id": "wf_seed_011", "subsystem": "thermal", "component": "water_jacket",
        "failure_mode": "jacket_corrosion_pitting",
        "description": "Water jacket aluminum pitting corrosion near cylinder 3, long-term coolant degradation",
        "symptoms": "Coolant pH below 7 at 80k km; aluminum particles in coolant analysis; localized pitting on teardown",
        "root_cause": "Extended drain interval (10yr claim) exceeds inhibitor depletion life in hot-climate duty cycles; galvanic couple with cast iron liner accelerates pitting",
        "corrective_action": "Drain interval revised by climate zone; inhibitor package upgraded; liner interface coating added",
        "severity": "medium", "platform": "P310 sedan", "claims": 89, "warranty_cost_usd": 356000,
        "miles_at_failure": 81300, "detected_stage": "field",
    },
    {
        "id": "wf_seed_012", "subsystem": "thermal", "component": "expansion_tank",
        "failure_mode": "tank_cap_pressure_loss",
        "description": "Expansion tank cap loses pressure retention, lowering boil point and causing after-run boil-over",
        "symptoms": "Gurgling after hot shutdown; coolant overflow traces; cap holds only 0.9 bar vs 1.4 spec",
        "root_cause": "Cap spring relaxation at sustained 110C+ under-hood soak; supplier changed spring steel grade without notification",
        "corrective_action": "Spring material spec locked in drawing with CQI-9 audit; hot-soak validation added to cap PV testing",
        "severity": "medium", "platform": "E120 EV crossover", "claims": 720, "warranty_cost_usd": 96000,
        "miles_at_failure": 52400, "detected_stage": "field",
    },
    {
        "id": "wf_seed_013", "subsystem": "thermal", "component": "thermal_ecu",
        "failure_mode": "control_oscillation",
        "description": "Thermal ECU control oscillation hunts thermostat and pump between states, accelerating actuator wear",
        "symptoms": "Thermostat duty cycles 4x expected rate; pump speed oscillates +/-800 rpm at steady cruise; no fault codes",
        "root_cause": "PI gains tuned on P310 plant model reused on E120 which has different coolant volume and heater dynamics — control loop marginally stable",
        "corrective_action": "Platform-specific gain sets; stability margin check added to calibration release gate",
        "severity": "medium", "platform": "E120 EV crossover", "claims": 44, "warranty_cost_usd": 71000,
        "miles_at_failure": 18700, "detected_stage": "test_fleet",
    },
    # Powertrain cameo records
    {
        "id": "wf_seed_014", "subsystem": "powertrain", "component": "turbocharger",
        "failure_mode": "turbo_oil_coking",
        "description": "Turbocharger bearing oil coking after hot shutdown, progressive bearing failure",
        "symptoms": "Turbo whine on cold start; oil supply line internal varnish; shaft play at 40k km",
        "root_cause": "No after-run oil circulation — heat soak-back cokes oil in bearing housing after high-load shutdowns; oil cooler undersized for track duty",
        "corrective_action": "Electric after-run oil pump 90s post-shutdown; oil cooler capacity +20%",
        "severity": "high", "platform": "P310 sedan turbo", "claims": 138, "warranty_cost_usd": 524000,
        "miles_at_failure": 41900, "detected_stage": "field",
    },
    {
        "id": "wf_seed_015", "subsystem": "powertrain", "component": "fuel_injector",
        "failure_mode": "injector_deposit_drift",
        "description": "GDI injector nozzle deposits shift spray pattern, misfire at cold idle",
        "symptoms": "Cold idle roughness; long-term fuel trim +8% cyl 2; injector flow test 6% low",
        "root_cause": "Injector tip temperature exceeds deposit formation threshold in hot-soak conditions; tip protrusion increased in head redesign for flow",
        "corrective_action": "Tip protrusion reverted; deposit-resistant coating; detergent additive spec mandated",
        "severity": "medium", "platform": "P290 SUV", "claims": 960, "warranty_cost_usd": 384000,
        "miles_at_failure": 36700, "detected_stage": "field",
    },
    {
        "id": "wf_seed_016", "subsystem": "powertrain", "component": "timing_chain",
        "failure_mode": "chain_elongation",
        "description": "Timing chain elongation beyond tensioner range, correlation code and rattle",
        "symptoms": "Cold start rattle 2s; cam/crank correlation code; chain elongation 0.7% at 55k km",
        "root_cause": "Pin/bushing wear accelerated by low-viscosity 0W-16 oil adopted for fuel economy without chain re-validation",
        "corrective_action": "Chain pin coating upgraded (CrN); oil spec change gated on chain wear rig test",
        "severity": "high", "platform": "P310 sedan", "claims": 410, "warranty_cost_usd": 697000,
        "miles_at_failure": 57800, "detected_stage": "field",
    },
]


def get_component(component_id: str) -> dict | None:
    for c in COMPONENTS:
        if c["id"] == component_id:
            return c
    return None


def downstream_of(component_id: str, max_hops: int = 2) -> list[dict]:
    """BFS over COMPONENT_EDGES: what does a change to this component reach?"""
    frontier = {component_id}
    seen = {component_id}
    hops: list[dict] = []
    for depth in range(1, max_hops + 1):
        next_frontier: set[str] = set()
        for e in COMPONENT_EDGES:
            if e["source"] in frontier and e["target"] not in seen:
                hops.append({**e, "depth": depth})
                next_frontier.add(e["target"])
                seen.add(e["target"])
        frontier = next_frontier
        if not frontier:
            break
    return hops


def records_for_component(component_id: str) -> list[dict]:
    return [r for r in FAILURE_RECORDS if r["component"] == component_id]


def simulations_for_component(component_id: str) -> list[dict]:
    return [s for s in SIMULATIONS if s["component"] == component_id]
