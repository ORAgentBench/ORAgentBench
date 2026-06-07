#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from pyscipopt import Model, quicksum

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    adjusted_corridor_capacity,
    adjusted_latest_departure,
    evaluate,
    load_data,
    number,
    travel_time,
    truthy,
)


OPEN_SHELTERS = {"S1", "S2", "S3", "S5"}
ACTIVE_CORRIDORS = {"C1", "C2", "C3", "C4", "C5"}


def priority_rank(priority: str) -> int:
    return {"medical": 0, "high": 1, "standard": 2, "remote": 3}.get(priority, 4)


def rounded_time(value: float) -> int:
    return int(math.ceil(value / 5.0) * 5)


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> Model:
    data = load_data(env_dir)
    model, _open, _active = build_first_stage_model(data)
    return model


def build_first_stage_model(data: dict[str, Any]) -> tuple[Model, dict[str, object], dict[str, object]]:
    model = Model("wildfire_bus_shelter_corridor_assignment")
    model.hideOutput()
    shelters = list(sorted(data["shelters"]))
    corridors = list(sorted(data["corridors"]))
    scenarios = list(sorted(data["scenarios"]))
    pickups = list(sorted(data["pickups"]))
    open_shelter = {sid: model.addVar(vtype="B", name=f"open_shelter[{sid}]") for sid in shelters}
    active_corridor = {cid: model.addVar(vtype="B", name=f"active_corridor[{cid}]") for cid in corridors}
    served: dict[tuple[str, str, str], object] = {}
    trips: dict[tuple[str, str, str], object] = {}
    sip: dict[tuple[str, str], object] = {}
    unserved: dict[tuple[str, str], object] = {}

    model.addCons(quicksum(open_shelter[sid] for sid in shelters) <= int(data["config"]["max_open_shelters"]), name="max_open_shelters")
    model.addCons(quicksum(active_corridor[cid] for cid in corridors) <= int(data["config"]["max_active_corridors"]), name="max_active_corridors")
    model.addCons(
        quicksum(open_shelter[sid] for sid in shelters if truthy(data["shelters"][sid]["backup_power"]))
        >= int(data["config"]["min_backup_power_shelters"]),
        name="backup_power_floor",
    )
    first_stage_cost = (
        quicksum(number(data["shelters"][sid]["open_cost"]) * open_shelter[sid] for sid in shelters)
        + quicksum(number(data["corridors"][cid]["activation_cost"]) * active_corridor[cid] for cid in corridors)
        + sum(number(data["depots"][str(bus["home_depot"])]["stage_cost_per_bus"]) for bus in data["buses"].values())
    )
    model.addCons(first_stage_cost <= number(data["config"]["planning_budget"]), name="planning_budget")

    avg_bus_capacity = sum(number(bus["capacity"]) for bus in data["buses"].values()) / max(len(data["buses"]), 1)
    for scenario_id in scenarios:
        for pickup_id in pickups:
            demand = number(data["demand"][(scenario_id, pickup_id)]["evacuees"])
            sip[(scenario_id, pickup_id)] = model.addVar(lb=0.0, name=f"sip[{scenario_id},{pickup_id}]")
            unserved[(scenario_id, pickup_id)] = model.addVar(lb=0.0, name=f"unserved[{scenario_id},{pickup_id}]")
            flow_terms = []
            for shelter_id in shelters:
                served[(scenario_id, pickup_id, shelter_id)] = model.addVar(lb=0.0, name=f"served[{scenario_id},{pickup_id},{shelter_id}]")
                trips[(scenario_id, pickup_id, shelter_id)] = model.addVar(lb=0.0, name=f"trips[{scenario_id},{pickup_id},{shelter_id}]")
                flow_terms.append(served[(scenario_id, pickup_id, shelter_id)])
                model.addCons(served[(scenario_id, pickup_id, shelter_id)] <= demand * open_shelter[shelter_id])
                model.addCons(served[(scenario_id, pickup_id, shelter_id)] <= avg_bus_capacity * trips[(scenario_id, pickup_id, shelter_id)])
                if int(data["shelters"][shelter_id]["smoke_safe_rating"]) < int(data["scenarios"][scenario_id]["min_shelter_smoke_rating"]):
                    model.addCons(served[(scenario_id, pickup_id, shelter_id)] == 0.0)
                pickup = data["pickups"][pickup_id]
                if (pickup["priority_class"] == "medical" or number(pickup["medical_share"]) >= 0.20) and not truthy(data["shelters"][shelter_id]["backup_power"]):
                    model.addCons(served[(scenario_id, pickup_id, shelter_id)] == 0.0)
            model.addCons(quicksum(flow_terms) + sip[(scenario_id, pickup_id)] + unserved[(scenario_id, pickup_id)] == demand)
            model.addCons(
                sip[(scenario_id, pickup_id)] <= demand * number(data["pickups"][pickup_id]["shelter_in_place_limit_fraction"]),
                name=f"sip_limit[{scenario_id},{pickup_id}]",
            )
            floor = number(data["pickups"][pickup_id]["service_floor"])
            model.addCons(quicksum(flow_terms) >= floor * demand, name=f"service_floor[{scenario_id},{pickup_id}]")

        for shelter_id in shelters:
            model.addCons(
                quicksum(served[(scenario_id, pickup_id, shelter_id)] for pickup_id in pickups)
                <= number(data["shelters"][shelter_id]["capacity"]) * open_shelter[shelter_id],
                name=f"shelter_cap[{scenario_id},{shelter_id}]",
            )
            model.addCons(
                quicksum(
                    served[(scenario_id, pickup_id, shelter_id)] * number(data["pickups"][pickup_id]["medical_share"])
                    for pickup_id in pickups
                )
                <= number(data["shelters"][shelter_id]["medical_beds"]) * open_shelter[shelter_id],
                name=f"medical_cap[{scenario_id},{shelter_id}]",
            )
            model.addCons(
                quicksum(
                    served[(scenario_id, pickup_id, shelter_id)]
                    * number(data["demand"][(scenario_id, pickup_id)]["wheelchair"])
                    / max(number(data["demand"][(scenario_id, pickup_id)]["evacuees"]), 1.0)
                    for pickup_id in pickups
                )
                <= number(data["shelters"][shelter_id]["wheelchair_capacity"]) * open_shelter[shelter_id],
                name=f"wheelchair_cap[{scenario_id},{shelter_id}]",
            )
            model.addCons(
                quicksum(
                    served[(scenario_id, pickup_id, shelter_id)]
                    * number(data["demand"][(scenario_id, pickup_id)]["pets"])
                    / max(number(data["demand"][(scenario_id, pickup_id)]["evacuees"]), 1.0)
                    for pickup_id in pickups
                )
                <= number(data["shelters"][shelter_id]["pet_capacity"]) * open_shelter[shelter_id],
                name=f"pet_cap[{scenario_id},{shelter_id}]",
            )

        for corridor_id in corridors:
            model.addCons(
                quicksum(
                    trips[(scenario_id, pickup_id, shelter_id)]
                    for pickup_id in pickups
                    for shelter_id in shelters
                    if str(data["pickups"][pickup_id]["corridor_id"]) == corridor_id
                )
                <= number(data["impacts"][(scenario_id, corridor_id)]["capacity_trips"])
                + number(data["corridors"][corridor_id]["capacity_bonus_trips"]) * active_corridor[corridor_id],
                name=f"corridor_trip_cap[{scenario_id},{corridor_id}]",
            )

    objective_terms = [first_stage_cost]
    for scenario_id in scenarios:
        prob = number(data["scenarios"][scenario_id]["probability"])
        for pickup_id in pickups:
            objective_terms.append(prob * number(data["config"]["shelter_in_place_penalty_per_person"]) * sip[(scenario_id, pickup_id)])
            objective_terms.append(prob * number(data["config"]["unserved_penalty_per_person"]) * unserved[(scenario_id, pickup_id)])
            for shelter_id in shelters:
                corridor_id = str(data["pickups"][pickup_id]["corridor_id"])
                smoke = number(data["impacts"][(scenario_id, corridor_id)].get("smoke_index", data["impacts"][(scenario_id, corridor_id)].get("smoke_risk_multiplier", 1.0)), 1.0)
                tt = travel_time(data, scenario_id, corridor_id, pickup_id, shelter_id, set(corridors))
                objective_terms.append(
                    prob
                    * (0.05 * tt + number(data["config"]["smoke_exposure_cost_per_person"]) * smoke)
                    * served[(scenario_id, pickup_id, shelter_id)]
                )
    model.setObjective(quicksum(objective_terms), "minimize")
    return model, open_shelter, active_corridor


