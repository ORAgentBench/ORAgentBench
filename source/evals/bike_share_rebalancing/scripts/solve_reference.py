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
    f,
    i,
    load_data,
    service_minutes,
    to_bool,
    travel_minutes,
    validate_and_score,
)


def solve(
    env_dir: Path = DEFAULT_ENV_DIR,
    output: Path | None = None,
    time_limit: float | None = None,
    mip_gap: float = 0.0005,
    quiet: bool = False,
) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    depots = data["depots"]
    vehicles = data["vehicles"]
    stations = data["stations"]
    neighborhoods = data["neighborhoods"]
    conflict_groups = data["conflict_groups"]
    station_ids = sorted(stations)
    vehicle_ids = sorted(vehicles)
    n = len(station_ids)
    big_m_time = 10000.0
    big_m_load = 1000.0

    model = gp.Model("bike_share_two_commodity_rebalancing_reference")
    if quiet:
        model.Params.OutputFlag = 0
    if time_limit is not None:
        model.Params.TimeLimit = time_limit
    model.Params.SCIPGap = mip_gap

    use = model.addVars(vehicle_ids, vtype=SCIP.BINARY, name="use_vehicle")
    y = model.addVars(vehicle_ids, station_ids, vtype=SCIP.BINARY, name="visit")
    classic_deliver = model.addVars(vehicle_ids, station_ids, vtype=SCIP.INTEGER, lb=0, name="classic_deliver")
    classic_pickup = model.addVars(vehicle_ids, station_ids, vtype=SCIP.INTEGER, lb=0, name="classic_pickup")
    ebike_deliver = model.addVars(vehicle_ids, station_ids, vtype=SCIP.INTEGER, lb=0, name="ebike_deliver")
    ebike_pickup = model.addVars(vehicle_ids, station_ids, vtype=SCIP.INTEGER, lb=0, name="ebike_pickup")
    t = model.addVars(vehicle_ids, station_ids, lb=0, name="arrival")
    load_classic = model.addVars(vehicle_ids, station_ids, lb=0, name="classic_load_after")
    load_ebike = model.addVars(vehicle_ids, station_ids, lb=0, name="ebike_load_after")
    order = model.addVars(vehicle_ids, station_ids, lb=0, ub=n, name="order")

    arcs: list[tuple[str, str, str]] = []
    for vehicle_id in vehicle_ids:
        for station_id in station_ids:
            arcs.append((vehicle_id, "START", station_id))
            arcs.append((vehicle_id, station_id, "END"))
        for i_node in station_ids:
            for j_node in station_ids:
                if i_node != j_node:
                    arcs.append((vehicle_id, i_node, j_node))
    x = model.addVars(arcs, vtype=SCIP.BINARY, name="arc")

    final_classic = model.addVars(station_ids, lb=0, name="final_classic")
    final_ebike = model.addVars(station_ids, lb=0, name="final_ebike")
    classic_shortage = model.addVars(station_ids, lb=0, name="classic_shortage")
    classic_surplus = model.addVars(station_ids, lb=0, name="classic_surplus")
    ebike_shortage = model.addVars(station_ids, lb=0, name="ebike_shortage")
    ebike_surplus = model.addVars(station_ids, lb=0, name="ebike_surplus")

    def q_abs(vehicle_id: str, station_id: str) -> gp.LinExpr:
        return (
            classic_deliver[vehicle_id, station_id]
            + classic_pickup[vehicle_id, station_id]
            + ebike_deliver[vehicle_id, station_id]
            + ebike_pickup[vehicle_id, station_id]
        )

    def net_classic(vehicle_id: str, station_id: str) -> gp.LinExpr:
        return classic_deliver[vehicle_id, station_id] - classic_pickup[vehicle_id, station_id]

    def net_ebike(vehicle_id: str, station_id: str) -> gp.LinExpr:
        return ebike_deliver[vehicle_id, station_id] - ebike_pickup[vehicle_id, station_id]

    def service_expr(vehicle_id: str, station_id: str) -> gp.LinExpr:
        station = stations[station_id]
        return (
            f(station, "service_fixed_minutes") * y[vehicle_id, station_id]
            + f(station, "service_minutes_per_classic")
            * (classic_deliver[vehicle_id, station_id] + classic_pickup[vehicle_id, station_id])
            + f(station, "service_minutes_per_ebike")
            * (ebike_deliver[vehicle_id, station_id] + ebike_pickup[vehicle_id, station_id])
        )

    for vehicle_id in vehicle_ids:
        vehicle = vehicles[vehicle_id]
        depot_id = vehicle["depot_id"]
        capacity = f(vehicle, "capacity_bikes")
        ebike_capacity = f(vehicle, "ebike_capacity")
        initial_classic = f(vehicle, "initial_classic_load")
        initial_ebike = f(vehicle, "initial_ebike_load")
        model.addConstr(
            gp.quicksum(x[vehicle_id, "START", station_id] for station_id in station_ids) == use[vehicle_id],
            name=f"route_start[{vehicle_id}]",
        )
        model.addConstr(
            gp.quicksum(x[vehicle_id, station_id, "END"] for station_id in station_ids) == use[vehicle_id],
            name=f"route_end[{vehicle_id}]",
        )
        model.addConstr(
            gp.quicksum(y[vehicle_id, station_id] for station_id in station_ids) <= i(vehicle, "max_station_stops"),
            name=f"max_stops[{vehicle_id}]",
        )
        for station_id in station_ids:
            station = stations[station_id]
            incoming = x[vehicle_id, "START", station_id] + gp.quicksum(
                x[vehicle_id, other, station_id] for other in station_ids if other != station_id
            )
            outgoing = x[vehicle_id, station_id, "END"] + gp.quicksum(
                x[vehicle_id, station_id, other] for other in station_ids if other != station_id
            )
            model.addConstr(incoming == y[vehicle_id, station_id], name=f"in_visit[{vehicle_id},{station_id}]")
            model.addConstr(outgoing == y[vehicle_id, station_id], name=f"out_visit[{vehicle_id},{station_id}]")
            model.addConstr(order[vehicle_id, station_id] >= y[vehicle_id, station_id])
            model.addConstr(order[vehicle_id, station_id] <= n * y[vehicle_id, station_id])
            model.addConstr(load_classic[vehicle_id, station_id] <= capacity * y[vehicle_id, station_id])
            model.addConstr(load_ebike[vehicle_id, station_id] <= ebike_capacity * y[vehicle_id, station_id])
            model.addConstr(
                load_classic[vehicle_id, station_id] + load_ebike[vehicle_id, station_id]
                <= capacity * y[vehicle_id, station_id]
            )

            total_transfer = q_abs(vehicle_id, station_id)
            model.addConstr(total_transfer <= f(station, "dock_capacity") * y[vehicle_id, station_id])
            model.addConstr(
                total_transfer >= f(station, "min_transfer_if_visited") * y[vehicle_id, station_id],
                name=f"min_transfer[{vehicle_id},{station_id}]",
            )
            if station["allowed_classic_direction"].strip().lower() == "delivery":
                model.addConstr(classic_pickup[vehicle_id, station_id] == 0)
            elif station["allowed_classic_direction"].strip().lower() == "pickup":
                model.addConstr(classic_deliver[vehicle_id, station_id] == 0)
            if station["allowed_ebike_direction"].strip().lower() == "delivery":
                model.addConstr(ebike_pickup[vehicle_id, station_id] == 0)
            elif station["allowed_ebike_direction"].strip().lower() == "pickup":
                model.addConstr(ebike_deliver[vehicle_id, station_id] == 0)

            service = service_expr(vehicle_id, station_id)
            model.addConstr(
                t[vehicle_id, station_id]
                >= f(station, "curbside_start_minute") - big_m_time * (1 - y[vehicle_id, station_id]),
                name=f"window_start[{vehicle_id},{station_id}]",
            )
            model.addConstr(
                t[vehicle_id, station_id] + service
                <= f(station, "curbside_end_minute") + big_m_time * (1 - y[vehicle_id, station_id]),
                name=f"window_end[{vehicle_id},{station_id}]",
            )
            if to_bool(station["first_wave_delivery_required"]):
                model.addConstr(
                    t[vehicle_id, station_id] + service
                    <= f(station, "first_wave_end_minute") + big_m_time * (1 - y[vehicle_id, station_id]),
                    name=f"first_wave_completion[{vehicle_id},{station_id}]",
                )

            model.addConstr(
                t[vehicle_id, station_id]
                >= f(vehicle, "shift_start_minute")
                + travel_minutes(depot_id, station_id, data)
                - big_m_time * (1 - x[vehicle_id, "START", station_id]),
                name=f"time_from_depot[{vehicle_id},{station_id}]",
            )
            model.addConstr(
                load_classic[vehicle_id, station_id]
                >= initial_classic - net_classic(vehicle_id, station_id)
                - big_m_load * (1 - x[vehicle_id, "START", station_id]),
                name=f"classic_load_from_depot_lb[{vehicle_id},{station_id}]",
            )
            model.addConstr(
                load_classic[vehicle_id, station_id]
                <= initial_classic - net_classic(vehicle_id, station_id)
                + big_m_load * (1 - x[vehicle_id, "START", station_id]),
                name=f"classic_load_from_depot_ub[{vehicle_id},{station_id}]",
            )
            model.addConstr(
                load_ebike[vehicle_id, station_id]
                >= initial_ebike - net_ebike(vehicle_id, station_id)
                - big_m_load * (1 - x[vehicle_id, "START", station_id]),
                name=f"ebike_load_from_depot_lb[{vehicle_id},{station_id}]",
            )
            model.addConstr(
                load_ebike[vehicle_id, station_id]
                <= initial_ebike - net_ebike(vehicle_id, station_id)
                + big_m_load * (1 - x[vehicle_id, "START", station_id]),
                name=f"ebike_load_from_depot_ub[{vehicle_id},{station_id}]",
            )
            model.addConstr(
                t[vehicle_id, station_id] + service + travel_minutes(station_id, depot_id, data)
                <= f(vehicle, "shift_end_minute") + big_m_time * (1 - x[vehicle_id, station_id, "END"]),
                name=f"time_to_depot[{vehicle_id},{station_id}]",
            )

        for i_node in station_ids:
            service_i = service_expr(vehicle_id, i_node)
            for j_node in station_ids:
                if i_node == j_node:
                    continue
                model.addConstr(
                    t[vehicle_id, j_node]
                    >= t[vehicle_id, i_node]
                    + service_i
                    + travel_minutes(i_node, j_node, data)
                    - big_m_time * (1 - x[vehicle_id, i_node, j_node]),
                    name=f"time_arc[{vehicle_id},{i_node},{j_node}]",
                )
                model.addConstr(
                    load_classic[vehicle_id, j_node]
                    >= load_classic[vehicle_id, i_node]
                    - net_classic(vehicle_id, j_node)
                    - big_m_load * (1 - x[vehicle_id, i_node, j_node]),
                    name=f"classic_load_arc_lb[{vehicle_id},{i_node},{j_node}]",
                )
                model.addConstr(
                    load_classic[vehicle_id, j_node]
                    <= load_classic[vehicle_id, i_node]
                    - net_classic(vehicle_id, j_node)
                    + big_m_load * (1 - x[vehicle_id, i_node, j_node]),
                    name=f"classic_load_arc_ub[{vehicle_id},{i_node},{j_node}]",
                )
                model.addConstr(
                    load_ebike[vehicle_id, j_node]
                    >= load_ebike[vehicle_id, i_node]
                    - net_ebike(vehicle_id, j_node)
                    - big_m_load * (1 - x[vehicle_id, i_node, j_node]),
                    name=f"ebike_load_arc_lb[{vehicle_id},{i_node},{j_node}]",
                )
                model.addConstr(
                    load_ebike[vehicle_id, j_node]
                    <= load_ebike[vehicle_id, i_node]
                    - net_ebike(vehicle_id, j_node)
                    + big_m_load * (1 - x[vehicle_id, i_node, j_node]),
                    name=f"ebike_load_arc_ub[{vehicle_id},{i_node},{j_node}]",
                )
                model.addConstr(
                    order[vehicle_id, i_node] + 1
                    <= order[vehicle_id, j_node] + n * (1 - x[vehicle_id, i_node, j_node]),
                    name=f"mtz[{vehicle_id},{i_node},{j_node}]",
                )

    for station_id in station_ids:
        station = stations[station_id]
        model.addConstr(
            gp.quicksum(y[vehicle_id, station_id] for vehicle_id in vehicle_ids) <= i(station, "max_visits"),
            name=f"max_visits[{station_id}]",
        )
        net_c = gp.quicksum(net_classic(vehicle_id, station_id) for vehicle_id in vehicle_ids)
        net_e = gp.quicksum(net_ebike(vehicle_id, station_id) for vehicle_id in vehicle_ids)
        model.addConstr(final_classic[station_id] == f(station, "initial_classic_bikes") + net_c)
        model.addConstr(final_ebike[station_id] == f(station, "initial_ebikes") + net_e)
        model.addConstr(final_classic[station_id] + final_ebike[station_id] <= f(station, "dock_capacity"))
        model.addConstr(classic_shortage[station_id] >= f(station, "target_classic_min") - final_classic[station_id])
        model.addConstr(classic_surplus[station_id] >= final_classic[station_id] - f(station, "target_classic_max"))
        model.addConstr(ebike_shortage[station_id] >= f(station, "target_ebike_min") - final_ebike[station_id])
        model.addConstr(ebike_surplus[station_id] >= final_ebike[station_id] - f(station, "target_ebike_max"))
        if to_bool(station["first_wave_delivery_required"]):
            model.addConstr(final_classic[station_id] >= f(station, "early_classic_min"))
            model.addConstr(final_ebike[station_id] >= f(station, "early_ebike_min"))

    for depot_id, depot in depots.items():
        net_from_depot_classic = gp.quicksum(
            net_classic(vehicle_id, station_id)
            for vehicle_id, vehicle in vehicles.items()
            if vehicle["depot_id"] == depot_id
            for station_id in station_ids
        )
        net_from_depot_ebike = gp.quicksum(
            net_ebike(vehicle_id, station_id)
            for vehicle_id, vehicle in vehicles.items()
            if vehicle["depot_id"] == depot_id
            for station_id in station_ids
        )
        model.addConstr(
            f(depot, "starting_classic_bikes") - net_from_depot_classic >= f(depot, "ending_classic_min"),
            name=f"depot_classic_stock[{depot_id}]",
        )
        model.addConstr(
            f(depot, "starting_ebikes") - net_from_depot_ebike >= f(depot, "ending_ebikes_min"),
            name=f"depot_ebike_stock[{depot_id}]",
        )

    for neighborhood, rule in neighborhoods.items():
        members = [sid for sid, station in stations.items() if station["neighborhood"] == neighborhood]
        total_classic = gp.quicksum(final_classic[sid] for sid in members)
        total_ebikes = gp.quicksum(final_ebike[sid] for sid in members)
        model.addConstr(total_classic >= f(rule, "min_total_classic"), name=f"neighborhood_classic_min[{neighborhood}]")
        model.addConstr(total_classic <= f(rule, "max_total_classic"), name=f"neighborhood_classic_max[{neighborhood}]")
        model.addConstr(total_ebikes >= f(rule, "min_total_ebikes"), name=f"neighborhood_ebike_min[{neighborhood}]")
        model.addConstr(total_ebikes <= f(rule, "max_total_ebikes"), name=f"neighborhood_ebike_max[{neighborhood}]")

    for group, group_stations in conflict_groups.items():
        keys = [(vehicle_id, station_id) for vehicle_id in vehicle_ids for station_id in sorted(group_stations)]
        for idx, (v1, s1) in enumerate(keys):
            for v2, s2 in keys[idx + 1:]:
                z = model.addVar(vtype=SCIP.BINARY, name=f"curb_precedence[{group},{v1},{s1},{v2},{s2}]")
                model.addConstr(
                    t[v1, s1] + service_expr(v1, s1)
                    <= t[v2, s2]
                    + big_m_time * (1 - z)
                    + big_m_time * (2 - y[v1, s1] - y[v2, s2]),
                    name=f"curb_first[{group},{v1},{s1},{v2},{s2}]",
                )
                model.addConstr(
                    t[v2, s2] + service_expr(v2, s2)
                    <= t[v1, s1]
                    + big_m_time * z
                    + big_m_time * (2 - y[v1, s1] - y[v2, s2]),
                    name=f"curb_second[{group},{v1},{s1},{v2},{s2}]",
                )

    scoring = config["scoring"]
    objective = gp.LinExpr()
    for vehicle_id, vehicle in vehicles.items():
        depot_id = vehicle["depot_id"]
        objective += f(vehicle, "fixed_dispatch_cost") * use[vehicle_id]
        for station_id in station_ids:
            objective += f(vehicle, "travel_cost_per_minute") * travel_minutes(depot_id, station_id, data) * x[vehicle_id, "START", station_id]
            objective += f(vehicle, "travel_cost_per_minute") * travel_minutes(station_id, depot_id, data) * x[vehicle_id, station_id, "END"]
            objective += float(scoring["handling_cost_per_minute"]) * service_expr(vehicle_id, station_id)
        for i_node in station_ids:
            for j_node in station_ids:
                if i_node != j_node:
                    objective += f(vehicle, "travel_cost_per_minute") * travel_minutes(i_node, j_node, data) * x[vehicle_id, i_node, j_node]
    for station_id, station in stations.items():
        objective += f(station, "priority_classic") * (
            float(scoring["classic_shortage_penalty_per_bike"]) * classic_shortage[station_id]
            + float(scoring["classic_surplus_penalty_per_bike"]) * classic_surplus[station_id]
        )
        objective += f(station, "priority_ebike") * (
            float(scoring["ebike_shortage_penalty_per_bike"]) * ebike_shortage[station_id]
            + float(scoring["ebike_surplus_penalty_per_bike"]) * ebike_surplus[station_id]
        )
    model.setObjective(objective, SCIP.MINIMIZE)
    model.optimize()

    if model.SolCount == 0:
        raise RuntimeError(f"No feasible incumbent found by reference solver. status={model.Status}")

    rows: list[dict[str, str]] = []
    for vehicle_id in vehicle_ids:
        current = "START"
        seq = 1
        seen: set[str] = set()
        while True:
            next_nodes = [
                j_node
                for (v, i_node, j_node) in arcs
                if v == vehicle_id and i_node == current and x[v, i_node, j_node].X > 0.5
            ]
            if not next_nodes:
                break
            nxt = next_nodes[0]
            if nxt == "END":
                break
            if nxt in seen:
                raise RuntimeError(f"Cycle detected while extracting route for {vehicle_id}")
            seen.add(nxt)
            station = stations[nxt]
            classic_delta = int(round(classic_deliver[vehicle_id, nxt].X - classic_pickup[vehicle_id, nxt].X))
            ebike_delta = int(round(ebike_deliver[vehicle_id, nxt].X - ebike_pickup[vehicle_id, nxt].X))
            arrival = float(t[vehicle_id, nxt].X)
            departure = arrival + service_minutes(station, classic_delta, ebike_delta)
            rows.append(
                {
                    "vehicle_id": vehicle_id,
                    "stop_sequence": str(seq),
                    "station_id": nxt,
                    "arrival_minute": f"{arrival:.6f}",
                    "departure_minute": f"{departure:.6f}",
                    "classic_delta": str(classic_delta),
                    "ebike_delta": str(ebike_delta),
                }
            )
            current = nxt
            seq += 1

    if output is None:
        output = env_dir / "submissions" / "solution.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="") as fobj:
        writer = csv.DictWriter(
            fobj,
            fieldnames=[
                "vehicle_id",
                "stop_sequence",
                "station_id",
                "arrival_minute",
                "departure_minute",
                "classic_delta",
                "ebike_delta",
            ],
        )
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
            "integer_variables": sum(1 for var in model.getVars() if var.VType == SCIP.INTEGER),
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
