#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import random
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RNG = random.Random(4317)


def write_csv(name: str, rows: list[dict[str, object]]) -> None:
    path = ROOT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    config = {
        "planning_horizon_min": 1260,
        "time_bucket_min": 15,
        "min_transfer_min": {
            "BOF:LF": 9,
            "BOF:CAS": 8,
            "LF:RH": 7,
            "CAS:LF": 7,
            "LF:CC": 11,
            "RH:CC": 13,
        },
        "max_wait_to_cast_min": 185,
        "ladle_cleanout_min": 22,
        "caster_break_penalty_per_min": 36.0,
        "tardiness_penalty_per_priority_min": 18.0,
        "temperature_loss_penalty_per_c": 7.5,
        "oxygen_shortage_penalty_per_tonne": 95.0,
        "oxygen_vent_penalty_per_tonne": 18.0,
        "cutback_penalty": 420.0,
        "electricity_cost_scale": 0.42,
        "scenario_risk_weight_scale": 1.0,
        "max_hot_idle_before_preheat_min": 120,
        "base_ladle_preheat_min": 7,
        "extra_preheat_per_idle_min": 0.055,
        "ladle_preheat_penalty_per_min": 11.0,
    }
    (ROOT / "config.json").write_text(json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    stages = [
        {"route_id": "LF_ONLY", "step_no": 1, "stage": "BOF", "base_duration_min": 38, "oxygen_tonnes_per_min": 2.62, "mw_load": 9.2},
        {"route_id": "LF_ONLY", "step_no": 2, "stage": "LF", "base_duration_min": 34, "oxygen_tonnes_per_min": 0.08, "mw_load": 7.1},
        {"route_id": "LF_ONLY", "step_no": 3, "stage": "CC", "base_duration_min": 31, "oxygen_tonnes_per_min": 0.0, "mw_load": 5.2},
        {"route_id": "RH_DEGAS", "step_no": 1, "stage": "BOF", "base_duration_min": 41, "oxygen_tonnes_per_min": 2.74, "mw_load": 9.7},
        {"route_id": "RH_DEGAS", "step_no": 2, "stage": "LF", "base_duration_min": 31, "oxygen_tonnes_per_min": 0.08, "mw_load": 7.3},
        {"route_id": "RH_DEGAS", "step_no": 3, "stage": "RH", "base_duration_min": 27, "oxygen_tonnes_per_min": 0.42, "mw_load": 6.4},
        {"route_id": "RH_DEGAS", "step_no": 4, "stage": "CC", "base_duration_min": 33, "oxygen_tonnes_per_min": 0.0, "mw_load": 5.4},
        {"route_id": "CAS_TRIM", "step_no": 1, "stage": "BOF", "base_duration_min": 37, "oxygen_tonnes_per_min": 2.49, "mw_load": 9.0},
        {"route_id": "CAS_TRIM", "step_no": 2, "stage": "CAS", "base_duration_min": 22, "oxygen_tonnes_per_min": 0.14, "mw_load": 4.8},
        {"route_id": "CAS_TRIM", "step_no": 3, "stage": "LF", "base_duration_min": 28, "oxygen_tonnes_per_min": 0.07, "mw_load": 6.8},
        {"route_id": "CAS_TRIM", "step_no": 4, "stage": "CC", "base_duration_min": 30, "oxygen_tonnes_per_min": 0.0, "mw_load": 5.0},
    ]
    write_csv("route_steps.csv", stages)

    machines = [
        {"machine_id": "BOF_A", "stage": "BOF", "min_width_mm": 900, "max_width_mm": 1900, "eligible_families": "IF|HSLA|API|ELECT", "ready_min": 0},
        {"machine_id": "BOF_B", "stage": "BOF", "min_width_mm": 900, "max_width_mm": 2050, "eligible_families": "HSLA|API|BEARING|ELECT", "ready_min": 18},
        {"machine_id": "BOF_C", "stage": "BOF", "min_width_mm": 850, "max_width_mm": 1750, "eligible_families": "IF|HSLA|BEARING", "ready_min": 35},
        {"machine_id": "LF_1", "stage": "LF", "min_width_mm": 850, "max_width_mm": 2050, "eligible_families": "IF|HSLA|API|BEARING|ELECT", "ready_min": 0},
        {"machine_id": "LF_2", "stage": "LF", "min_width_mm": 850, "max_width_mm": 2050, "eligible_families": "IF|HSLA|API|BEARING|ELECT", "ready_min": 26},
        {"machine_id": "RH_1", "stage": "RH", "min_width_mm": 900, "max_width_mm": 2050, "eligible_families": "API|BEARING|ELECT", "ready_min": 0},
        {"machine_id": "RH_2", "stage": "RH", "min_width_mm": 900, "max_width_mm": 1850, "eligible_families": "API|ELECT", "ready_min": 74},
        {"machine_id": "CAS_1", "stage": "CAS", "min_width_mm": 850, "max_width_mm": 1750, "eligible_families": "IF|HSLA", "ready_min": 0},
        {"machine_id": "CC_1", "stage": "CC", "min_width_mm": 900, "max_width_mm": 1850, "eligible_families": "IF|HSLA|API|ELECT", "ready_min": 90},
        {"machine_id": "CC_2", "stage": "CC", "min_width_mm": 1000, "max_width_mm": 2050, "eligible_families": "HSLA|API|BEARING|ELECT", "ready_min": 110},
    ]
    write_csv("machines.csv", machines)

    transition_rows: list[dict[str, object]] = []
    families = ["IF", "HSLA", "API", "BEARING", "ELECT"]
    for stage in ["BOF", "LF", "RH", "CAS", "CC"]:
        for a in families:
            for b in families:
                setup = 2 if a == b else 6
                if stage == "CC":
                    setup = 3 if a == b else 14
                    if {a, b} == {"API", "BEARING"}:
                        setup = 22
                if stage in {"RH", "CAS"} and a != b:
                    setup += 4
                transition_rows.append({"stage": stage, "from_family": a, "to_family": b, "setup_min": setup})
    write_csv("transition_rules.csv", transition_rows)

    cast_specs = [
        ("CAST_A1", "CC_1", "IF", 1180, 6, 210, 590),
        ("CAST_A2", "CC_1", "HSLA", 1420, 6, 390, 790),
        ("CAST_A3", "CC_1", "ELECT", 1320, 6, 565, 985),
        ("CAST_A4", "CC_1", "API", 1680, 6, 760, 1210),
        ("CAST_B1", "CC_2", "BEARING", 1540, 6, 230, 640),
        ("CAST_B2", "CC_2", "HSLA", 1470, 6, 420, 850),
        ("CAST_B3", "CC_2", "ELECT", 1380, 6, 615, 1030),
        ("CAST_B4", "CC_2", "API", 1880, 6, 805, 1245),
    ]
    casts = []
    heats = []
    grade_suffix = {"IF": "D", "HSLA": "Q", "API": "X", "BEARING": "B", "ELECT": "E"}
    customer_pool = ["auto_outer", "bridge_plate", "line_pipe", "bearing_ring", "motor_lam"]
    heat_index = 1
    for cast_id, caster, family, base_width, count, start_lo, start_hi in cast_specs:
        casts.append({
            "cast_id": cast_id,
            "caster_id": caster,
            "primary_family": family,
            "target_start_min": start_lo,
            "latest_start_min": start_hi + 840,
            "target_gap_min": 4,
            "max_gap_min": 44 if family != "BEARING" else 38,
            "tundish_family": f"TND_{family[:3]}",
        })
        for seq in range(1, count + 1):
            width = base_width + RNG.choice([-35, -20, -5, 0, 18, 32])
            weight = round(RNG.uniform(92.5, 116.8), 1)
            if family in {"API", "BEARING", "ELECT"}:
                route = "RH_DEGAS"
            elif seq in {2, 5}:
                route = "CAS_TRIM"
            else:
                route = "LF_ONLY"
            release = max(0, start_lo - RNG.randint(165, 260) + 17 * seq)
            due = start_lo + 230 + RNG.randint(-32, 68) + 14 * seq
            heats.append({
                "heat_id": f"H{heat_index:03d}",
                "cast_id": cast_id,
                "cast_sequence": seq,
                "caster_id": caster,
                "grade_family": family,
                "steel_grade": f"{family}-{grade_suffix[family]}{RNG.randint(24, 82)}",
                "width_mm": width,
                "weight_tonnes": weight,
                "route_id": route,
                "release_min": release,
                "due_min": due,
                "priority": RNG.choice([2, 3, 3, 4, 5]),
                "temp_drop_c_per_min": round(RNG.uniform(0.54, 0.78), 3),
                "min_superheat_c": RNG.choice([18, 20, 22, 24, 27]),
                "ladle_family": "clean" if family in {"IF", "ELECT"} else ("alloy" if family in {"API", "BEARING"} else "standard"),
                "customer": RNG.choice(customer_pool),
            })
            heat_index += 1
    write_csv("casts.csv", casts)
    write_csv("heats.csv", heats)

    ladles = []
    families_for_ladles = ["standard"] * 10 + ["clean"] * 9 + ["alloy"] * 11
    for idx, family in enumerate(families_for_ladles, start=1):
        ladles.append({
            "ladle_id": f"L{idx:02d}",
            "ladle_family": family,
            "capacity_tonnes": 123 if family != "clean" else 118,
            "ready_min": RNG.choice([0, 0, 20, 45, 70]),
            "cleanout_min": 24 if family == "alloy" else 20,
            "maintenance_start_min": 560 + 11 * idx if idx in {6, 13, 19} else "",
            "maintenance_end_min": 625 + 11 * idx if idx in {6, 13, 19} else "",
        })
    write_csv("ladles.csv", ladles)

    compatibility = []
    for ladle_family in ["standard", "clean", "alloy"]:
        for grade in families:
            allowed = int(
                (ladle_family == "standard" and grade in {"HSLA", "IF"})
                or (ladle_family == "clean" and grade in {"IF", "ELECT", "HSLA"})
                or (ladle_family == "alloy" and grade in {"API", "BEARING", "HSLA"})
            )
            compatibility.append({"ladle_family": ladle_family, "grade_family": grade, "allowed": allowed})
    write_csv("ladle_grade_compatibility.csv", compatibility)

    scenarios = [
        {"scenario_id": "BASE", "description": "published nominal plant day", "weight": 0.46, "start_offset_min": 0},
        {"scenario_id": "BOF_SLOW", "description": "converter endpoint corrections slow BOF work", "weight": 0.19, "start_offset_min": 0},
        {"scenario_id": "RH_OUTAGE", "description": "one vacuum station has a delayed restart", "weight": 0.18, "start_offset_min": 0},
        {"scenario_id": "OXYGEN_TIGHT", "description": "ASU output is tighter during the midday production wave", "weight": 0.17, "start_offset_min": 0},
    ]
    write_csv("scenarios.csv", scenarios)
    stage_mult = []
    for scenario in scenarios:
        sid = scenario["scenario_id"]
        for stage in ["BOF", "LF", "RH", "CAS", "CC"]:
            mult = 1.0
            oxy_mult = 1.0
            if sid == "BOF_SLOW" and stage == "BOF":
                mult = 1.14
                oxy_mult = 1.04
            if sid == "RH_OUTAGE" and stage == "RH":
                mult = 1.18
                oxy_mult = 1.0
            if sid == "OXYGEN_TIGHT" and stage in {"BOF", "RH"}:
                oxy_mult = 1.06
            stage_mult.append({"scenario_id": sid, "stage": stage, "duration_multiplier": mult, "oxygen_multiplier": oxy_mult})
    write_csv("scenario_stage_multipliers.csv", stage_mult)
    heat_delays = []
    for heat in heats:
        seq = int(heat["cast_sequence"])
        family = str(heat["grade_family"])
        for sid in ["BASE", "BOF_SLOW", "RH_OUTAGE", "OXYGEN_TIGHT"]:
            delay = 0
            if sid == "BOF_SLOW" and seq in {2, 3, 5}:
                delay = RNG.choice([8, 11, 14])
            if sid == "RH_OUTAGE" and family in {"API", "BEARING", "ELECT"} and seq in {1, 4, 6}:
                delay = RNG.choice([10, 16, 21])
            if sid == "OXYGEN_TIGHT" and heat["caster_id"] == "CC_2" and seq in {3, 4}:
                delay = RNG.choice([6, 9])
            heat_delays.append({"scenario_id": sid, "heat_id": heat["heat_id"], "release_delay_min": delay})
    write_csv("scenario_heat_delays.csv", heat_delays)

    slots = []
    secondary_slots = []
    for slot in range(config["planning_horizon_min"] // config["time_bucket_min"]):
        start = slot * config["time_bucket_min"]
        hour = start / 60
        supply = 84.0 + 8.5 * (1 if hour < 4 or hour > 15 else 0) - (10.5 if 8.5 <= hour <= 12.5 else 0)
        price = 68 + (32 if 9 <= hour <= 13 else 0) + (19 if 18 <= hour <= 21 else 0) + RNG.uniform(-3.5, 4.0)
        crane_cap = 38 if 7 <= hour <= 15 else 44
        if 10 <= hour <= 11.5:
            crane_cap = 31
        slots.append({
            "slot_id": f"S{slot:03d}",
            "start_min": start,
            "end_min": start + config["time_bucket_min"],
            "oxygen_supply_tonnes": round(supply, 1),
            "oxygen_supply_tonnes_OXYGEN_TIGHT": round(supply - (8.0 if 420 <= start <= 780 else 3.0), 1),
            "max_crane_minutes": crane_cap,
            "electricity_price_per_mwh": round(price, 2),
        })
        secondary_slots.append({
            "slot_id": f"S{slot:03d}",
            "start_min": start,
            "end_min": start + config["time_bucket_min"],
            "max_alloy_crew_minutes": 36 if not (510 <= start <= 660) else 29,
            "max_lab_minutes": 30 if not (690 <= start <= 810) else 24,
            "max_ladle_preheat_minutes": 92 if not (360 <= start <= 540) else 72,
        })
    write_csv("oxygen_energy_slots.csv", slots)
    write_csv("secondary_resource_slots.csv", secondary_slots)

    crane = []
    for stage, minutes in [("LF", 8), ("CAS", 7), ("RH", 7), ("CC", 10)]:
        crane.append({"stage": stage, "crane_minutes": minutes})
    write_csv("crane_requirements.csv", crane)

    secondary_req = []
    for stage in ["LF", "CAS", "RH", "CC"]:
        for family in families:
            alloy = 0
            lab = 0
            if stage == "LF":
                alloy = {"IF": 7, "HSLA": 10, "API": 13, "BEARING": 14, "ELECT": 11}[family]
                lab = {"IF": 4, "HSLA": 5, "API": 7, "BEARING": 8, "ELECT": 6}[family]
            if stage == "CAS":
                alloy = {"IF": 8, "HSLA": 12, "API": 0, "BEARING": 0, "ELECT": 0}[family]
                lab = {"IF": 5, "HSLA": 6, "API": 0, "BEARING": 0, "ELECT": 0}[family]
            if stage == "RH":
                alloy = {"IF": 0, "HSLA": 0, "API": 8, "BEARING": 9, "ELECT": 7}[family]
                lab = {"IF": 0, "HSLA": 0, "API": 12, "BEARING": 13, "ELECT": 11}[family]
            if stage == "CC":
                lab = {"IF": 3, "HSLA": 4, "API": 6, "BEARING": 6, "ELECT": 5}[family]
            secondary_req.append({"stage": stage, "grade_family": family, "alloy_crew_minutes": alloy, "lab_minutes": lab})
    write_csv("secondary_resource_requirements.csv", secondary_req)

    template_cols = ["row_type", "scenario_id", "heat_id", "stage", "machine_id", "start_min", "ladle_id", "cast_id", "caster_id", "oxygen_mode", "notes"]
    with (ROOT.parent / "submissions" / "solution_template.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(template_cols)

    provenance = {
        "title": "Steelmaking-continuous casting rescheduling with ladle dispatch and oxygen-energy coupling",
        "snapshot_date": "2026-05-19",
        "paper_anchors": [
            {
                "title": "Two-stage distributionally robust integrated scheduling of oxygen distribution and steelmaking-continuous casting in steel enterprises",
                "year": 2023,
                "venue": "Applied Energy",
                "doi": "10.1016/j.apenergy.2023.121788",
                "retained_structure": "SCC scheduling connected to oxygen demand and uncertain disruptions.",
            },
            {
                "title": "Energy-efficient steelmaking-continuous casting scheduling problem with temperature constraints and its solution using a multi-objective hybrid genetic algorithm with local search",
                "year": 2020,
                "venue": "Applied Soft Computing",
                "doi": "10.1016/j.asoc.2020.106554",
                "retained_structure": "Temperature-loss-aware SCC schedule with due-date and energy objectives.",
            },
            {
                "title": "An Efficient Augmented Lagrange Multiplier Method for Steelmaking and Continuous Casting Production Scheduling",
                "year": 2021,
                "venue": "Chemical Engineering Research and Design",
                "doi": "10.1016/j.cherd.2021.01.035",
                "retained_structure": "multi-route SCC charges through shared production stages.",
            },
        ],
        "data_policy": "Synthetic but business-shaped medium-large instance: 48 heats, 8 casts, 4 scenarios, 10 machines, 30 ladles, 84 energy/oxygen buckets, secondary crew/lab buckets, ladle preheat buckets, and non-round operational timings and resource values.",
        "anonymization": "No plant names, customer identities, or proprietary measurements are used.",
    }
    (ROOT / "source" / "provenance.json").write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
