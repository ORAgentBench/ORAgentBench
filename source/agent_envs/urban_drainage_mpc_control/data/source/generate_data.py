#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import math
from pathlib import Path


TASK = "urban_drainage_mpc_control"
ROOT = Path(__file__).resolve().parents[1]
SLOTS = list(range(24))
SCENARIOS = [
    ("S_base", 0.287, 1.000, 0.82, "central forecast"),
    ("S_north_cell", 0.191, 1.184, 0.96, "north convective cell"),
    ("S_south_burst", 0.176, 1.247, 1.07, "south short-duration burst"),
    ("S_tide_lock", 0.169, 1.083, 1.53, "high tide blocks outfalls"),
    ("S_extreme_tail", 0.177, 1.418, 1.27, "tail rainfall and tide"),
]

BASINS = [
    ("B01", "north", "hospital", 91.7, 44.6, 41.3, 1667.5, 54.8, 1, 1),
    ("B02", "north", "old_town", 78.4, 37.9, 33.5, 1438.2, 49.1, 1, 1),
    ("B03", "north", "rail_yard", 85.6, 31.4, 29.6, 964.7, 35.6, 0, 1),
    ("B04", "central", "cbd", 104.3, 55.7, 43.8, 1812.4, 42.7, 1, 1),
    ("B05", "central", "museum", 73.5, 34.2, 30.4, 1088.6, 37.4, 0, 1),
    ("B06", "central", "market", 82.6, 40.8, 35.2, 1264.9, 44.6, 0, 1),
    ("B07", "south", "substation", 88.5, 45.8, 36.3, 1718.3, 52.9, 1, 1),
    ("B08", "south", "port_access", 95.4, 39.7, 37.5, 1486.6, 29.8, 1, 0),
    ("B09", "south", "residential", 70.8, 30.5, 28.2, 991.7, 36.4, 0, 1),
    ("B10", "east", "airport_link", 90.9, 38.6, 34.7, 1337.1, 28.7, 1, 0),
    ("B11", "east", "university", 75.3, 33.2, 30.6, 1012.8, 33.6, 0, 1),
    ("B12", "east", "wetland_buffer", 121.6, 62.4, 58.3, 626.5, 18.3, 0, 0),
]

CONTROLS = [
    ("G_N1", "gate", "B01", "B04", "north_gravity", 13.35, 0.0, 4.85, 0.18, 2.42, 9.5, 99, 0, 1, 1),
    ("G_N2", "gate", "B02", "B05", "north_gravity", 10.84, 0.0, 3.92, 0.16, 2.27, 8.7, 99, 0, 1, 1),
    ("G_N3", "gate", "B03", "B06", "north_gravity", 10.63, 0.0, 4.38, 0.13, 1.86, 7.4, 99, 0, 0, 2),
    ("P_C1", "pump", "B04", "WWTP", "central_pumps", 17.72, 3.85, 6.83, 96.4, 4.62, 214.0, 6, 0, 1, 0),
    ("P_C2", "pump", "B05", "WWTP", "central_pumps", 12.18, 2.92, 5.37, 87.1, 4.08, 173.5, 5, 0, 1, 0),
    ("G_C1", "gate", "B06", "B12", "central_gravity", 13.76, 0.0, 3.88, 0.15, 2.06, 7.9, 99, 0, 1, 2),
    ("P_S1", "pump", "B07", "O_south", "south_outfall", 18.68, 3.96, 5.86, 113.6, 5.14, 236.0, 5, 1, 1, 0),
    ("G_S1", "gate", "B08", "O_south", "south_outfall", 16.82, 0.0, 4.87, 0.20, 2.36, 11.2, 99, 1, 0, 0),
    ("G_S2", "gate", "B09", "B08", "south_gravity", 9.74, 0.0, 3.82, 0.12, 1.94, 6.8, 99, 0, 1, 1),
    ("P_E1", "pump", "B10", "O_east", "east_outfall", 15.74, 3.42, 5.84, 105.7, 4.57, 209.0, 5, 1, 0, 0),
    ("G_E1", "gate", "B11", "B10", "east_gravity", 9.82, 0.0, 3.91, 0.12, 1.76, 6.9, 99, 0, 1, 1),
    ("G_E2", "gate", "B12", "O_east", "east_outfall", 19.56, 0.0, 5.77, 0.22, 2.18, 12.1, 99, 1, 0, 0),
    ("X_CS1", "gate", "B04", "O_central", "central_relief", 12.16, 0.0, 3.38, 0.25, 7.38, 18.5, 3, 1, 1, 0),
    ("X_CS2", "gate", "B07", "O_central", "central_relief", 11.28, 0.0, 3.31, 0.23, 6.92, 17.7, 3, 1, 1, 0),
]

