#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import random
from pathlib import Path


TASK = "sterile_processing_robust_schedule"
HERE = Path(__file__).resolve().parent
DATA_DIR = HERE.parent
RNG = random.Random(42017)


def write_csv(name: str, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError(f"no rows for {name}")
    path = DATA_DIR / name
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def jitter(value: float, spread: float, step: float = 0.1) -> float:
    raw = value * (1.0 + RNG.uniform(-spread, spread))
    return round(round(raw / step) * step, 2)


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    config = {
        "planning_day": "2026-03-17",
        "time_zero": "06:00",
        "nominal_end_min": 720,
        "max_room_overtime_min": 105,
        "max_spd_overtime_min": 360,
        "max_open_case_delay_min": 210,
        "case_start_granularity_min": 5,
        "room_idle_weight": 1.7,
        "room_overtime_weight": 73.0,
        "spd_overtime_weight": 44.0,
        "emergency_cycle_penalty": 1180.0,
        "implant_emergency_penalty": 5200.0,
        "loaner_checkin_penalty": 39.0,
        "late_tray_penalty": 9000.0,
        "scenario_tail_weight": 0.42,
        "unserved_case_penalty_floor": 14000.0,
        "robot_collision_penalty_weight": 280.0,
        "cart_missing_penalty": 13000.0,
        "cart_early_dwell_penalty_per_tray_min": 3.6,
    }
    (DATA_DIR / "config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")

    rooms = [
        {"room_id": "OR1", "service_line": "ortho", "open_min": 35, "close_min": 660, "turnover_buffer_min": 23, "robot_ready": 0, "implant_storage": 1},
        {"room_id": "OR2", "service_line": "ortho", "open_min": 45, "close_min": 675, "turnover_buffer_min": 24, "robot_ready": 0, "implant_storage": 1},
        {"room_id": "OR3", "service_line": "robotics", "open_min": 30, "close_min": 665, "turnover_buffer_min": 28, "robot_ready": 1, "implant_storage": 1},
        {"room_id": "OR4", "service_line": "general", "open_min": 50, "close_min": 650, "turnover_buffer_min": 20, "robot_ready": 0, "implant_storage": 0},
        {"room_id": "OR5", "service_line": "cardiac", "open_min": 40, "close_min": 675, "turnover_buffer_min": 30, "robot_ready": 0, "implant_storage": 1},
        {"room_id": "OR6", "service_line": "neuro", "open_min": 55, "close_min": 655, "turnover_buffer_min": 27, "robot_ready": 0, "implant_storage": 1},
        {"room_id": "OR7", "service_line": "flex", "open_min": 70, "close_min": 630, "turnover_buffer_min": 21, "robot_ready": 1, "implant_storage": 0},
    ]
    write_csv("rooms.csv", rooms)

    route_rows = []
    route_profiles = {
        "OR1": ("R_NORTH_1", "E_NORTH", 7.4, 10.6, 9.0, 22, 104, 0, 1, 7.4),
        "OR2": ("R_NORTH_2", "E_NORTH", 8.2, 11.1, 9.5, 23, 112, 0, 1, 7.9),
        "OR3": ("R_CORE_ROBOT", "E_CORE", 6.8, 13.4, 12.0, 28, 118, 1, 1, 9.6),
        "OR4": ("R_CORE_GEN", "E_CORE", 5.9, 8.7, 7.5, 18, 86, 0, 0, 6.3),
        "OR5": ("R_SOUTH_CARD", "E_SOUTH", 11.6, 13.8, 12.5, 29, 126, 0, 1, 10.7),
        "OR6": ("R_SOUTH_NEURO", "E_SOUTH", 12.4, 14.6, 13.5, 31, 132, 0, 1, 11.4),
        "OR7": ("R_CORE_FLEX", "E_CORE", 7.7, 10.2, 8.5, 21, 96, 1, 0, 7.1),
    }
    for room in rooms:
        (
            route_id,
            elevator_id,
            travel_min,
            load_min,
            settle_min,
            min_buffer,
            max_lead,
            robot_cart,
            implant_approved,
            handling_cost,
        ) = route_profiles[room["room_id"]]
        route_rows.append(
            {
                "route_id": route_id,
                "room_id": room["room_id"],
                "elevator_id": elevator_id,
                "travel_minutes": jitter(travel_min, 0.06, 0.1),
                "cart_load_minutes": jitter(load_min, 0.05, 0.1),
                "room_settle_minutes": jitter(settle_min, 0.08, 0.1),
                "min_room_setup_buffer_min": min_buffer + RNG.choice([-2, -1, 0, 1]),
                "max_staging_lead_min": max_lead + RNG.choice([-5, 0, 4, 7]),
                "max_tray_sets_per_cart": RNG.choice([5, 6, 7, 8]),
                "robot_cart_approved": robot_cart,
                "implant_approved": implant_approved,
                "handling_cost_per_tray": jitter(handling_cost, 0.13, 0.01),
            }
        )
    write_csv("cart_delivery_routes.csv", route_rows)

    specialty_rules = [
        {"specialty": "ortho", "allowed_service_lines": "ortho,flex", "assembly_skill_group": "bone", "requires_bi_indicator": 1, "max_emergency_cases": 1, "case_mix_weight": 1.18},
        {"specialty": "robotics", "allowed_service_lines": "robotics,flex", "assembly_skill_group": "robot", "requires_bi_indicator": 0, "max_emergency_cases": 1, "case_mix_weight": 1.25},
        {"specialty": "general", "allowed_service_lines": "general,flex", "assembly_skill_group": "general", "requires_bi_indicator": 0, "max_emergency_cases": 2, "case_mix_weight": 0.92},
        {"specialty": "cardiac", "allowed_service_lines": "cardiac", "assembly_skill_group": "cardiac", "requires_bi_indicator": 1, "max_emergency_cases": 0, "case_mix_weight": 1.34},
        {"specialty": "neuro", "allowed_service_lines": "neuro,flex", "assembly_skill_group": "neuro", "requires_bi_indicator": 1, "max_emergency_cases": 0, "case_mix_weight": 1.29},
    ]
    write_csv("specialty_rules.csv", specialty_rules)

    tray_specs = [
        ("ORTHO_CORE", "ortho", 9, 5, 2, 13.7, 21, 33, "steam", 34, 16, 1, 1, 1, 0, 1.6),
        ("ORTHO_POWER", "ortho", 5, 3, 1, 11.9, 25, 42, "steam", 40, 18, 1, 1, 1, 0, 2.1),
        ("JOINT_IMPLANT", "ortho", 4, 2, 0, 15.1, 29, 50, "steam", 62, 24, 1, 0, 1, 0, 2.4),
        ("ROBOT_ARM", "robotics", 4, 2, 1, 10.4, 24, 44, "low_temp", 30, 18, 1, 1, 0, 1, 3.2),
        ("ROBOT_CAMERA", "robotics", 5, 3, 1, 7.6, 18, 37, "low_temp", 24, 14, 1, 1, 0, 1, 2.7),
        ("LAP_CORE", "general", 10, 6, 2, 8.8, 17, 28, "steam", 20, 11, 1, 1, 0, 1, 1.4),
        ("ENDO_TOWER", "general", 6, 4, 1, 6.2, 19, 30, "low_temp", 25, 15, 1, 1, 0, 1, 1.8),
        ("OPEN_GENERAL", "general", 12, 7, 2, 9.7, 18, 31, "steam", 22, 11, 1, 1, 0, 0, 1.3),
        ("CARDIAC_CORE", "cardiac", 5, 3, 1, 12.6, 27, 49, "steam", 52, 19, 1, 0, 1, 0, 2.6),
        ("VASCULAR_MICRO", "cardiac", 4, 2, 1, 5.9, 20, 42, "low_temp", 36, 16, 1, 0, 1, 1, 2.9),
        ("NEURO_CRANI", "neuro", 5, 3, 1, 9.1, 24, 48, "steam", 45, 17, 1, 0, 1, 0, 2.3),
        ("NEURO_MICRO", "neuro", 4, 2, 1, 5.3, 20, 43, "low_temp", 39, 16, 1, 0, 1, 1, 2.8),
        ("MINOR_BASIC", "general", 14, 9, 3, 4.4, 14, 18, "steam", 12, 8, 1, 1, 0, 1, 0.9),
        ("ANESTH_AIRWAY", "general", 8, 5, 2, 3.2, 12, 14, "low_temp", 10, 7, 1, 1, 0, 1, 0.7),
        ("TRAUMA_ADDON", "ortho", 5, 2, 2, 10.8, 22, 38, "steam", 31, 13, 1, 1, 0, 0, 2.0),
        ("SPINE_NAV", "neuro", 3, 2, 0, 13.8, 28, 54, "low_temp", 58, 22, 1, 0, 1, 1, 3.1),
        ("HEAVY_RETRACTOR", "general", 6, 3, 2, 16.4, 26, 40, "steam", 36, 16, 1, 1, 0, 0, 2.2),
        ("LOANER_REVISION", "ortho", 2, 1, 0, 17.2, 32, 61, "steam", 66, 25, 1, 0, 1, 0, 3.5),
    ]
    trays = []
    for spec in tray_specs:
        (
            tray_type,
            specialty,
            owned,
            sterile,
            dirty,
            weight,
            wash,
            assembly,
            cycle_type,
            dry,
            inspect,
            loaner,
            emergency,
            implant,
            robot,
            collision,
        ) = spec
        trays.append(
            {
                "tray_type": tray_type,
                "specialty": specialty,
                "owned_sets": owned,
                "initial_sterile_sets": sterile,
                "initial_dirty_sets": dirty,
                "weight_kg": jitter(weight, 0.035),
                "wash_minutes": wash + RNG.choice([-2, -1, 0, 1, 3]),
                "assembly_minutes": assembly + RNG.choice([-3, -1, 0, 2, 4]),
                "cycle_type": cycle_type,
                "dry_minutes": dry + RNG.choice([-2, 0, 2, 3]),
                "inspection_minutes": inspect + RNG.choice([-1, 0, 1, 2]),
                "loaner_allowed": loaner,
                "emergency_allowed": emergency,
                "implant_sensitive": implant,
                "robot_pack_eligible": robot,
                "collision_risk": collision,
            }
        )
    write_csv("tray_types.csv", trays)

    washers = [
        {"washer_id": "W1", "open_min": 0, "close_min": 765, "capacity_kg": 58.4, "cycle_minutes": 39, "supports_heavy": 1},
        {"washer_id": "W2", "open_min": 15, "close_min": 735, "capacity_kg": 47.6, "cycle_minutes": 36, "supports_heavy": 1},
        {"washer_id": "W3", "open_min": 55, "close_min": 705, "capacity_kg": 36.8, "cycle_minutes": 34, "supports_heavy": 0},
        {"washer_id": "W4", "open_min": 110, "close_min": 690, "capacity_kg": 41.7, "cycle_minutes": 37, "supports_heavy": 1},
    ]
    sterilizers = [
        {"sterilizer_id": "S1", "cycle_type": "steam", "open_min": 5, "close_min": 760, "capacity_kg": 61.5, "cycle_minutes": 47, "implant_quarantine_min": 34, "wet_pack_sensitive": 1},
        {"sterilizer_id": "S2", "cycle_type": "steam", "open_min": 30, "close_min": 720, "capacity_kg": 50.2, "cycle_minutes": 44, "implant_quarantine_min": 31, "wet_pack_sensitive": 1},
        {"sterilizer_id": "S3", "cycle_type": "low_temp", "open_min": 40, "close_min": 735, "capacity_kg": 31.4, "cycle_minutes": 58, "implant_quarantine_min": 22, "wet_pack_sensitive": 0},
        {"sterilizer_id": "S4", "cycle_type": "low_temp", "open_min": 95, "close_min": 700, "capacity_kg": 28.7, "cycle_minutes": 61, "implant_quarantine_min": 20, "wet_pack_sensitive": 0},
    ]
    assembly = [
        {"station_id": "A1", "skill_group": "general", "open_min": 0, "close_min": 720, "parallel_techs": 2, "robot_cell": 0, "heavy_tray_daily_limit": 7},
        {"station_id": "A2", "skill_group": "bone", "open_min": 20, "close_min": 735, "parallel_techs": 2, "robot_cell": 0, "heavy_tray_daily_limit": 16},
        {"station_id": "A3", "skill_group": "robot", "open_min": 35, "close_min": 710, "parallel_techs": 1, "robot_cell": 1, "heavy_tray_daily_limit": 4},
        {"station_id": "A4", "skill_group": "cardiac", "open_min": 40, "close_min": 720, "parallel_techs": 1, "robot_cell": 0, "heavy_tray_daily_limit": 4},
        {"station_id": "A5", "skill_group": "neuro", "open_min": 45, "close_min": 725, "parallel_techs": 1, "robot_cell": 0, "heavy_tray_daily_limit": 4},
        {"station_id": "A6", "skill_group": "general", "open_min": 120, "close_min": 650, "parallel_techs": 1, "robot_cell": 0, "heavy_tray_daily_limit": 5},
    ]
    write_csv("washers.csv", washers)
    write_csv("sterilizers.csv", sterilizers)
    write_csv("assembly_stations.csv", assembly)

    scenarios = [
        {"scenario_id": "nominal", "probability": 0.46, "wash_multiplier": 1.00, "assembly_multiplier": 1.00, "sterilizer_multiplier": 1.00, "initial_sterile_multiplier": 1.00, "loaner_delay_min": 0, "max_emergency_cycles": 5, "wet_pack_risk_multiplier": 1.00, "staff_capacity_factor": 1.00},
        {"scenario_id": "staff_callout", "probability": 0.21, "wash_multiplier": 1.03, "assembly_multiplier": 1.32, "sterilizer_multiplier": 1.03, "initial_sterile_multiplier": 0.91, "loaner_delay_min": 18, "max_emergency_cycles": 4, "wet_pack_risk_multiplier": 1.10, "staff_capacity_factor": 0.78},
        {"scenario_id": "wet_pack_surge", "probability": 0.18, "wash_multiplier": 1.07, "assembly_multiplier": 1.09, "sterilizer_multiplier": 1.24, "initial_sterile_multiplier": 0.88, "loaner_delay_min": 11, "max_emergency_cycles": 4, "wet_pack_risk_multiplier": 1.55, "staff_capacity_factor": 0.92},
        {"scenario_id": "add_on_trauma", "probability": 0.15, "wash_multiplier": 1.04, "assembly_multiplier": 1.18, "sterilizer_multiplier": 1.08, "initial_sterile_multiplier": 0.84, "loaner_delay_min": 27, "max_emergency_cycles": 6, "wet_pack_risk_multiplier": 1.22, "staff_capacity_factor": 0.86},
    ]
    write_csv("scenarios.csv", scenarios)

    window_rows = []
    elevator_base_caps = {
        "E_NORTH": [(0, 145, 2, 6), (145, 265, 3, 8), (265, 385, 2, 6), (385, 520, 3, 8), (520, 720, 2, 6)],
        "E_CORE": [(0, 135, 3, 8), (135, 255, 3, 10), (255, 375, 3, 8), (375, 505, 2, 7), (505, 720, 3, 8)],
        "E_SOUTH": [(0, 150, 2, 6), (150, 295, 2, 7), (295, 430, 2, 6), (430, 585, 2, 7), (585, 720, 1, 5)],
    }
    for scenario in scenarios:
        factor = float(scenario["staff_capacity_factor"])
        for elevator_id, windows in elevator_base_caps.items():
            for index, (start, end, trips, tray_sets) in enumerate(windows, start=1):
                adjusted_trips = max(1, int(round(trips * (0.82 + 0.18 * factor))))
                adjusted_sets = max(4, int(round(tray_sets * (0.80 + 0.20 * factor))))
                if scenario["scenario_id"] == "add_on_trauma" and elevator_id == "E_NORTH" and index in {2, 3}:
                    adjusted_trips += 1
                    adjusted_sets += 2
                window_rows.append(
                    {
                        "scenario_id": scenario["scenario_id"],
                        "elevator_id": elevator_id,
                        "window_id": f"{elevator_id}_W{index}",
                        "window_start_min": start + RNG.choice([-7, -3, 0, 4]),
                        "window_end_min": end + RNG.choice([-4, 0, 5, 8]),
                        "max_cart_trips": adjusted_trips,
                        "max_tray_sets": adjusted_sets,
                    }
                )
    write_csv("cart_delivery_windows.csv", window_rows)

    vendors = []
    vendor_names = ["VendorA", "VendorB", "VendorC", "VendorD"]
    for tray in trays:
        if int(tray["loaner_allowed"]) == 0:
            continue
        base_arrival = RNG.choice([0, 45, 80, 125, 170])
        if tray["tray_type"] in {"JOINT_IMPLANT", "VASCULAR_MICRO", "NEURO_CRANI", "NEURO_MICRO", "SPINE_NAV", "LOANER_REVISION"}:
            base_arrival = 0
        max_sets = RNG.randint(1, 4) + (1 if tray["specialty"] == "general" else 0)
        if tray["tray_type"] in {"JOINT_IMPLANT", "VASCULAR_MICRO", "NEURO_CRANI", "NEURO_MICRO"}:
            max_sets = max(max_sets, 4)
        if tray["tray_type"] == "SPINE_NAV":
            max_sets = max(max_sets, 2)
        credentialed_implant = 1 if int(tray["implant_sensitive"]) == 0 or RNG.random() < 0.45 else 0
        if tray["tray_type"] in {"JOINT_IMPLANT", "VASCULAR_MICRO", "NEURO_CRANI", "NEURO_MICRO", "SPINE_NAV", "LOANER_REVISION"}:
            credentialed_implant = 1
        vendors.append(
            {
                "vendor_id": vendor_names[len(vendors) % len(vendor_names)],
                "tray_type": tray["tray_type"],
                "arrival_min": base_arrival,
                "max_sets": max_sets,
                "checkin_minutes_per_set": RNG.randint(12, 28),
                "cost_per_set": round(jitter(210 + float(tray["weight_kg"]) * 19, 0.18), 2),
                "credentialed_implant": credentialed_implant,
            }
        )
    write_csv("loaner_vendors.csv", vendors)

    case_rows = []
    req_rows = []
    case_count_by_specialty = {"ortho": 0, "robotics": 0, "general": 0, "cardiac": 0, "neuro": 0}
    patterns = {
        "ortho": [["ORTHO_CORE", "ORTHO_POWER"], ["ORTHO_CORE", "JOINT_IMPLANT"], ["ORTHO_CORE", "TRAUMA_ADDON"], ["ORTHO_CORE", "LOANER_REVISION"]],
        "robotics": [["ROBOT_ARM", "ROBOT_CAMERA", "LAP_CORE"], ["ROBOT_ARM", "ROBOT_CAMERA", "ENDO_TOWER"], ["ROBOT_ARM", "LAP_CORE", "ANESTH_AIRWAY"]],
        "general": [["OPEN_GENERAL", "MINOR_BASIC"], ["LAP_CORE", "ENDO_TOWER"], ["OPEN_GENERAL", "HEAVY_RETRACTOR"], ["LAP_CORE", "ANESTH_AIRWAY"]],
        "cardiac": [["CARDIAC_CORE", "VASCULAR_MICRO", "ANESTH_AIRWAY"], ["CARDIAC_CORE", "OPEN_GENERAL"], ["VASCULAR_MICRO", "MINOR_BASIC"]],
        "neuro": [["NEURO_CRANI", "NEURO_MICRO"], ["SPINE_NAV", "NEURO_MICRO"], ["NEURO_CRANI", "HEAVY_RETRACTOR"]],
    }
    specialty_sequence = (
        ["ortho", "general", "robotics", "cardiac", "neuro", "general", "ortho"] * 5
        + ["robotics", "general", "ortho", "cardiac", "neuro", "general", "ortho"]
    )
    target_templates = {
        "ortho": [70, 175, 290, 420, 555],
        "robotics": [80, 230, 390, 545],
        "general": [65, 145, 235, 345, 465, 585],
        "cardiac": [75, 260, 470],
        "neuro": [95, 300, 515],
    }
    durations = {"ortho": (105, 185), "robotics": (130, 205), "general": (55, 125), "cardiac": (150, 230), "neuro": (140, 215)}
    priorities = {"ortho": [1, 2, 3], "robotics": [1, 2, 3], "general": [2, 3, 4], "cardiac": [1, 1, 2], "neuro": [1, 2]}
    for idx, specialty in enumerate(specialty_sequence, start=1):
        case_count_by_specialty[specialty] += 1
        local_index = case_count_by_specialty[specialty]
        case_id = f"C{idx:02d}"
        template = target_templates[specialty][(local_index - 1) % len(target_templates[specialty])]
        block_shift = 14 * ((local_index - 1) // len(target_templates[specialty]))
        target = template + block_shift + RNG.randint(-18, 22)
        duration = RNG.randint(*durations[specialty])
        priority = RNG.choice(priorities[specialty])
        mandatory = 1 if priority <= 2 or specialty in {"cardiac", "neuro"} else 0
        implant_case = 1 if specialty in {"ortho", "cardiac", "neuro"} and RNG.random() < 0.58 else 0
        robot_required = 1 if specialty == "robotics" else 0
        cancel_penalty = round(jitter(22000 + (5 - priority) * 4100 + duration * 42, 0.09), 2)
        delay_penalty = round(jitter(22 + (5 - priority) * 7.5 + duration * 0.03, 0.13), 2)
        release = max(20, target - RNG.randint(55, 115))
        latest = target + RNG.randint(115, 205) - 18 * mandatory
        case_rows.append(
            {
                "case_id": case_id,
                "specialty": specialty,
                "priority": priority,
                "release_min": release,
                "target_start_min": target,
                "latest_start_min": latest,
                "duration_min": duration,
                "turnover_min": RNG.randint(18, 34),
                "mandatory": mandatory,
                "robot_required": robot_required,
                "implant_case": implant_case,
                "cancel_penalty": cancel_penalty,
                "delay_penalty_per_min": delay_penalty,
            }
        )
        pattern = RNG.choice(patterns[specialty])
        if implant_case and specialty == "ortho" and "JOINT_IMPLANT" not in pattern:
            pattern = pattern + ["JOINT_IMPLANT"]
        if implant_case and specialty == "neuro" and "SPINE_NAV" not in pattern and RNG.random() < 0.4:
            pattern = pattern + ["SPINE_NAV"]
        for tray_type in pattern:
            qty = 1
            if tray_type in {"MINOR_BASIC", "ANESTH_AIRWAY"} and RNG.random() < 0.35:
                qty = 2
            if tray_type in {"ORTHO_CORE", "LAP_CORE", "OPEN_GENERAL"} and RNG.random() < 0.18:
                qty = 2
            req_rows.append({"case_id": case_id, "tray_type": tray_type, "quantity": qty})
    write_csv("cases.csv", case_rows)
    write_csv("case_tray_requirements.csv", req_rows)

    provenance = {
        "task": TASK,
        "snapshot_date": "2026-05-19",
        "primary_source": {
            "title": "A robust LP-based approach for a dynamic surgical case scheduling problem with sterilisation constraints",
            "authors": ["H. Al Hasan", "C. Gueret", "D. Lemoine", "D. Rivreau"],
            "year": 2024,
            "venue": "International Journal of Production Research",
            "doi": "10.1080/00207543.2024.2304018",
            "retained_structure": "elective surgery scheduling under uncertain durations and sterilisation delays, rolling-horizon robust planning, emergency sterilisation pressure",
        },
        "secondary_context": {
            "title": "Towards Autonomous Instrument Tray Assembly for Sterile Processing Applications",
            "year": 2026,
            "url": "https://arxiv.org/abs/2602.01679",
            "retained_structure": "sterile processing assembly bottleneck, robotic tray packing eligibility, collision-sensitive trays",
        },
        "data_policy": "Synthetic medium-scale data. No patient records or proprietary hospital data. Values are jittered and non-round to avoid toy structure while preserving a feasible instance.",
        "scale": {
            "cases": len(case_rows),
            "tray_types": len(trays),
            "rooms": len(rooms),
            "washers": len(washers),
            "sterilizers": len(sterilizers),
            "assembly_stations": len(assembly),
            "scenarios": len(scenarios),
            "cart_delivery_routes": len(route_rows),
            "cart_delivery_windows": len(window_rows),
        },
    }
    (HERE / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
