#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
from pathlib import Path


TASK_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = TASK_DIR


def write_csv(name: str, rows: list[dict[str, object]], fields: list[str]) -> None:
    path = DATA_DIR / name
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    config = {
        "planning_horizon_slots": 24,
        "slot_minutes": 10,
        "quantity_tolerance": 1e-5,
        "reserve_energy_kwh": 18.0,
        "observation_fixed_cost": 14.0,
        "downlink_cost_per_gb": 1.8,
        "late_penalty_per_slot": 7.0,
        "unmet_critical_penalty": 95.0,
        "tail_risk_alpha": 0.8,
        "tail_risk_weight": 0.28,
        "minimum_critical_delivery_fraction": 0.52,
        "minimum_regions_delivered_per_scenario": 3,
        "minimum_delivered_value_fraction": 0.42,
        "stereo_pair_bonus": 55.0,
        "max_observations_per_satellite": 14,
        "thermal_rolling_window_slots": 4,
    }
    (DATA_DIR / "config.json").write_text(json.dumps(config, indent=2, sort_keys=True) + "\n")

    satellites = [
        {"satellite_id": "SAT_AURORA", "orbit_plane": "P1", "memory_capacity_gb": 82, "initial_memory_gb": 10, "energy_capacity_kwh": 118, "initial_energy_kwh": 94, "solar_recharge_kwh_per_slot": 3.6, "downlink_energy_kwh_per_gb": 0.34, "downlink_thermal_per_gb": 0.22, "thermal_limit_rolling": 18.6},
        {"satellite_id": "SAT_BOREAL", "orbit_plane": "P1", "memory_capacity_gb": 76, "initial_memory_gb": 8, "energy_capacity_kwh": 112, "initial_energy_kwh": 88, "solar_recharge_kwh_per_slot": 3.4, "downlink_energy_kwh_per_gb": 0.36, "downlink_thermal_per_gb": 0.24, "thermal_limit_rolling": 17.8},
        {"satellite_id": "SAT_CIRRUS", "orbit_plane": "P2", "memory_capacity_gb": 88, "initial_memory_gb": 12, "energy_capacity_kwh": 124, "initial_energy_kwh": 97, "solar_recharge_kwh_per_slot": 3.7, "downlink_energy_kwh_per_gb": 0.33, "downlink_thermal_per_gb": 0.21, "thermal_limit_rolling": 19.4},
        {"satellite_id": "SAT_DAWN", "orbit_plane": "P3", "memory_capacity_gb": 72, "initial_memory_gb": 6, "energy_capacity_kwh": 108, "initial_energy_kwh": 84, "solar_recharge_kwh_per_slot": 3.3, "downlink_energy_kwh_per_gb": 0.38, "downlink_thermal_per_gb": 0.25, "thermal_limit_rolling": 17.2},
        {"satellite_id": "SAT_ECHO", "orbit_plane": "P3", "memory_capacity_gb": 80, "initial_memory_gb": 9, "energy_capacity_kwh": 116, "initial_energy_kwh": 90, "solar_recharge_kwh_per_slot": 3.5, "downlink_energy_kwh_per_gb": 0.35, "downlink_thermal_per_gb": 0.23, "thermal_limit_rolling": 18.1},
    ]
    write_csv("satellites.csv", satellites, list(satellites[0]))

    ground_stations = [
        {"ground_station": "GS_ALASKA", "region": "north", "antenna_count": 2, "emergency_priority": 1},
        {"ground_station": "GS_HAWAII", "region": "pacific", "antenna_count": 1, "emergency_priority": 1},
        {"ground_station": "GS_CHILE", "region": "south", "antenna_count": 2, "emergency_priority": 0},
        {"ground_station": "GS_SWEDEN", "region": "europe", "antenna_count": 1, "emergency_priority": 0},
    ]
    write_csv("ground_stations.csv", ground_stations, list(ground_stations[0]))

    scenarios = [
        {"scenario_id": "S_CLEAR", "probability": 0.42, "description": "Nominal cloud forecast and all stations available", "target_profit": 1680},
        {"scenario_id": "S_TROPICAL_CLOUDS", "probability": 0.28, "description": "Tropical cloud deck reduces usable imagery over coastal flood zones", "target_profit": 1260},
        {"scenario_id": "S_WILDFIRE_SMOKE", "probability": 0.18, "description": "Wildfire smoke degrades western fire observations and shifts value to flood mapping", "target_profit": 1160},
        {"scenario_id": "S_STATION_OUTAGE", "probability": 0.12, "description": "One high-rate downlink station loses an antenna block during the middle of the horizon", "target_profit": 1080},
    ]
    write_csv("scenarios.csv", scenarios, list(scenarios[0]))

    regions = [
        ("FLOOD_NORTH", "flood", 1.18),
        ("FIRE_WEST", "fire", 1.12),
        ("COASTAL_SURGE", "storm_surge", 1.08),
        ("URBAN_DAMAGE", "urban", 1.00),
        ("RIVER_DELTA", "flood", 1.05),
        ("MOUNTAIN_SLIDE", "landslide", 0.95),
    ]
    requests: list[dict[str, object]] = []
    for idx in range(1, 49):
        region, disaster_type, multiplier = regions[(idx - 1) % len(regions)]
        critical = 1 if idx % 4 in {1, 2} else 0
        base_value = 118 + (idx % 9) * 13 + (35 if critical else 0)
        data_gb = 3.8 + (idx % 5) * 0.9 + (0.8 if critical else 0)
        deadline = 10 + (idx * 3) % 13
        pair = "" if idx > 12 else f"PAIR_{(idx + 1) // 2:02d}"
        requests.append(
            {
                "request_id": f"IMG_{idx:03d}",
                "disaster_region": region,
                "disaster_type": disaster_type,
                "critical": critical,
                "data_gb": round(data_gb, 2),
                "mission_value": round(base_value * multiplier, 1),
                "deadline_slot": deadline,
                "stereo_pair_id": pair,
            }
        )
    write_csv("requests.csv", requests, list(requests[0]))

    obs_rows: list[dict[str, object]] = []
    sat_ids = [row["satellite_id"] for row in satellites]
    used_obs_keys: set[tuple[str, str, int]] = set()
    for ridx, req in enumerate(requests):
        deadline = int(req["deadline_slot"])
        for k in range(3):
            sat = sat_ids[(ridx + 2 * k) % len(sat_ids)]
            latest_start = max(2, deadline - 2)
            slot = 1 + ((ridx * 2 + k * 5) % latest_start)
            while (sat, str(req["request_id"]), slot) in used_obs_keys:
                slot = 1 + (slot % latest_start)
            used_obs_keys.add((sat, str(req["request_id"]), slot))
            slew_class = ["low", "medium", "high"][(ridx + k) % 3]
            instrument = "SAR" if req["disaster_type"] in {"flood", "storm_surge"} and (ridx + k) % 2 == 0 else "OPTICAL"
            energy = 5.8 + (ridx % 4) * 0.55 + (1.0 if slew_class == "high" else 0.0)
            thermal = 3.4 + (ridx % 3) * 0.45 + (1.25 if instrument == "SAR" else 0.0) + (0.75 if slew_class == "high" else 0.0)
            obs_rows.append(
                {
                    "window_id": f"OBS_{req['request_id']}_{sat}_{slot}",
                    "satellite_id": sat,
                    "request_id": req["request_id"],
                    "slot": slot,
                    "instrument_type": instrument,
                    "slew_class": slew_class,
                    "energy_kwh": round(energy, 2),
                    "thermal_load": round(thermal, 2),
                    "quality_score": round(0.82 + ((ridx + k) % 5) * 0.035, 3),
                }
            )
    write_csv("observation_windows.csv", obs_rows, list(obs_rows[0]))

    down_rows: list[dict[str, object]] = []
    station_ids = [row["ground_station"] for row in ground_stations]
    for sidx, sat in enumerate(sat_ids):
        for slot in range(2, 24):
            if (slot + sidx) % 2 == 0 or slot in {7, 13, 19, 22}:
                station = station_ids[(slot + sidx * 2) % len(station_ids)]
                base = 6.2 + ((slot + sidx) % 5) * 1.35
                down_rows.append(
                    {
                        "contact_id": f"DL_{sat}_{station}_{slot}",
                        "satellite_id": sat,
                        "ground_station": station,
                        "slot": slot,
                        "base_capacity_gb": round(base, 2),
                    }
                )
    write_csv("downlink_windows.csv", down_rows, list(down_rows[0]))

    quality_rows: list[dict[str, object]] = []
    for scenario in scenarios:
        sid = scenario["scenario_id"]
        for idx, req in enumerate(requests):
            region = req["disaster_region"]
            usable = 1
            mult = 1.0
            if sid == "S_TROPICAL_CLOUDS" and region in {"COASTAL_SURGE", "RIVER_DELTA"} and idx % 3 != 0:
                usable = 0
                mult = 0.0
            elif sid == "S_WILDFIRE_SMOKE" and region == "FIRE_WEST" and idx % 2 == 0:
                usable = 0
                mult = 0.0
            elif sid == "S_STATION_OUTAGE" and region == "URBAN_DAMAGE" and idx % 4 == 0:
                usable = 0
                mult = 0.0
            elif sid == "S_WILDFIRE_SMOKE" and region in {"FLOOD_NORTH", "RIVER_DELTA"}:
                mult = 1.08
            elif sid == "S_TROPICAL_CLOUDS" and region == "FIRE_WEST":
                mult = 1.06
            quality_rows.append(
                {
                    "scenario_id": sid,
                    "request_id": req["request_id"],
                    "usable": usable,
                    "value_multiplier": mult,
                }
            )
    write_csv("scenario_observation_quality.csv", quality_rows, list(quality_rows[0]))

    mult_rows: list[dict[str, object]] = []
    for scenario in scenarios:
        sid = scenario["scenario_id"]
        for station in station_ids:
            for slot in range(24):
                mult = 1.0
                if sid == "S_TROPICAL_CLOUDS" and station == "GS_HAWAII" and 6 <= slot <= 14:
                    mult = 0.55
                if sid == "S_STATION_OUTAGE" and station == "GS_ALASKA" and 9 <= slot <= 16:
                    mult = 0.0
                if sid == "S_WILDFIRE_SMOKE" and station == "GS_SWEDEN" and slot in {12, 13, 14}:
                    mult = 0.65
                mult_rows.append(
                    {
                        "scenario_id": sid,
                        "ground_station": station,
                        "slot": slot,
                        "capacity_multiplier": mult,
                    }
                )
    write_csv("scenario_downlink_multipliers.csv", mult_rows, list(mult_rows[0]))

    ingest_rows: list[dict[str, object]] = []
    for scenario in scenarios:
        sid = scenario["scenario_id"]
        for region, disaster_type, _multiplier in regions:
            for slot in range(24):
                cap = 13.5
                if disaster_type in {"flood", "fire"}:
                    cap = 15.2
                if slot < 5:
                    cap *= 0.65
                if sid == "S_TROPICAL_CLOUDS" and region in {"COASTAL_SURGE", "RIVER_DELTA"}:
                    cap *= 0.72
                if sid == "S_WILDFIRE_SMOKE" and region == "FIRE_WEST":
                    cap *= 0.70
                if sid == "S_STATION_OUTAGE" and region in {"URBAN_DAMAGE", "MOUNTAIN_SLIDE"}:
                    cap *= 0.78
                ingest_rows.append(
                    {
                        "scenario_id": sid,
                        "disaster_region": region,
                        "slot": slot,
                        "max_ingest_gb": round(cap, 2),
                    }
                )
    write_csv("region_ingest_capacity.csv", ingest_rows, list(ingest_rows[0]))

    provenance = {
        "task_name": "satellite_disaster_response_downlink",
        "source_type": "recent Earth-observation satellite scheduling literature plus fixed synthetic disaster-response instance",
        "snapshot_date": "2026-05-17",
        "data_generation": "Synthetic constellation, imaging requests, contact windows, thermal limits, scenario cloud masks, ingest limits, and station outages; no live API or proprietary orbital data is required.",
        "primary_sources": [
            {
                "title": "Scheduling of Earth observing satellites using distributed constraint optimization",
                "year": 2024,
                "url": "https://link.springer.com/article/10.1007/s10951-024-00816-x",
                "retained_structure": "Earth-observation request scheduling, onboard memory, and downlink transfer windows.",
            },
            {
                "title": "Reasoning-Based Scheduling Method for Agile Earth Observation Satellite with Multi-Subsystem Coupling",
                "year": 2023,
                "url": "https://doi.org/10.3390/rs15061577",
                "retained_structure": "coupled observation, data transmission, energy, and storage constraints for agile satellites.",
            },
            {
                "title": "Monte Carlo Tree Search Satellite Scheduling Under Cloud Cover Uncertainty",
                "year": 2024,
                "url": "https://arxiv.org/abs/2405.20951",
                "retained_structure": "cloud uncertainty, stochastic value of observations, and heuristic search motivation.",
            },
            {
                "title": "Optimal Integrated Scheduling of Observation and Download Tasks for Multiple Satellites with Memory Constraints",
                "year": 2024,
                "url": "https://pure.kaist.ac.kr/en/publications/optimal-integrated-scheduling-of-observation-and-download-tasks-f",
                "retained_structure": "integrated observation and download planning with memory constraints.",
            },
        ],
        "scale_reduction": "5 satellites, 4 ground stations, 48 disaster imagery requests, 144 observation windows, 65 downlink contacts, 576 region ingest rows, 24 ten-minute slots, and 4 disruption scenarios.",
    }
    (DATA_DIR / "source" / "provenance.json").write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