GROUPS = [
    ("north_gravity", 2, 99, "shared inspection crew for north gravity gates"),
    ("central_pumps", 1, 4, "only one central pump can be staffed at a time"),
    ("central_gravity", 1, 99, "museum corridor flow gate"),
    ("south_outfall", 2, 4, "south tide-exposed outfall resources"),
    ("south_gravity", 1, 99, "south feeder gate"),
    ("east_outfall", 2, 4, "east tide-exposed outfall resources"),
    ("east_gravity", 1, 99, "east feeder gate"),
    ("central_relief", 1, 2, "combined-sewer relief gates share a receiving channel"),
]

DISTRICTS = [
    ("north", 18.4, 1.21),
    ("central", 19.6, 1.16),
    ("south", 18.7, 1.19),
    ("east", 17.3, 1.11),
]

TARIFFS = [
    0.247, 0.231, 0.218, 0.224, 0.239, 0.304, 0.382, 0.461,
    0.523, 0.552, 0.581, 0.597, 0.568, 0.541, 0.487, 0.443,
    0.397, 0.361, 0.338, 0.323, 0.301, 0.286, 0.274, 0.259,
]

GROUP_DUTY_LIMITS = [
    ("central_pumps", 4, 43.6, "electrical feeder thermal limit for the central pump pair"),
    ("south_outfall", 5, 82.4, "tide gate and downstream channel rolling release limit"),
    ("east_outfall", 5, 77.8, "east feeder and outfall rolling release limit"),
    ("central_relief", 3, 21.7, "combined-sewer relief channel rolling limit"),
    ("north_gravity", 6, 66.2, "inspection crew and trunk-sewer rolling workload limit"),
]


