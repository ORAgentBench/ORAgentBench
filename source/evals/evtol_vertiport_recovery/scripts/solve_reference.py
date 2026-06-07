#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import csv
import json
import math
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    f,
    i,
    load_data,
    route_duration,
    route_energy,
    validate_and_score,
)


EPS = 1e-6


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> Model:
    data = load_data(env_dir)
    model, _accept, _x = build_acceptance_model(data)
    return model


def build_acceptance_model(data) -> tuple[Model, dict[str, object], dict[tuple[str, str, str, int], object]]:
    model = Model("evtol_robust_request_acceptance_assignment")
    model.hideOutput()
    scenarios = list(sorted(data["scenarios"]))
    requests = list(sorted(data["requests"]))
    aircraft_ids = list(sorted(data["aircraft"]))
    accept = {rid: model.addVar(vtype="B", name=f"accept[{rid}]") for rid in requests}
    x: dict[tuple[str, str, str, int], object] = {}

    for scenario_id in scenarios:
        for request_id in requests:
            request = data["requests"][request_id]
            for aircraft_id in aircraft_ids:
                aircraft = data["aircraft"][aircraft_id]
                if f(request, "passengers") > f(aircraft, "seat_capacity") + EPS:
                    continue
                origin, destination = request["origin"], request["destination"]
                if (origin, destination) not in data["routes"]:
                    continue
                if int(float(data["route_availability"][(scenario_id, origin, destination)]["open"])) != 1:
                    continue
                duration = route_duration(data, scenario_id, origin, destination)
                availability = data["aircraft_availability"][(scenario_id, aircraft_id)]
                earliest = max(i(request, "earliest_slot"), i(availability, "release_slot"))
                latest = min(i(request, "latest_depart_slot"), int(data["config"]["planning_horizon_slots"]) - duration)
                for start in range(earliest, latest + 1):
                    x[(scenario_id, request_id, aircraft_id, start)] = model.addVar(
                        vtype="B", name=f"assign[{scenario_id},{request_id},{aircraft_id},{start}]"
                    )

    for request_id in requests:
        for scenario_id in scenarios:
            model.addCons(
                quicksum(
                    var
                    for (sid, rid, _aid, _start), var in x.items()
                    if sid == scenario_id and rid == request_id
                )
                == accept[request_id],
                name=f"serve_if_accepted[{scenario_id},{request_id}]",
            )

    total_passengers = sum(f(row, "passengers") for row in data["requests"].values())
    model.addCons(
        quicksum(f(data["requests"][rid], "passengers") * accept[rid] for rid in requests)
        >= float(data["config"]["minimum_accepted_passenger_fraction"]) * total_passengers,
        name="global_service_floor",
    )
    medical_total = sum(f(row, "passengers") for row in data["requests"].values() if row["priority_class"] == "medical")
    model.addCons(
        quicksum(f(data["requests"][rid], "passengers") * accept[rid] for rid in requests if data["requests"][rid]["priority_class"] == "medical")
        >= float(data["config"]["minimum_medical_accepted_fraction"]) * medical_total,
        name="medical_service_floor",
    )
    model.addCons(
        quicksum(f(data["requests"][rid], "passengers") * accept[rid] for rid in requests if data["requests"][rid]["market"] == "airport")
        >= float(data["config"]["minimum_airport_accepted_passengers"]),
        name="airport_service_floor",
    )
    model.addCons(
        quicksum(
            1.0 - accept[rid]
            for rid in requests
            if data["requests"][rid]["priority_class"] in {"airport", "medical"}
        )
        <= int(data["config"]["maximum_declined_priority_requests"]),
        name="priority_decline_limit",
    )
    for origin, floor in data["origin_floors"].items():
        model.addCons(
            quicksum(f(data["requests"][rid], "passengers") * accept[rid] for rid in requests if data["requests"][rid]["origin"] == origin)
            >= floor,
            name=f"origin_floor[{origin}]",
        )
    for group_id, rows in data["request_groups"].items():
        group_requests = [row["request_id"] for row in rows if row["request_id"] in accept]
        for left, right in zip(group_requests, group_requests[1:]):
            model.addCons(accept[left] == accept[right], name=f"group_accept[{group_id},{left},{right}]")

    for scenario_id in scenarios:
        horizon = int(data["config"]["planning_horizon_slots"])
        for aircraft_id in aircraft_ids:
            availability = data["aircraft_availability"][(scenario_id, aircraft_id)]
            usable_energy = f(data["aircraft"][aircraft_id], "initial_soc_kwh") * f(availability, "soc_derate") - float(data["config"]["reserve_soc_kwh"])
            model.addCons(
                quicksum(
                    route_energy(data, scenario_id, data["requests"][rid]["origin"], data["requests"][rid]["destination"]) * var
                    for (sid, rid, aid, _start), var in x.items()
                    if sid == scenario_id and aid == aircraft_id
                )
                <= max(0.0, usable_energy),
                name=f"soc_budget[{scenario_id},{aircraft_id}]",
            )
            for slot in range(horizon):
                model.addCons(
                    quicksum(
                        var
                        for (sid, rid, aid, start), var in x.items()
                        if sid == scenario_id
                        and aid == aircraft_id
                        and start <= slot < start + route_duration(data, scenario_id, data["requests"][rid]["origin"], data["requests"][rid]["destination"])
                    )
                    <= 1.0,
                    name=f"aircraft_time[{scenario_id},{aircraft_id},{slot}]",
                )

        for vertiport_id, vertiport in data["vertiports"].items():
            for slot in range(horizon):
                departing = [
                    var
                    for (sid, rid, _aid, start), var in x.items()
                    if sid == scenario_id and data["requests"][rid]["origin"] == vertiport_id and start == slot
                ]
                arriving = [
                    var
                    for (sid, rid, _aid, start), var in x.items()
                    if sid == scenario_id
                    and data["requests"][rid]["destination"] == vertiport_id
                    and start + route_duration(data, scenario_id, data["requests"][rid]["origin"], data["requests"][rid]["destination"]) - 1 == slot
                ]
                if departing or arriving:
                    model.addCons(
                        quicksum(departing + arriving) <= f(vertiport, "pad_count"),
                        name=f"pad_cap[{scenario_id},{vertiport_id},{slot}]",
                    )
        corridor_ids = sorted({row["corridor_id"] for row in data["routes"].values()})
        for corridor_id in corridor_ids:
            for slot in range(horizon):
                terms = []
                cap = None
                for (sid, rid, _aid, start), var in x.items():
                    if sid != scenario_id:
                        continue
                    request = data["requests"][rid]
                    route = data["routes"][(request["origin"], request["destination"])]
                    duration = route_duration(data, scenario_id, request["origin"], request["destination"])
                    if route["corridor_id"] == corridor_id and start <= slot < start + duration:
                        terms.append(var)
                        cap = f(route, "corridor_capacity_per_slot")
                if terms:
                    model.addCons(quicksum(terms) <= cap, name=f"corridor_cap[{scenario_id},{corridor_id},{slot}]")
        for vertiport_id, vertiport in data["vertiports"].items():
            for period in {row["period"] for row in data["time_slots"].values()}:
                quota_key = "departure_noise_quota_evening" if period == "evening" else "departure_noise_quota_day"
                terms = []
                for (sid, rid, aid, start), var in x.items():
                    if sid != scenario_id:
                        continue
                    request = data["requests"][rid]
                    if request["origin"] != vertiport_id or data["time_slots"][start]["period"] != period:
                        continue
                    route = data["routes"][(request["origin"], request["destination"])]
                    terms.append(f(route, "noise_points") * f(data["aircraft"][aid], "noise_class") * var)
                if terms:
                    model.addCons(quicksum(terms) <= f(vertiport, quota_key), name=f"noise_cap[{scenario_id},{vertiport_id},{period}]")

    objective_terms = []
    for request_id in requests:
        request = data["requests"][request_id]
        objective_terms.append((f(request, "fare_per_passenger") * f(request, "passengers") + f(request, "decline_penalty")) * accept[request_id])
        for scenario_id in scenarios:
            probability = f(data["scenarios"][scenario_id], "probability")
            for (sid, rid, _aid, start), var in x.items():
                if sid != scenario_id or rid != request_id:
                    continue
                route = data["routes"][(request["origin"], request["destination"])]
                delay = max(0, start - i(request, "earliest_slot"))
                objective_terms.append(
                    -probability
                    * (f(route, "operating_cost") + delay * f(request, "passengers") * float(data["config"]["delay_penalty_per_passenger_slot"]))
                    * var
                )
    model.setObjective(quicksum(objective_terms), "maximize")
    return model, accept, x


