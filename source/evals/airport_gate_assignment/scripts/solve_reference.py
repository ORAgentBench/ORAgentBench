#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import sys
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    sys.path.insert(0, str(_THIS_FILE.parents[3] / "scripts"))
import scip_compat as gp
from scip_compat import SCIP

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    connection_walk,
    turnaround_extra_buffer,
    f,
    i,
    load_data,
    occupied_interval,
    overlaps,
    supports_region,
    to_bool,
    validate_and_score,
)


APRON = "APRON"


def option_assignment(option: str) -> dict[str, str]:
    if option == APRON:
        return {"assignment_type": "apron", "gate_id": ""}
    return {"assignment_type": "gate", "gate_id": option}


def option_terminal(flight: dict[str, str], option: str, gates: dict[str, dict[str, str]]) -> str:
    if option == APRON:
        return flight["preferred_terminal"]
    return gates[option]["terminal"]


def option_handler(flight: dict[str, str], option: str, gates: dict[str, dict[str, str]]) -> str:
    if option == APRON:
        return f"H_REMOTE_{flight['preferred_terminal']}"
    return gates[option]["handler_id"]


def option_cost(flight_id: str, option: str, data: dict[str, Any]) -> float:
    flight = data["flights"][flight_id]
    gates = data["gates"]
    cfg = data["config"]
    scoring = cfg["scoring"]
    if option == APRON:
        return float(scoring["remote_apron_fixed_penalty"]) + (
            f(flight, "arriving_passengers") + f(flight, "departing_passengers")
        ) * float(scoring["remote_apron_passenger_penalty"])
    gate = gates[option]
    cost = (
        f(flight, "arriving_passengers") * f(gate, "walk_to_baggage")
        + f(flight, "departing_passengers") * f(gate, "walk_to_security")
    ) * float(scoring["walk_cost_per_passenger_minute"])
    cost += (f(gate, "taxi_in_minutes") + f(gate, "taxi_out_minutes")) * float(scoring["taxi_cost_per_minute"])
    if gate["terminal"] != flight["preferred_terminal"]:
        cost += f(flight, "priority_weight") * float(scoring["terminal_mismatch_penalty"])
    return cost


def option_feasible(flight_id: str, option: str, data: dict[str, Any]) -> bool:
    flight = data["flights"][flight_id]
    gates = data["gates"]
    if option == APRON:
        return not to_bool(flight["must_contact_gate"])
    gate = gates[option]
    if i(flight, "aircraft_class") > i(gate, "max_aircraft_class"):
        return False
    if not supports_region(gate, flight["traffic_region"]):
        return False
    return True