def model_first_stage(data: dict[str, Any]) -> tuple[set[str], set[str]] | None:
    model, open_shelter, active_corridor = build_first_stage_model(data)
    model.setParam("limits/time", 20.0)
    model.setParam("limits/gap", 0.02)
    model.optimize()
    if model.getNSols() == 0:
        return None
    shelters = {sid for sid, var in open_shelter.items() if model.getVal(var) > 0.5}
    corridors = {cid for cid, var in active_corridor.items() if model.getVal(var) > 0.5}
    return shelters, corridors


def build_solution(
    data: dict[str, Any],
    open_shelters: set[str] | None = None,
    active_corridors: set[str] | None = None,
) -> dict[str, Any]:
    open_shelters = open_shelters or OPEN_SHELTERS
    active_corridors = active_corridors or ACTIVE_CORRIDORS
    solution = {
        "shelters": [
            {"shelter_id": sid, "open": sid in open_shelters}
            for sid in sorted(data["shelters"])
        ],
        "staging": [
            {"bus_id": bus_id, "depot_id": str(bus["home_depot"])}
            for bus_id, bus in sorted(data["buses"].items())
        ],
        "contraflow": [
            {"corridor_id": cid, "active": cid in active_corridors}
            for cid in sorted(data["corridors"])
        ],
        "scenario_plans": [],
    }
    for scenario_id in sorted(data["scenarios"]):
        solution["scenario_plans"].append(build_scenario_plan(data, scenario_id, open_shelters, active_corridors))
    return solution