def model_guided_request_order(data) -> list[str] | None:
    model, accept, _x = build_acceptance_model(data)
    model.setParam("limits/time", 20.0)
    model.setParam("limits/gap", 0.03)
    model.optimize()
    if model.getNSols() == 0:
        return None
    selected = {rid for rid, var in accept.items() if model.getVal(var) > 0.5}
    return sorted(
        data["requests"],
        key=lambda rid: (
            0 if rid in selected else 1,
            request_priority(data["requests"][rid]),
            rid,
        ),
    )


class ScenarioState:
    def __init__(self, data, scenario_id: str):
        self.data = data
        self.scenario_id = scenario_id
        self.horizon = int(data["config"]["planning_horizon_slots"])
        self.slot_hours = float(data["config"]["slot_minutes"]) / 60.0
        self.aircraft = {}
        for aircraft_id, row in data["aircraft"].items():
            availability = data["aircraft_availability"][(scenario_id, aircraft_id)]
            self.aircraft[aircraft_id] = {
                "location": row["home_vertiport"],
                "ready": i(availability, "release_slot"),
                "soc": f(row, "initial_soc_kwh") * f(availability, "soc_derate"),
            }
        self.pad = {}
        self.corridor = {}
        self.charger = {}
        self.grid = {}
        self.noise = {}
        self.actions = []

    def clone(self):
        return copy.deepcopy(self)

    def _get(self, table, key):
        return table.get(key, 0.0)

    def can_route(self, origin: str, destination: str) -> bool:
        if (origin, destination) not in self.data["routes"]:
            return False
        avail = self.data["route_availability"][(self.scenario_id, origin, destination)]
        return int(float(avail["open"])) == 1

    def can_add_flight_like(self, aircraft_id: str, origin: str, destination: str, start: int) -> tuple[bool, str, int, float]:
        if not self.can_route(origin, destination):
            return False, "route closed", start, 0.0
        aircraft_state = self.aircraft[aircraft_id]
        aircraft = self.data["aircraft"][aircraft_id]
        if aircraft_state["location"] != origin:
            return False, "wrong location", start, 0.0
        if start < aircraft_state["ready"]:
            return False, "aircraft not ready", start, 0.0
        duration = route_duration(self.data, self.scenario_id, origin, destination)
        end = start + duration
        if end > self.horizon:
            return False, "past horizon", end, 0.0
        energy = route_energy(self.data, self.scenario_id, origin, destination)
        if aircraft_state["soc"] - energy < float(self.data["config"]["reserve_soc_kwh"]) - EPS:
            return False, "battery reserve", end, energy
        route = self.data["routes"][(origin, destination)]
        dep_key = (origin, start)
        arr_key = (destination, max(end - 1, start))
        if self._get(self.pad, dep_key) + 1 > f(self.data["vertiports"][origin], "pad_count") + EPS:
            return False, "origin pad", end, energy
        if self._get(self.pad, arr_key) + 1 > f(self.data["vertiports"][destination], "pad_count") + EPS:
            return False, "destination pad", end, energy
        for slot in range(start, end):
            ckey = (route["corridor_id"], slot)
            if self._get(self.corridor, ckey) + 1 > f(route, "corridor_capacity_per_slot") + EPS:
                return False, "corridor", end, energy
        period = self.data["time_slots"][start]["period"]
        nkey = (origin, period)
        quota_key = "departure_noise_quota_evening" if period == "evening" else "departure_noise_quota_day"
        noise = f(route, "noise_points") * f(aircraft, "noise_class")
        if self._get(self.noise, nkey) + noise > f(self.data["vertiports"][origin], quota_key) + EPS:
            return False, "noise", end, energy
        return True, "", end, energy

    def add_flight_like(
        self,
        aircraft_id: str,
        origin: str,
        destination: str,
        start: int,
        row_type: str,
        request_id: str = "",
        quantity: float = 0.0,
    ) -> bool:
        ok, _, end, energy = self.can_add_flight_like(aircraft_id, origin, destination, start)
        if not ok:
            return False
        route = self.data["routes"][(origin, destination)]
        aircraft = self.data["aircraft"][aircraft_id]
        self.pad[(origin, start)] = self._get(self.pad, (origin, start)) + 1
        self.pad[(destination, max(end - 1, start))] = self._get(self.pad, (destination, max(end - 1, start))) + 1
        for slot in range(start, end):
            ckey = (route["corridor_id"], slot)
            self.corridor[ckey] = self._get(self.corridor, ckey) + 1
        period = self.data["time_slots"][start]["period"]
        nkey = (origin, period)
        self.noise[nkey] = self._get(self.noise, nkey) + f(route, "noise_points") * f(aircraft, "noise_class")
        self.aircraft[aircraft_id]["soc"] -= energy
        self.aircraft[aircraft_id]["location"] = destination
        self.aircraft[aircraft_id]["ready"] = end + i(aircraft, "turnaround_slots")
        self.actions.append({
            "row_type": row_type,
            "scenario_id": self.scenario_id,
            "aircraft_id": aircraft_id,
            "request_id": request_id,
            "origin": origin,
            "destination": destination,
            "start_slot": start,
            "end_slot": end,
            "energy_kwh": energy,
            "quantity": quantity,
            "decision": "serve" if row_type == "flight" else "reposition",
        })
        return True

    def can_add_charge(self, aircraft_id: str, origin: str, start: int, duration: int, energy: float) -> bool:
        if duration <= 0 or energy <= EPS:
            return False
        aircraft_state = self.aircraft[aircraft_id]
        aircraft = self.data["aircraft"][aircraft_id]
        scenario = self.data["scenarios"][self.scenario_id]
        if aircraft_state["location"] != origin or start < aircraft_state["ready"]:
            return False
        end = start + duration
        if end > self.horizon:
            return False
        capacity = f(aircraft, "battery_capacity_kwh")
        max_per_slot = f(aircraft, "max_charge_kw") * f(scenario, "charger_derate") * self.slot_hours
        if energy > max_per_slot * duration + EPS:
            return False
        threshold = capacity * float(self.data["config"]["high_soc_threshold_fraction"])
        above_threshold = max(0.0, aircraft_state["soc"] + energy - threshold)
        tapered_allowance = max_per_slot * duration * float(self.data["config"]["taper_charge_fraction"])
        if above_threshold > tapered_allowance + EPS:
            return False
        if aircraft_state["soc"] + energy > capacity + EPS:
            return False
        per_slot_grid = energy / float(self.data["config"]["charge_efficiency"]) / duration
        for slot in range(start, end):
            if self._get(self.charger, (origin, slot)) + 1 > f(self.data["vertiports"][origin], "charger_count") + EPS:
                return False
            grid = self.data["grid"][(origin, slot)]
            limit = f(self.data["vertiports"][origin], "grid_kw_limit") * self.slot_hours * f(grid, "grid_limit_multiplier") * f(scenario, "charger_derate")
            if self._get(self.grid, (origin, slot)) + per_slot_grid > limit + EPS:
                return False
        return True

    def add_charge(self, aircraft_id: str, needed_soc: float) -> bool:
        aircraft = self.data["aircraft"][aircraft_id]
        state = self.aircraft[aircraft_id]
        capacity = f(aircraft, "battery_capacity_kwh")
        target = min(capacity, needed_soc + 8.0)
        energy = max(0.0, target - state["soc"])
        if energy <= EPS:
            return True
        scenario = self.data["scenarios"][self.scenario_id]
        max_per_slot = f(aircraft, "max_charge_kw") * f(scenario, "charger_derate") * self.slot_hours
        threshold = capacity * float(self.data["config"]["high_soc_threshold_fraction"])
        if target > threshold:
            duration = math.ceil(energy / max(max_per_slot * float(self.data["config"]["taper_charge_fraction"]), EPS))
        else:
            duration = math.ceil(energy / max(max_per_slot, EPS))
        duration = max(1, duration)
        for extra in range(0, 5):
            trial_duration = duration + extra
            for start in range(state["ready"], self.horizon - trial_duration + 1):
                if self.can_add_charge(aircraft_id, state["location"], start, trial_duration, energy):
                    origin = state["location"]
                    per_slot_grid = energy / float(self.data["config"]["charge_efficiency"]) / trial_duration
                    for slot in range(start, start + trial_duration):
                        self.charger[(origin, slot)] = self._get(self.charger, (origin, slot)) + 1
                        self.grid[(origin, slot)] = self._get(self.grid, (origin, slot)) + per_slot_grid
                    state["soc"] += energy
                    state["ready"] = start + trial_duration
                    self.actions.append({
                        "row_type": "charge",
                        "scenario_id": self.scenario_id,
                        "aircraft_id": aircraft_id,
                        "request_id": "",
                        "origin": origin,
                        "destination": "",
                        "start_slot": start,
                        "end_slot": start + trial_duration,
                        "energy_kwh": energy,
                        "quantity": "",
                        "decision": "charge",
                    })
                    return True
        return False

    def try_insert_request(self, request: dict[str, str]):
        origin = request["origin"]
        destination = request["destination"]
        earliest = i(request, "earliest_slot")
        latest = i(request, "latest_depart_slot")
        candidates = sorted(
            self.aircraft,
            key=lambda aid: (
                0 if self.aircraft[aid]["location"] == origin else 1,
                self.aircraft[aid]["ready"],
                -self.aircraft[aid]["soc"],
            ),
        )
        for aircraft_id in candidates:
            base = self.clone()
            state = base.aircraft[aircraft_id]
            if state["location"] != origin:
                if not base.can_route(state["location"], origin):
                    continue
                reposition_energy = route_energy(base.data, base.scenario_id, state["location"], origin)
                if state["soc"] < reposition_energy + float(base.data["config"]["reserve_soc_kwh"]) + EPS:
                    if not base.add_charge(aircraft_id, reposition_energy + float(base.data["config"]["reserve_soc_kwh"])):
                        continue
                rep_start = base.aircraft[aircraft_id]["ready"]
                if not base.add_flight_like(aircraft_id, base.aircraft[aircraft_id]["location"], origin, rep_start, "reposition"):
                    continue
            service_energy = route_energy(base.data, base.scenario_id, origin, destination)
            if base.aircraft[aircraft_id]["soc"] < service_energy + float(base.data["config"]["reserve_soc_kwh"]) + EPS:
                if not base.add_charge(aircraft_id, service_energy + float(base.data["config"]["reserve_soc_kwh"])):
                    continue
            start0 = max(earliest, base.aircraft[aircraft_id]["ready"])
            for start in range(start0, latest + 1):
                trial = base.clone()
                if trial.add_flight_like(
                    aircraft_id,
                    origin,
                    destination,
                    start,
                    "flight",
                    request_id=request["request_id"],
                    quantity=f(request, "passengers"),
                ):
                    return trial
        return None