def solve(
    env_dir: Path = DEFAULT_ENV_DIR,
    output: Path | None = None,
    time_limit: float | None = None,
    mip_gap: float = 0.0005,
    quiet: bool = False,
) -> dict[str, Any]:
    data = load_data(env_dir)
    flights = data["flights"]
    gates = data["gates"]
    cfg = data["config"]
    flight_ids = sorted(flights)
    options = sorted(gates) + [APRON]

    model = gp.Model("airport_gate_assignment_reference")
    if quiet:
        model.Params.OutputFlag = 0
    if time_limit is not None:
        model.Params.TimeLimit = time_limit
    model.Params.SCIPGap = mip_gap

    x = model.addVars(flight_ids, options, vtype=SCIP.BINARY, name="assign")
    for flight_id in flight_ids:
        model.addConstr(gp.quicksum(x[flight_id, option] for option in options) == 1, name=f"assign_once[{flight_id}]")
        for option in options:
            if not option_feasible(flight_id, option, data):
                model.addConstr(x[flight_id, option] == 0, name=f"incompatible[{flight_id},{option}]")

    for gate_id in gates:
        for idx, f1 in enumerate(flight_ids):
            for f2 in flight_ids[idx + 1:]:
                interval_1 = occupied_interval(flights[f1])
                interval_2 = occupied_interval(flights[f2])
                forbid_pair = overlaps(interval_1, interval_2)
                if not forbid_pair:
                    if interval_1[0] <= interval_2[0]:
                        extra = turnaround_extra_buffer(flights[f1], flights[f2], data)
                        forbid_pair = interval_1[1] + extra > interval_2[0] + 1e-8
                    else:
                        extra = turnaround_extra_buffer(flights[f2], flights[f1], data)
                        forbid_pair = interval_2[1] + extra > interval_1[0] + 1e-8
                if forbid_pair:
                    model.addConstr(x[f1, gate_id] + x[f2, gate_id] <= 1, name=f"gate_transition[{gate_id},{f1},{f2}]")

    for row in data["adjacency"]:
        g1, g2 = row["gate_id_a"], row["gate_id_b"]
        threshold = i(row, "aircraft_class_threshold")
        for f1 in flight_ids:
            for f2 in flight_ids:
                if f1 == f2:
                    continue
                if not overlaps(occupied_interval(flights[f1]), occupied_interval(flights[f2])):
                    continue
                if max(i(flights[f1], "aircraft_class"), i(flights[f2], "aircraft_class")) >= threshold:
                    model.addConstr(x[f1, g1] + x[f2, g2] <= 1, name=f"adjacent[{g1},{g2},{f1},{f2}]")

    for row in data["mars_groups"]:
        g1, g2 = row["gate_id_a"], row["gate_id_b"]
        threshold = i(row, "widebody_class_threshold")
        for f1 in flight_ids:
            for f2 in flight_ids:
                if f1 == f2:
                    continue
                if not overlaps(occupied_interval(flights[f1]), occupied_interval(flights[f2])):
                    continue
                if max(i(flights[f1], "aircraft_class"), i(flights[f2], "aircraft_class")) >= threshold:
                    model.addConstr(x[f1, g1] + x[f2, g2] <= 1, name=f"mars[{g1},{g2},{f1},{f2}]")

    for row in data["rotations"]:
        inbound_id = row["inbound_flight_id"]
        follow_on_id = row["follow_on_flight_id"]
        turn_time = f(flights[follow_on_id], "arrival_minute") - f(flights[inbound_id], "departure_minute")
        if turn_time + 1e-8 < f(row, "min_turn_minutes"):
            raise ValueError(f"Rotation {row['rotation_id']} has impossible turn time")
        if to_bool(row["same_gate_required"]):
            model.addConstr(x[inbound_id, APRON] == 0, name=f"rotation_contact[{row['rotation_id']},{inbound_id}]")
            model.addConstr(x[follow_on_id, APRON] == 0, name=f"rotation_contact[{row['rotation_id']},{follow_on_id}]")
            for gate_id in gates:
                model.addConstr(
                    x[inbound_id, gate_id] == x[follow_on_id, gate_id],
                    name=f"rotation_same_gate[{row['rotation_id']},{gate_id}]",
                )

    timepoints = sorted({point for fid in flight_ids for point in occupied_interval(flights[fid])})
    for left, right in zip(timepoints, timepoints[1:]):
        if right <= left:
            continue
        mid = (left + right) / 2
        active = [fid for fid in flight_ids if occupied_interval(flights[fid])[0] < mid < occupied_interval(flights[fid])[1]]
        if active:
            model.addConstr(
                gp.quicksum(x[fid, APRON] for fid in active) <= int(cfg["remote_apron_positions"]),
                name=f"apron_capacity[{mid}]",
            )

    for cap in data["facility_capacity"]:
        terms = []
        for flight_id, flight in flights.items():
            for option in options:
                terminal = option_terminal(flight, option, gates)
                if terminal != cap["terminal"]:
                    continue
                coeff = 0.0
                if cap["flow_type"] == "security_departure" and flight["departure_bank"] == cap["bank_id"]:
                    coeff = f(flight, "departing_passengers")
                elif cap["flow_type"] == "immigration_arrival" and flight["traffic_region"] == "international" and flight["arrival_bank"] == cap["bank_id"]:
                    coeff = f(flight, "arriving_passengers")
                elif cap["flow_type"] == "remote_bus" and cap["bank_id"] == "ALL" and option == APRON:
                    coeff = f(flight, "arriving_passengers") + f(flight, "departing_passengers")
                if coeff:
                    terms.append(coeff * x[flight_id, option])
        if terms:
            model.addConstr(gp.quicksum(terms) <= f(cap, "capacity_passengers"), name=f"facility[{cap['facility_id']}]")

    for cap in data["remote_bank_limits"]:
        terms = [
            x[flight_id, APRON]
            for flight_id, flight in flights.items()
            if flight["departure_bank"] == cap["bank_id"]
        ]
        if terms:
            model.addConstr(
                gp.quicksum(terms) <= f(cap, "max_remote_turnarounds"),
                name=f"remote_bank[{cap['bank_id']}]",
            )

    for cap in data["handler_capacity"]:
        total_terms = []
        widebody_terms = []
        for flight_id, flight in flights.items():
            if flight["departure_bank"] != cap["bank_id"]:
                continue
            for option in options:
                if option_handler(flight, option, gates) != cap["handler_id"]:
                    continue
                total_terms.append(x[flight_id, option])
                if i(flight, "aircraft_class") >= 2:
                    widebody_terms.append(x[flight_id, option])
        if total_terms:
            model.addConstr(
                gp.quicksum(total_terms) <= f(cap, "max_turnarounds"),
                name=f"handler_total[{cap['handler_id']},{cap['bank_id']}]",
            )
        if widebody_terms:
            model.addConstr(
                gp.quicksum(widebody_terms) <= f(cap, "max_widebody_turnarounds"),
                name=f"handler_wide[{cap['handler_id']},{cap['bank_id']}]",
            )

    taxiway_groups: dict[tuple[str, str], dict[str, object]] = {}
    for row in data["taxiway_metering"]:
        key = (row["meter_id"], row["bank_id"])
        group = taxiway_groups.setdefault(key, {"gates": set(), "limit": int(row["max_departures"])})
        group["gates"].add(row["gate_id"])
    for (meter_id, bank_id), group in taxiway_groups.items():
        terms = [
            x[flight_id, gate_id]
            for flight_id, flight in flights.items()
            if flight["departure_bank"] == bank_id
            for gate_id in group["gates"]
            if gate_id in gates
        ]
        if terms:
            model.addConstr(gp.quicksum(terms) <= int(group["limit"]), name=f"taxiway_meter[{meter_id},{bank_id}]")

    z_vars: list[tuple[gp.Var, float]] = []
    for conn in data["connections"]:
        inbound_id = conn["inbound_flight_id"]
        outbound_id = conn["outbound_flight_id"]
        for opt_in in options:
            for opt_out in options:
                in_assignment = option_assignment(opt_in)
                out_assignment = option_assignment(opt_out)
                walk = connection_walk(
                    flights[inbound_id],
                    flights[outbound_id],
                    in_assignment,
                    out_assignment,
                    data,
                )
                if to_bool(conn["critical_connection"]) and walk > f(conn, "max_walk_minutes") + 1e-8:
                    model.addConstr(x[inbound_id, opt_in] + x[outbound_id, opt_out] <= 1, name=f"critical_conn[{conn['connection_id']},{opt_in},{opt_out}]")
                    continue
                z = model.addVar(vtype=SCIP.BINARY, name=f"conn[{conn['connection_id']},{opt_in},{opt_out}]")
                model.addConstr(z <= x[inbound_id, opt_in])
                model.addConstr(z <= x[outbound_id, opt_out])
                model.addConstr(z >= x[inbound_id, opt_in] + x[outbound_id, opt_out] - 1)
                excess = max(0.0, walk - f(conn, "max_walk_minutes"))
                coeff = f(conn, "passenger_count") * walk * float(cfg["scoring"]["connection_walk_cost_per_passenger_minute"])
                if excess > 0:
                    coeff += excess * f(conn, "passenger_count") * float(cfg["scoring"]["noncritical_connection_excess_penalty"])
                z_vars.append((z, coeff))

    objective = gp.quicksum(option_cost(fid, option, data) * x[fid, option] for fid in flight_ids for option in options)
    objective += gp.quicksum(coeff * z for z, coeff in z_vars)
    model.setObjective(objective, SCIP.MINIMIZE)
    model.optimize()

    rows: list[dict[str, str]] = []
    if model.SolCount:
        for fid in flight_ids:
            selected = next(option for option in options if x[fid, option].X > 0.5)
            rows.append(
                {
                    "flight_id": fid,
                    "assignment_type": "apron" if selected == APRON else "gate",
                    "gate_id": "" if selected == APRON else selected,
                }
            )

    if output is None:
        output = env_dir / "submissions" / "solution.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=["flight_id", "assignment_type", "gate_id"])
        writer.writeheader()
        writer.writerows(rows)

    evaluation = validate_and_score(output, env_dir)
    return {
        "status": model.Status,
        "objective": model.ObjVal if model.SolCount else None,
        "bound": model.ObjBound if model.SolCount else None,
        "mip_gap": model.SCIPGap if model.SolCount else None,
        "solution_path": str(output),
        "evaluation": evaluation,
        "model_size": {
            "variables": model.NumVars,
            "binary_variables": sum(1 for var in model.getVars() if var.VType == SCIP.BINARY),
            "constraints": model.NumConstrs,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--time-limit", type=float, default=120.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    result = solve(args.env_dir, args.output, args.time_limit, args.mip_gap, args.quiet)
    print(json.dumps(result, indent=2, sort_keys=True))
    raise SystemExit(0 if result["evaluation"]["feasible"] else 1)


if __name__ == "__main__":
    main()