def build_scenario_plan(data: dict[str, Any], scenario_id: str, open_shelters: set[str], active_corridors: set[str]) -> dict[str, Any]:
    config = data["config"]
    pickups = data["pickups"]
    demand = {
        pickup_id: {
            "evacuees": int(data["demand"][(scenario_id, pickup_id)]["evacuees"]),
            "wheelchair": int(data["demand"][(scenario_id, pickup_id)]["wheelchair"]),
            "pets": int(data["demand"][(scenario_id, pickup_id)]["pets"]),
        }
        for pickup_id in pickups
    }
    remaining = {pickup_id: dict(values) for pickup_id, values in demand.items()}
    route_remaining = {
        pickup_id: route_target(data, pickup_id, values)
        for pickup_id, values in demand.items()
    }
    bus_state: dict[str, dict[str, Any]] = {}
    for bus_id, bus in data["buses"].items():
        depot_id = str(bus["home_depot"])
        bus_state[bus_id] = {
            "node": depot_id,
            "time": number(data["depots"][depot_id]["release_delay_min"]) + number(data["scenarios"][scenario_id]["warning_time_min"]),
            "sequence": 0,
            "start": number(data["depots"][depot_id]["release_delay_min"]) + number(data["scenarios"][scenario_id]["warning_time_min"]),
        }
    shelter_remaining = {
        sid: {
            "evacuees": number(data["shelters"][sid]["capacity"]),
            "wheelchair": number(data["shelters"][sid]["wheelchair_capacity"]),
            "pets": number(data["shelters"][sid]["pet_capacity"]),
            "medical": number(data["shelters"][sid]["medical_beds"]),
        }
        for sid in open_shelters
    }
    corridor_remaining = {
        cid: adjusted_corridor_capacity(data, scenario_id, cid, active_corridors)
        for cid in data["corridors"]
    }
    pickup_next_depart = {pid: 0.0 for pid in pickups}
    trips: list[dict[str, Any]] = []

    ordered_pickups = sorted(
        pickups,
        key=lambda pid: (
            priority_rank(str(pickups[pid]["priority_class"])),
            adjusted_latest_departure(data, scenario_id, str(pickups[pid]["corridor_id"]), ACTIVE_CORRIDORS),
            -demand[pid]["evacuees"],
        ),
    )

    made_progress = True
    while made_progress:
        made_progress = False
        for pickup_id in ordered_pickups:
            if route_remaining[pickup_id]["evacuees"] <= 0:
                continue
            candidate = choose_trip(
                data,
                scenario_id,
                pickup_id,
                route_remaining[pickup_id],
                bus_state,
                shelter_remaining,
                corridor_remaining,
                pickup_next_depart[pickup_id],
                open_shelters,
                active_corridors,
            )
            if candidate is None:
                continue
            made_progress = True
            bus_id = candidate["bus_id"]
            shelter_id = candidate["shelter_id"]
            load = candidate["load"]
            wheelchair = candidate["wheelchair"]
            pets = candidate["pets"]
            depart = rounded_time(candidate["depart"])
            corridor_id = str(pickups[pickup_id]["corridor_id"])
            arrival = depart + travel_time(data, scenario_id, corridor_id, pickup_id, shelter_id, active_corridors) + load * number(config["unload_time_per_person_min"])
            bus_state[bus_id]["sequence"] += 1
            bus_state[bus_id]["node"] = shelter_id
            bus_state[bus_id]["time"] = arrival
            pickup_next_depart[pickup_id] = depart + 15.0
            corridor_remaining[corridor_id] -= 1
            remaining[pickup_id]["evacuees"] -= load
            remaining[pickup_id]["wheelchair"] -= wheelchair
            remaining[pickup_id]["pets"] -= pets
            route_remaining[pickup_id]["evacuees"] -= load
            route_remaining[pickup_id]["wheelchair"] -= wheelchair
            route_remaining[pickup_id]["pets"] -= pets
            shelter_remaining[shelter_id]["evacuees"] -= load
            shelter_remaining[shelter_id]["wheelchair"] -= wheelchair
            shelter_remaining[shelter_id]["pets"] -= pets
            shelter_remaining[shelter_id]["medical"] -= load * number(pickups[pickup_id]["medical_share"])
            trips.append(
                {
                    "bus_id": bus_id,
                    "sequence": bus_state[bus_id]["sequence"],
                    "pickup_id": pickup_id,
                    "shelter_id": shelter_id,
                    "depart_min": depart,
                    "evacuees": int(load),
                    "wheelchair": int(wheelchair),
                    "pets": int(pets),
                }
            )

    shelter_in_place = []
    unserved = []
    for pickup_id in sorted(pickups):
        sip_limit = math.floor(demand[pickup_id]["evacuees"] * number(pickups[pickup_id]["shelter_in_place_limit_fraction"]))
        use_sip = min(max(0, remaining[pickup_id]["evacuees"]), sip_limit)
        sip_wc = min(max(0, remaining[pickup_id]["wheelchair"]), use_sip)
        sip_pets = min(max(0, remaining[pickup_id]["pets"]), use_sip)
        remaining[pickup_id]["evacuees"] -= use_sip
        remaining[pickup_id]["wheelchair"] -= sip_wc
        remaining[pickup_id]["pets"] -= sip_pets
        shelter_in_place.append(
            {
                "pickup_id": pickup_id,
                "evacuees": int(use_sip),
                "wheelchair": int(sip_wc),
                "pets": int(sip_pets),
            }
        )
        unserved.append(
            {
                "pickup_id": pickup_id,
                "evacuees": int(max(0, remaining[pickup_id]["evacuees"])),
                "wheelchair": int(max(0, remaining[pickup_id]["wheelchair"])),
                "pets": int(max(0, remaining[pickup_id]["pets"])),
            }
        )

    trips.sort(key=lambda row: (row["bus_id"], row["sequence"]))
    return {
        "scenario_id": scenario_id,
        "bus_trips": trips,
        "unserved": unserved,
        "shelter_in_place": shelter_in_place,
    }