def request_priority(row: dict[str, str]) -> tuple[float, float, float]:
    priority_weight = {"medical": 4.0, "airport": 3.0, "standard": 1.0}[row["priority_class"]]
    window = i(row, "latest_depart_slot") - i(row, "earliest_slot")
    return (-priority_weight, window, -f(row, "fare_per_passenger") * f(row, "passengers"))


def build_policy(data):
    states = {scenario_id: ScenarioState(data, scenario_id) for scenario_id in data["scenarios"]}
    accepted: dict[str, bool] = {}
    model_order = model_guided_request_order(data)
    ordered_requests = (
        [data["requests"][request_id] for request_id in model_order]
        if model_order is not None
        else sorted(data["requests"].values(), key=request_priority)
    )
    for request in ordered_requests:
        trials = {}
        feasible_all = True
        for scenario_id, state in states.items():
            trial = state.try_insert_request(request)
            if trial is None:
                feasible_all = False
                break
            trials[scenario_id] = trial
        if feasible_all:
            states = trials
            accepted[request["request_id"]] = True
        else:
            accepted[request["request_id"]] = False
    return accepted, states


def write_solution(output: Path, data, accepted, states) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "row_type",
        "scenario_id",
        "aircraft_id",
        "request_id",
        "origin",
        "destination",
        "start_slot",
        "end_slot",
        "energy_kwh",
        "quantity",
        "decision",
    ]
    with output.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=fieldnames)
        writer.writeheader()
        for request_id in sorted(data["requests"]):
            writer.writerow({
                "row_type": "accept",
                "scenario_id": "",
                "aircraft_id": "",
                "request_id": request_id,
                "origin": "",
                "destination": "",
                "start_slot": "",
                "end_slot": "",
                "energy_kwh": "",
                "quantity": "",
                "decision": "accept" if accepted.get(request_id, False) else "decline",
            })
        for scenario_id in sorted(states):
            actions = sorted(states[scenario_id].actions, key=lambda row: (row["scenario_id"], row["aircraft_id"], row["start_slot"], row["row_type"]))
            for action in actions:
                row = {key: action.get(key, "") for key in fieldnames}
                if isinstance(row["energy_kwh"], float):
                    row["energy_kwh"] = f"{row['energy_kwh']:.6f}"
                writer.writerow(row)


def solve(env_dir: Path, output: Path, quiet: bool) -> dict:
    data = load_data(env_dir)
    accepted, states = build_policy(data)
    write_solution(output, data, accepted, states)
    evaluation = validate_and_score(output, env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError("reference heuristic produced an infeasible policy: " + json.dumps(evaluation["errors"][:20], indent=2))
    summary = {
        "status": "heuristic_feasible",
        "accepted_requests": sum(1 for value in accepted.values() if value),
        "accepted_passengers": sum(f(data["requests"][r], "passengers") for r, yes in accepted.items() if yes),
        "profit": evaluation.get("profit"),
        "expected_profit": evaluation.get("expected_profit"),
        "tail_risk": evaluation.get("tail_risk"),
        "best_bound": None,
        "method": "robust greedy insertion with scenario rollback and charging repair",
    }
    if not quiet:
        print(json.dumps(summary, indent=2, sort_keys=True))
    else:
        print(json.dumps(summary, sort_keys=True))
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/evtol_vertiport_recovery_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    solve(args.env_dir, args.output, args.quiet)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