def write_csv(path: Path, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def pulse(slot: int, center: float, width: float, height: float) -> float:
    return height * math.exp(-((slot - center) ** 2) / (2.0 * width * width))


def district_multiplier(scenario_id: str, district: str) -> float:
    if scenario_id == "S_north_cell" and district == "north":
        return 1.35
    if scenario_id == "S_south_burst" and district == "south":
        return 1.42
    if scenario_id == "S_tide_lock" and district in {"central", "east"}:
        return 1.12
    if scenario_id == "S_extreme_tail":
        return {"north": 1.20, "central": 1.34, "south": 1.28, "east": 1.18}[district]
    return 1.0


def inflow_for(scenario_id: str, scale: float, basin_index: int, district: str, slot: int) -> float:
    base = 1.53 + (basin_index % 4) * 0.37 + 0.06 * math.sin(0.9 * basin_index)
    early = pulse(slot, 5.5 + (basin_index % 3), 2.2, 5.2 + basin_index * 0.15)
    late = pulse(slot, 13.0 - (basin_index % 2), 3.4, 4.4 + (basin_index % 5) * 0.45)
    tail = pulse(slot, 19.0, 2.1, 2.4 if scenario_id in {"S_tide_lock", "S_extreme_tail"} else 0.8)
    sensor_noise = 1.0 + 0.018 * math.sin((slot + 1) * (basin_index + 2) / 5.0)
    return round((base + early + late + tail) * scale * district_multiplier(scenario_id, district) * sensor_noise, 3)


def outfall_limit(outfall: str, scenario_id: str, tide_scale: float, slot: int) -> float:
    base = {"O_south": 25.7, "O_east": 24.6, "O_central": 17.85}[outfall]
    high_tide = pulse(slot, 8.5, 3.0, 0.55) + pulse(slot, 18.0, 2.4, 0.35)
    if scenario_id == "S_tide_lock":
        high_tide += pulse(slot, 10.0, 3.2, 0.45)
    if scenario_id == "S_extreme_tail":
        high_tide += pulse(slot, 17.0, 2.4, 0.35)
    factor = max(0.18, 1.0 - min(0.82, high_tide * tide_scale / 1.8))
    return round(base * factor, 3)


def control_multiplier(control_id: str, scenario_id: str, slot: int) -> float:
    if scenario_id == "S_tide_lock" and control_id in {"P_S1", "G_S1", "P_E1", "G_E2", "X_CS1", "X_CS2"} and 7 <= slot <= 13:
        return 0.55
    if scenario_id == "S_extreme_tail" and control_id in {"P_C2", "G_E1"} and 15 <= slot <= 18:
        return 0.0
    if control_id == "P_C1" and 2 <= slot <= 3:
        return 0.0
    if control_id == "G_N2" and 10 <= slot <= 11:
        return 0.5
    baseline = 0.985 + 0.015 * math.sin((slot + len(control_id)) / 3.7)
    return round(min(1.0, max(0.92, baseline)), 3)


def main() -> None:
    config = {
        "task_name": TASK,
        "slot_minutes": 15,
        "planning_horizon_slots": len(SLOTS),
        "locked_nonanticipative_slots": 4,
        "cvar_tail_probability": 0.20,
        "tail_risk_weight": 0.45,
        "first_flush_slots": 6,
        "first_flush_release_penalty_per_ml": 85.0,
        "final_storage_penalty_per_ml": 183.5,
        "district_overflow_penalty_per_ml": 642.0,
        "feasibility_tolerance": 1e-5,
    }
    (ROOT / "config.json").write_text(json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    write_csv(
        ROOT / "basins.csv",
        [
            {
                "basin_id": basin_id,
                "district": district,
                "asset_class": asset_class,
                "capacity_ml": capacity,
                "initial_storage_ml": initial,
                "target_final_storage_ml": target,
                "flood_damage_cost_per_ml": damage,
                "pollution_cost_per_ml": pollution,
                "critical_asset": critical,
                "combined_sewer": combined,
            }
            for basin_id, district, asset_class, capacity, initial, target, damage, pollution, critical, combined in BASINS
        ],
        [
            "basin_id",
            "district",
            "asset_class",
            "capacity_ml",
            "initial_storage_ml",
            "target_final_storage_ml",
            "flood_damage_cost_per_ml",
            "pollution_cost_per_ml",
            "critical_asset",
            "combined_sewer",
        ],
    )
    write_csv(
        ROOT / "controls.csv",
        [
            {
                "control_id": control_id,
                "control_type": control_type,
                "from_basin": from_basin,
                "to_node": to_node,
                "group_id": group_id,
                "max_volume_ml": max_volume,
                "min_positive_volume_ml": min_positive,
                "ramp_volume_ml": ramp,
                "energy_kwh_per_ml": energy,
                "movement_cost_per_ml": move_cost,
                "start_cost": start_cost,
                "max_starts": max_starts,
                "tide_limited": tide_limited,
                "first_flush_sensitive": first_flush,
                "travel_delay_slots": travel_delay,
            }
            for (
                control_id,
                control_type,
                from_basin,
                to_node,
                group_id,
                max_volume,
                min_positive,
                ramp,
                energy,
                move_cost,
                start_cost,
                max_starts,
                tide_limited,
                first_flush,
                travel_delay,
            ) in CONTROLS
        ],
        [
            "control_id",
            "control_type",
            "from_basin",
            "to_node",
            "group_id",
            "max_volume_ml",
            "min_positive_volume_ml",
            "ramp_volume_ml",
            "energy_kwh_per_ml",
            "movement_cost_per_ml",
            "start_cost",
            "max_starts",
            "tide_limited",
            "first_flush_sensitive",
            "travel_delay_slots",
        ],
    )
    write_csv(
        ROOT / "control_groups.csv",
        [
            {
                "group_id": group_id,
                "max_active_controls_per_slot": max_active,
                "max_group_starts_per_scenario": max_starts,
                "description": description,
            }
            for group_id, max_active, max_starts, description in GROUPS
        ],
        ["group_id", "max_active_controls_per_slot", "max_group_starts_per_scenario", "description"],
    )
    write_csv(
        ROOT / "district_service.csv",
        [
            {
                "district": district,
                "expected_overflow_target_ml": target,
                "critical_multiplier": multiplier,
            }
            for district, target, multiplier in DISTRICTS
        ],
        ["district", "expected_overflow_target_ml", "critical_multiplier"],
    )
    write_csv(
        ROOT / "group_duty_limits.csv",
        [
            {
                "group_id": group_id,
                "window_slots": window_slots,
                "max_volume_ml": max_volume,
                "description": description,
            }
            for group_id, window_slots, max_volume, description in GROUP_DUTY_LIMITS
        ],
        ["group_id", "window_slots", "max_volume_ml", "description"],
    )
    write_csv(
        ROOT / "scenarios.csv",
        [
            {
                "scenario_id": scenario_id,
                "probability": prob,
                "rainfall_scale": rain,
                "tide_scale": tide,
                "description": description,
            }
            for scenario_id, prob, rain, tide, description in SCENARIOS
        ],
        ["scenario_id", "probability", "rainfall_scale", "tide_scale", "description"],
    )
    write_csv(
        ROOT / "energy_tariffs.csv",
        [{"slot": slot, "price_per_kwh": TARIFFS[slot]} for slot in SLOTS],
        ["slot", "price_per_kwh"],
    )

    inflows = []
    for scenario_id, _prob, rain, _tide, _desc in SCENARIOS:
        for idx, (basin_id, district, *_rest) in enumerate(BASINS):
            for slot in SLOTS:
                inflows.append(
                    {
                        "scenario_id": scenario_id,
                        "basin_id": basin_id,
                        "slot": slot,
                        "inflow_ml": inflow_for(scenario_id, rain, idx, district, slot),
                    }
                )
    write_csv(ROOT / "scenario_inflows.csv", inflows, ["scenario_id", "basin_id", "slot", "inflow_ml"])

    availability = []
    for scenario_id, _prob, _rain, _tide, _desc in SCENARIOS:
        for control_id, *_ in CONTROLS:
            for slot in SLOTS:
                availability.append(
                    {
                        "scenario_id": scenario_id,
                        "control_id": control_id,
                        "slot": slot,
                        "capacity_multiplier": control_multiplier(control_id, scenario_id, slot),
                    }
                )
    write_csv(
        ROOT / "control_availability.csv",
        availability,
        ["scenario_id", "control_id", "slot", "capacity_multiplier"],
    )

    outfalls = []
    for scenario_id, _prob, _rain, tide, _desc in SCENARIOS:
        for outfall in ("O_south", "O_east", "O_central"):
            for slot in SLOTS:
                outfalls.append(
                    {
                        "scenario_id": scenario_id,
                        "outfall_id": outfall,
                        "slot": slot,
                        "max_release_ml": outfall_limit(outfall, scenario_id, tide, slot),
                    }
                )
    write_csv(ROOT / "outfall_limits.csv", outfalls, ["scenario_id", "outfall_id", "slot", "max_release_ml"])

    treatment = []
    for scenario_id, _prob, rain, _tide, _desc in SCENARIOS:
        for slot in SLOTS:
            planned_cleaning = 0.70 if scenario_id == "S_extreme_tail" and 16 <= slot <= 18 else 1.0
            cap = (23.0 - 2.0 * pulse(slot, 9.0, 2.2, 1.0) + 1.5 * math.sin((slot + 2) / 4.0)) * planned_cleaning
            treatment.append(
                {
                "scenario_id": scenario_id,
                "slot": slot,
                "max_treatment_ml": round(max(11.85, cap - 1.42 * (rain - 1.0)), 3),
                }
            )
    write_csv(ROOT / "treatment_capacity.csv", treatment, ["scenario_id", "slot", "max_treatment_ml"])

    provenance = {
        "task": TASK,
        "snapshot_date": "2026-05-18",
        "source_type": "synthetic benchmark data inspired by recent urban drainage real-time control literature",
        "primary_sources": [
            {
                "title": "Real-time model predictive control of urban drainage system in coastal areas",
                "year": 2024,
                "venue": "Journal of Hydrology",
                "doi": "10.1016/j.jhydrol.2023.130570",
                "url": "https://www.sciencedirect.com/science/article/pii/S0022169423015123",
            },
            {
                "title": "Chance-constrained stochastic MPC of Astlingen urban drainage benchmark network",
                "year": 2021,
                "venue": "Control Engineering Practice",
                "doi": "10.1016/j.conengprac.2021.104900",
                "url": "https://www.sciencedirect.com/science/article/pii/S0967066121001775",
            },
            {
                "title": "Machine learning-based surrogate model assisting stochastic model predictive control of urban drainage systems",
                "year": 2023,
                "venue": "Journal of Environmental Management",
                "doi": "10.1016/j.jenvman.2023.118974",
                "url": "https://www.sciencedirect.com/science/article/pii/S0301479723017620",
            },
        ],
        "retained_structure": [
            "multi-period model predictive control horizon",
            "rainfall and tide scenarios",
            "surrogate storage-balance drainage dynamics",
            "pump and gate operating constraints",
            "travel-time delays for inter-basin transfers",
            "rolling electrical feeder and channel duty limits",
            "overflow and downstream release cost tradeoffs",
            "tail-risk objective component",
        ],
        "scale_reduction": {
            "basins": len(BASINS),
            "controls": len(CONTROLS),
            "scenarios": len(SCENARIOS),
            "slots": len(SLOTS),
        },
        "anonymization": "All basin names, capacities, and inflow traces are stylized and do not represent a specific city.",
    }
    (ROOT / "source" / "provenance.json").write_text(
        json.dumps(provenance, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
