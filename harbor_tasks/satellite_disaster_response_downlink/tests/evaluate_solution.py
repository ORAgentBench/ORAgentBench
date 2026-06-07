#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "satellite_disaster_response_downlink"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-6
REQUIRED_COLUMNS = [
    "row_type",
    "scenario_id",
    "satellite_id",
    "slot",
    "request_id",
    "ground_station",
    "mode",
    "quantity",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fobj:
        return list(csv.DictReader(fobj))


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def i(row: dict[str, str], key: str) -> int:
    return int(float(row[key]))


def flag(row: dict[str, str], key: str) -> bool:
    return int(float(row[key])) == 1


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    satellites = {row["satellite_id"]: row for row in read_csv(data_dir / "satellites.csv")}
    stations = {row["ground_station"]: row for row in read_csv(data_dir / "ground_stations.csv")}
    scenarios = {row["scenario_id"]: row for row in read_csv(data_dir / "scenarios.csv")}
    requests = {row["request_id"]: row for row in read_csv(data_dir / "requests.csv")}
    obs_windows = {
        (row["satellite_id"], row["request_id"], i(row, "slot")): row
        for row in read_csv(data_dir / "observation_windows.csv")
    }
    contacts = {
        (row["satellite_id"], row["ground_station"], i(row, "slot")): row
        for row in read_csv(data_dir / "downlink_windows.csv")
    }
    ingest_capacity = {
        (row["scenario_id"], row["disaster_region"], i(row, "slot")): f(row, "max_ingest_gb")
        for row in read_csv(data_dir / "region_ingest_capacity.csv")
    }
    quality = {
        (row["scenario_id"], row["request_id"]): row
        for row in read_csv(data_dir / "scenario_observation_quality.csv")
    }
    multipliers = {
        (row["scenario_id"], row["ground_station"], i(row, "slot")): f(row, "capacity_multiplier")
        for row in read_csv(data_dir / "scenario_downlink_multipliers.csv")
    }
    return {
        "config": config,
        "satellites": satellites,
        "stations": stations,
        "scenarios": scenarios,
        "requests": requests,
        "obs_windows": obs_windows,
        "contacts": contacts,
        "ingest_capacity": ingest_capacity,
        "quality": quality,
        "multipliers": multipliers,
    }


def parse_quantity(text: str, line_no: int, errors: list[str]) -> float:
    if not text:
        errors.append(f"Line {line_no}: quantity is required for downlink rows")
        return 0.0
    try:
        value = float(text)
    except Exception:
        errors.append(f"Line {line_no}: quantity must be numeric")
        return 0.0
    if not math.isfinite(value):
        errors.append(f"Line {line_no}: quantity must be finite")
        return 0.0
    if value <= EPS:
        errors.append(f"Line {line_no}: quantity must be positive")
        return 0.0
    return value


def parse_solution(solution_path: Path, data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    observations: dict[str, dict[str, Any]] = {}
    downlinks: dict[tuple[str, str, int, str, str], float] = defaultdict(float)
    seen_downlink_rows: set[tuple[str, str, int, str, str]] = set()

    with solution_path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return {}, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            if not any((row.get(col) or "").strip() for col in REQUIRED_COLUMNS):
                continue
            row_type = (row.get("row_type") or "").strip().lower()
            scenario_id = (row.get("scenario_id") or "").strip()
            satellite_id = (row.get("satellite_id") or "").strip()
            slot_text = (row.get("slot") or "").strip()
            request_id = (row.get("request_id") or "").strip()
            ground_station = (row.get("ground_station") or "").strip()
            mode = (row.get("mode") or "").strip().lower()
            quantity_text = (row.get("quantity") or "").strip()
            try:
                slot = int(float(slot_text))
            except Exception:
                errors.append(f"Line {line_no}: slot must be an integer")
                continue

            if row_type == "observe":
                if scenario_id or ground_station or quantity_text:
                    errors.append(f"Line {line_no}: observe rows must leave scenario_id, ground_station, and quantity blank")
                if mode != "image":
                    errors.append(f"Line {line_no}: observe rows must use mode=image")
                key = (satellite_id, request_id, slot)
                if key not in data["obs_windows"]:
                    errors.append(f"Line {line_no}: invalid observation window {key}")
                    continue
                if request_id in observations:
                    errors.append(f"Line {line_no}: request {request_id} is observed more than once")
                    continue
                observations[request_id] = {
                    "satellite_id": satellite_id,
                    "slot": slot,
                    "window": data["obs_windows"][key],
                    "line_no": line_no,
                }
            elif row_type == "downlink":
                if scenario_id not in data["scenarios"]:
                    errors.append(f"Line {line_no}: unknown scenario_id {scenario_id}")
                    continue
                if satellite_id not in data["satellites"]:
                    errors.append(f"Line {line_no}: unknown satellite_id {satellite_id}")
                    continue
                if ground_station not in data["stations"]:
                    errors.append(f"Line {line_no}: unknown ground_station {ground_station}")
                    continue
                if request_id not in data["requests"]:
                    errors.append(f"Line {line_no}: unknown request_id {request_id}")
                    continue
                if mode != "downlink":
                    errors.append(f"Line {line_no}: downlink rows must use mode=downlink")
                contact_key = (satellite_id, ground_station, slot)
                if contact_key not in data["contacts"]:
                    errors.append(f"Line {line_no}: invalid downlink contact {contact_key}")
                    continue
                quantity = parse_quantity(quantity_text, line_no, errors)
                key = (scenario_id, satellite_id, slot, ground_station, request_id)
                if key in seen_downlink_rows:
                    errors.append(f"Line {line_no}: duplicate downlink row for {key}")
                    continue
                seen_downlink_rows.add(key)
                downlinks[key] += quantity
            else:
                errors.append(f"Line {line_no}: row_type must be observe or downlink")

    return {"observations": observations, "downlinks": downlinks}, errors


def cvar_loss(losses: list[tuple[float, float]], alpha: float) -> float:
    tail_mass = max(1.0 - alpha, EPS)
    ordered = sorted(losses, key=lambda item: item[0])
    cumulative = 0.0
    total = 0.0
    remaining = tail_mass
    for loss, probability in ordered:
        next_cumulative = cumulative + probability
        if next_cumulative > alpha + EPS:
            mass = min(probability, next_cumulative - alpha, remaining)
            total += mass * loss
            remaining -= mass
            if remaining <= EPS:
                break
        cumulative = next_cumulative
    return total / tail_mass


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    horizon = int(config["planning_horizon_slots"])
    tol = float(config["quantity_tolerance"])
    parsed, errors = parse_solution(solution_path, data)
    if not parsed:
        return {"feasible": False, "errors": errors, "error_count": len(errors)}

    observations: dict[str, dict[str, Any]] = parsed["observations"]
    downlinks: dict[tuple[str, str, int, str, str], float] = parsed["downlinks"]
    requests = data["requests"]
    satellites = data["satellites"]
    scenarios = data["scenarios"]

    obs_by_sat_slot: dict[tuple[str, int], list[str]] = defaultdict(list)
    obs_by_sat: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for request_id, obs in observations.items():
        sat = obs["satellite_id"]
        slot = obs["slot"]
        obs_by_sat_slot[(sat, slot)].append(request_id)
        obs_by_sat[sat].append((slot, request_id))
    for key, rows in obs_by_sat_slot.items():
        if len(rows) > 1:
            errors.append(f"Satellite {key[0]} has multiple observations in slot {key[1]}")
    for sat, rows in obs_by_sat.items():
        if len(rows) > int(config["max_observations_per_satellite"]):
            errors.append(f"Satellite {sat} exceeds max observations")
        rows = sorted(rows)
        for (slot_a, req_a), (slot_b, req_b) in zip(rows, rows[1:]):
            win_a = observations[req_a]["window"]
            win_b = observations[req_b]["window"]
            if slot_b - slot_a <= 1 and "high" in {win_a["slew_class"], win_b["slew_class"]}:
                errors.append(f"Satellite {sat} needs a recovery slot between high-slew observations {req_a} and {req_b}")

    scenario_profits: dict[str, float] = {}
    scenario_delivered: dict[str, list[str]] = {}
    first_stage_cost = float(config["observation_fixed_cost"]) * len(observations)
    pair_ids = sorted({row["stereo_pair_id"] for row in requests.values() if row["stereo_pair_id"]})

    for sid, scenario in scenarios.items():
        contact_load: dict[tuple[str, str, int], float] = defaultdict(float)
        ingest_load: dict[tuple[str, int], float] = defaultdict(float)
        station_active: dict[tuple[str, int], set[str]] = defaultdict(set)
        sat_active_downlink: dict[tuple[str, int], bool] = defaultdict(bool)
        request_downlinked: dict[str, float] = defaultdict(float)
        request_downlinked_by_sat: dict[tuple[str, str], float] = defaultdict(float)

        for (row_sid, sat, slot, station, request_id), quantity in downlinks.items():
            if row_sid != sid:
                continue
            if request_id not in observations:
                errors.append(f"Scenario {sid}: request {request_id} is downlinked but was not observed")
                continue
            obs = observations[request_id]
            if obs["satellite_id"] != sat:
                errors.append(f"Scenario {sid}: request {request_id} was observed by {obs['satellite_id']} but downlinked by {sat}")
            if slot <= obs["slot"]:
                errors.append(f"Scenario {sid}: request {request_id} is downlinked before onboard data exists")
            if slot > i(requests[request_id], "deadline_slot"):
                errors.append(f"Scenario {sid}: request {request_id} is downlinked after its deadline")
            contact = data["contacts"][(sat, station, slot)]
            mult = data["multipliers"].get((sid, station, slot), 1.0)
            if mult <= EPS and quantity > tol:
                errors.append(f"Scenario {sid}: contact {sat}/{station}/{slot} is unavailable")
            contact_load[(sat, station, slot)] += quantity
            ingest_load[(requests[request_id]["disaster_region"], slot)] += quantity
            station_active[(station, slot)].add(sat)
            sat_active_downlink[(sat, slot)] = True
            request_downlinked[request_id] += quantity
            request_downlinked_by_sat[(sat, request_id)] += quantity

        for (sat, station, slot), quantity in contact_load.items():
            cap = f(data["contacts"][(sat, station, slot)], "base_capacity_gb") * data["multipliers"].get((sid, station, slot), 1.0)
            if quantity > cap + tol:
                errors.append(f"Scenario {sid}: contact {sat}/{station}/{slot} downlinks {quantity:.3f} GB above capacity {cap:.3f}")
        for (station, slot), active_sats in station_active.items():
            if len(active_sats) > i(data["stations"][station], "antenna_count"):
                errors.append(f"Scenario {sid}: station {station} uses {len(active_sats)} antennas in slot {slot}")
        for (sat, slot), active in sat_active_downlink.items():
            if active and obs_by_sat_slot.get((sat, slot)):
                errors.append(f"Scenario {sid}: satellite {sat} observes and downlinks in slot {slot}")
        for (sat, request_id), quantity in request_downlinked_by_sat.items():
            if quantity > f(requests[request_id], "data_gb") + tol:
                errors.append(f"Scenario {sid}: request {request_id} is over-downlinked by {sat}")
        for (region, slot), quantity in ingest_load.items():
            cap = data["ingest_capacity"].get((sid, region, slot), 0.0)
            if quantity > cap + tol:
                errors.append(f"Scenario {sid}: region {region} ingests {quantity:.3f} GB in slot {slot} above capacity {cap:.3f}")

        for sat, sat_row in satellites.items():
            memory = f(sat_row, "initial_memory_gb")
            energy = f(sat_row, "initial_energy_kwh")
            for slot in range(horizon):
                energy = min(f(sat_row, "energy_capacity_kwh"), energy + f(sat_row, "solar_recharge_kwh_per_slot"))
                for request_id in obs_by_sat_slot.get((sat, slot), []):
                    memory += f(requests[request_id], "data_gb")
                    energy -= f(observations[request_id]["window"], "energy_kwh")
                for (row_sid, row_sat, row_slot, _station, request_id), quantity in downlinks.items():
                    if row_sid == sid and row_sat == sat and row_slot == slot:
                        memory -= quantity
                        energy -= quantity * f(sat_row, "downlink_energy_kwh_per_gb")
                if memory > f(sat_row, "memory_capacity_gb") + tol:
                    errors.append(f"Scenario {sid}: satellite {sat} exceeds memory in slot {slot}")
                if memory < -tol:
                    errors.append(f"Scenario {sid}: satellite {sat} downlinks more data than onboard by slot {slot}")
                if energy < float(config["reserve_energy_kwh"]) - tol:
                    errors.append(f"Scenario {sid}: satellite {sat} violates reserve energy in slot {slot}")
            window = int(config["thermal_rolling_window_slots"])
            for start in range(horizon - window + 1):
                thermal = 0.0
                for slot in range(start, start + window):
                    for request_id in obs_by_sat_slot.get((sat, slot), []):
                        thermal += f(observations[request_id]["window"], "thermal_load")
                    for (row_sid, row_sat, row_slot, _station, _request_id), quantity in downlinks.items():
                        if row_sid == sid and row_sat == sat and row_slot == slot:
                            thermal += quantity * f(sat_row, "downlink_thermal_per_gb")
                if thermal > f(sat_row, "thermal_limit_rolling") + tol:
                    errors.append(
                        f"Scenario {sid}: satellite {sat} rolling thermal load {thermal:.3f} exceeds limit "
                        f"{f(sat_row, 'thermal_limit_rolling'):.3f} over slots {start}-{start + window - 1}"
                    )

        delivered: list[str] = []
        delivered_regions: set[str] = set()
        delivered_value = 0.0
        usable_value = 0.0
        usable_critical = 0
        delivered_critical = 0
        scenario_profit = 0.0
        for request_id, req in requests.items():
            quality = data["quality"][(sid, request_id)]
            usable = flag(quality, "usable")
            value = f(req, "mission_value") * f(quality, "value_multiplier")
            if usable:
                usable_value += value
                if flag(req, "critical"):
                    usable_critical += 1
            is_delivered = (
                request_id in observations
                and usable
                and request_downlinked.get(request_id, 0.0) + tol >= f(req, "data_gb")
            )
            if is_delivered:
                delivered.append(request_id)
                delivered_regions.add(req["disaster_region"])
                delivered_value += value
                scenario_profit += value
                if flag(req, "critical"):
                    delivered_critical += 1
            elif usable and flag(req, "critical"):
                scenario_profit -= float(config["unmet_critical_penalty"])

        for pair_id in pair_ids:
            pair_requests = [rid for rid, row in requests.items() if row["stereo_pair_id"] == pair_id]
            if pair_requests and all(rid in delivered for rid in pair_requests):
                scenario_profit += float(config["stereo_pair_bonus"])

        scenario_downlink_cost = sum(
            quantity * float(config["downlink_cost_per_gb"])
            for (row_sid, *_), quantity in downlinks.items()
            if row_sid == sid
        )
        scenario_profit -= scenario_downlink_cost
        scenario_delivered[sid] = delivered

        if usable_critical:
            critical_fraction = delivered_critical / usable_critical
            if critical_fraction + EPS < float(config["minimum_critical_delivery_fraction"]):
                errors.append(f"Scenario {sid}: critical delivery fraction {critical_fraction:.3f} is below floor")
        if len(delivered_regions) < int(config["minimum_regions_delivered_per_scenario"]):
            errors.append(f"Scenario {sid}: delivered regions {len(delivered_regions)} below required floor")
        if usable_value > EPS:
            delivered_fraction = delivered_value / usable_value
            if delivered_fraction + EPS < float(config["minimum_delivered_value_fraction"]):
                errors.append(f"Scenario {sid}: delivered usable value fraction {delivered_fraction:.3f} is below floor")
        scenario_profits[sid] = scenario_profit

    expected_profit = sum(f(scenarios[sid], "probability") * scenario_profits[sid] for sid in scenarios) - first_stage_cost
    losses = [
        (max(0.0, f(scenarios[sid], "target_profit") - scenario_profits[sid]), f(scenarios[sid], "probability"))
        for sid in scenarios
    ]
    tail_loss = cvar_loss(losses, float(config["tail_risk_alpha"]))
    profit = expected_profit - float(config["tail_risk_weight"]) * tail_loss
    feasible = not errors
    return {
        "feasible": feasible,
        "errors": errors[:200],
        "error_count": len(errors),
        "profit": profit if feasible else None,
        "expected_profit": expected_profit if feasible else None,
        "tail_loss": tail_loss if feasible else None,
        "first_stage_observation_count": len(observations),
        "scenario_profits": scenario_profits,
        "scenario_delivered_counts": {sid: len(rows) for sid, rows in scenario_delivered.items()},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate a satellite disaster-response downlink solution.")
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    args = parser.parse_args()
    print(json.dumps(validate_and_score(args.solution, args.env_dir), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