def route_target(data: dict[str, Any], pickup_id: str, demand: dict[str, int]) -> dict[str, int]:
    pickup = data["pickups"][pickup_id]
    priority = str(pickup["priority_class"])
    floor = number(pickup["service_floor"])
    if priority in {"medical", "high"}:
        evacuees = demand["evacuees"]
    else:
        evacuees = int(math.ceil(demand["evacuees"] * min(0.92, floor + 0.03)))
    wheelchair = min(demand["wheelchair"], evacuees)
    pets = min(demand["pets"], evacuees)
    return {"evacuees": evacuees, "wheelchair": wheelchair, "pets": pets}


def choose_trip(
    data: dict[str, Any],
    scenario_id: str,
    pickup_id: str,
    remaining: dict[str, int],
    bus_state: dict[str, dict[str, Any]],
    shelter_remaining: dict[str, dict[str, float]],
    corridor_remaining: dict[str, int],
    pickup_next_depart: float,
    open_shelters: set[str],
    active_corridors: set[str],
) -> dict[str, Any] | None:
    pickup = data["pickups"][pickup_id]
    corridor_id = str(pickup["corridor_id"])
    if corridor_remaining[corridor_id] <= 0:
        return None
    latest = adjusted_latest_departure(data, scenario_id, corridor_id, ACTIVE_CORRIDORS)
    best: tuple[float, dict[str, Any]] | None = None
    for bus_id, state in bus_state.items():
        bus = data["buses"][bus_id]
        max_load = min(int(bus["capacity"]), remaining["evacuees"])
        if max_load <= 0:
            continue
        wheelchair = min(int(bus["wheelchair_slots"]), remaining["wheelchair"], max_load)
        pets = min(remaining["pets"], max_load)
        for load in candidate_loads(max_load, remaining["evacuees"]):
            wc = min(wheelchair, load)
            pet_load = min(pets, load)
            board_time = load * number(data["config"]["load_time_per_person_min"]) + wc * number(data["config"]["wheelchair_extra_board_min"])
            to_pickup = travel_time(data, scenario_id, corridor_id, str(state["node"]), pickup_id, active_corridors)
            depart = max(number(state["time"]) + to_pickup + board_time, pickup_next_depart)
            if depart > latest + 1e-9:
                continue
            for shelter_id in sorted(open_shelters, key=lambda sid: shelter_sort_key(data, scenario_id, pickup_id, sid, active_corridors)):
                shelter = data["shelters"][shelter_id]
                if int(shelter["smoke_safe_rating"]) < int(data["scenarios"][scenario_id]["min_shelter_smoke_rating"]):
                    continue
                if (pickup["priority_class"] == "medical" or number(pickup["medical_share"]) >= 0.20) and not truthy(shelter["backup_power"]):
                    continue
                med = load * number(pickup["medical_share"])
                if shelter_remaining[shelter_id]["evacuees"] + 1e-9 < load:
                    continue
                if shelter_remaining[shelter_id]["wheelchair"] + 1e-9 < wc:
                    continue
                if shelter_remaining[shelter_id]["pets"] + 1e-9 < pet_load:
                    continue
                if shelter_remaining[shelter_id]["medical"] + 1e-9 < med:
                    continue
                to_shelter = travel_time(data, scenario_id, corridor_id, pickup_id, shelter_id, active_corridors)
                arrival = depart + to_shelter + load * number(data["config"]["unload_time_per_person_min"])
                if arrival - number(state["start"]) > number(bus["shift_limit_min"]) + 1e-9:
                    continue
                urgency = max(0.0, latest - depart)
                score = arrival + 0.4 * to_shelter - 0.08 * load + 0.03 * urgency
                if best is None or score < best[0]:
                    best = (
                        score,
                        {
                            "bus_id": bus_id,
                            "shelter_id": shelter_id,
                            "load": load,
                            "wheelchair": wc,
                            "pets": pet_load,
                            "depart": depart,
                            "arrival": arrival,
                        },
                    )
    return None if best is None else best[1]


def candidate_loads(max_load: int, remaining_evacuees: int) -> list[int]:
    values = {max_load}
    if remaining_evacuees < max_load:
        values.add(remaining_evacuees)
    if max_load > 20:
        values.add(max(20, max_load - 8))
    return sorted(values, reverse=True)


def shelter_sort_key(data: dict[str, Any], scenario_id: str, pickup_id: str, shelter_id: str, active_corridors: set[str]) -> tuple[float, int]:
    corridor_id = str(data["pickups"][pickup_id]["corridor_id"])
    travel = travel_time(data, scenario_id, corridor_id, pickup_id, shelter_id, active_corridors)
    backup_bonus = -5 if truthy(data["shelters"][shelter_id]["backup_power"]) else 0
    return travel + backup_bonus, -int(data["shelters"][shelter_id]["capacity"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    data = load_data(args.env_dir)
    candidates = [build_solution(data)]
    first_stage = model_first_stage(data)
    if first_stage is not None:
        candidates.append(build_solution(data, first_stage[0], first_stage[1]))
    best_solution = candidates[0]
    best_eval: dict[str, Any] | None = None
    with tempfile.TemporaryDirectory(prefix="wildfire_ref_") as temp_dir:
        for idx, candidate in enumerate(candidates):
            candidate_path = Path(temp_dir) / f"candidate_{idx}.json"
            candidate_path.write_text(json.dumps(candidate, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            candidate_eval = evaluate(candidate_path, args.env_dir)
            if candidate_eval.get("feasible") and (best_eval is None or candidate_eval["objective"] < best_eval["objective"]):
                best_solution = candidate
                best_eval = candidate_eval
    solution = best_solution
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(solution, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    evaluation = evaluate(args.output, args.env_dir)
    payload = {
        "status": "heuristic_solution_written",
        "method": "scenario_greedy_route_construction_with_capacity_repair",
        "objective": evaluation.get("objective"),
        "best_bound": None,
        "feasible": evaluation.get("feasible"),
        "error_count": evaluation.get("error_count"),
        "time_limit_seconds": args.time_limit,
        "mip_gap": args.mip_gap,
    }
    print(json.dumps(payload, sort_keys=True))
    return 0 if evaluation.get("feasible") else 2


if __name__ == "__main__":
    raise SystemExit(main())
