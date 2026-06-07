#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import sys

from pyscipopt import Model, quicksum

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_solution import DEFAULT_ENV_DIR, b, dist, evaluate, f, load_data, node_zone, rule_specificity, traffic_travel_time  # noqa: E402


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[Model, dict, dict]:
    data = load_data(env_dir)
    model = Model("IndustryOR_36_medium_cbd_vrptw")
    customers = data["customers"]
    vehicles = data["vehicles"]
    depot_id = "DEPOT"
    customer_ids = list(customers)
    vehicle_ids = list(vehicles)
    nodes = [depot_id] + customer_ids
    big_m = 2000.0

    def node_row(node_id: str) -> dict:
        return data["depot"] if node_id == depot_id else customers[node_id]

    x = {
        (i, j, k): model.addVar(vtype="B", name=f"x[{i},{j},{k}]")
        for k in vehicle_ids
        for i in nodes
        for j in nodes
        if i != j
    }
    visit = {
        (i, k): model.addVar(vtype="B", name=f"visit[{i},{k}]")
        for i in customer_ids
        for k in vehicle_ids
    }
    use = {k: model.addVar(vtype="B", name=f"use[{k}]") for k in vehicle_ids}
    start = {
        (i, k): model.addVar(lb=0.0, ub=1300.0, vtype="C", name=f"start[{i},{k}]")
        for i in customer_ids
        for k in vehicle_ids
    }
    onboard_after = {
        (i, k): model.addVar(lb=0.0, ub=f(vehicles[k], "capacity_units"), vtype="C", name=f"onboard_after[{i},{k}]")
        for i in customer_ids
        for k in vehicle_ids
    }
    break_at = {
        (i, k): model.addVar(vtype="B", name=f"break_at[{i},{k}]")
        for i in customer_ids
        for k in vehicle_ids
    }
    q = {}
    for i in customer_ids:
        for k in vehicle_ids:
            for appt in data["appts_by_customer"][i]:
                q[(i, k, appt["appointment_id"])] = model.addVar(vtype="B", name=f"appt[{i},{k},{appt['appointment_id']}]")

    def zone_for_node(node_id: str) -> str:
        return "DEPOT" if node_id == depot_id else node_zone(data, customers[node_id])

    def traffic_rule_for_period(period_id: str, from_zone: str, to_zone: str, vehicle_type: str) -> dict[str, str] | None:
        best: tuple[int, dict[str, str]] | None = None
        for rule in data["traffic_rules"]:
            if rule["period_id"] != period_id:
                continue
            score = rule_specificity(rule, from_zone, to_zone, vehicle_type)
            if score is None:
                continue
            if best is None or score > best[0]:
                best = (score, rule)
        return best[1] if best else None

    def traffic_multiplier_allowed(i: str, j: str, k: str, period_id: str) -> tuple[float, bool]:
        rule = traffic_rule_for_period(period_id, zone_for_node(i), zone_for_node(j), vehicles[k]["vehicle_type"])
        if rule is None:
            return 1.0, True
        return f(rule, "travel_time_multiplier"), b(rule, "allowed")

    arc_period = {
        (i, j, k, period["period_id"]): model.addVar(vtype="B", name=f"arc_period[{i},{j},{k},{period['period_id']}]")
        for (i, j, k) in x
        for period in data["traffic_periods"]
    }

    objective = quicksum(
        dist(node_row(i), node_row(j)) * x[i, j, k]
        for (i, j, k) in x
    )
    model.setObjective(objective, "minimize")

    for i in customer_ids:
        model.addCons(quicksum(visit[i, k] for k in vehicle_ids) == 1, name=f"serve_once[{i}]")

    for k in vehicle_ids:
        model.addCons(quicksum(x[depot_id, j, k] for j in customer_ids) == use[k], name=f"depot_out[{k}]")
        model.addCons(quicksum(x[i, depot_id, k] for i in customer_ids) == use[k], name=f"depot_in[{k}]")
        initial_load = quicksum(f(customers[i], "demand_units") * visit[i, k] for i in customer_ids)
        model.addCons(
            initial_load <= f(vehicles[k], "capacity_units"),
            name=f"capacity[{k}]",
        )
        model.addCons(
            quicksum(dist(node_row(i), node_row(j)) * x[i, j, k] for i in nodes for j in nodes if i != j)
            <= data["distance_limits"][k],
            name=f"route_distance_limit[{k}]",
        )
        vehicle_type = vehicles[k]["vehicle_type"]
        if vehicle_type in data["vehicle_stop_limits"]:
            model.addCons(
                quicksum(visit[i, k] for i in customer_ids) <= data["vehicle_stop_limits"][vehicle_type],
                name=f"vehicle_stop_limit[{k}]",
            )
        for i in customer_ids:
            model.addCons(quicksum(x[i, j, k] for j in nodes if j != i) == visit[i, k], name=f"flow_out[{i},{k}]")
            model.addCons(quicksum(x[j, i, k] for j in nodes if j != i) == visit[i, k], name=f"flow_in[{i},{k}]")
            model.addCons(visit[i, k] <= use[k], name=f"visit_use[{i},{k}]")
            model.addCons(onboard_after[i, k] <= f(vehicles[k], "capacity_units") * visit[i, k], name=f"onboard_visit[{i},{k}]")
            model.addCons(break_at[i, k] <= visit[i, k], name=f"break_visit[{i},{k}]")
            vehicle_type = vehicles[k]["vehicle_type"]
            zone = customers[i]["zone"]
            if not data["access"].get((vehicle_type, zone), False):
                model.addCons(visit[i, k] == 0, name=f"zone_access[{i},{k}]")
            appts = data["appts_by_customer"][i]
            model.addCons(
                quicksum(q[i, k, appt["appointment_id"]] for appt in appts) == visit[i, k],
                name=f"choose_appt[{i},{k}]",
            )
            model.addCons(
                start[i, k] >= quicksum(f(appt, "window_start") * q[i, k, appt["appointment_id"]] for appt in appts),
                name=f"appt_start_lb[{i},{k}]",
            )
            model.addCons(
                start[i, k] <= quicksum(f(appt, "window_end") * q[i, k, appt["appointment_id"]] for appt in appts) + big_m * (1 - visit[i, k]),
                name=f"appt_start_ub[{i},{k}]",
            )
            model.addCons(start[i, k] <= big_m * visit[i, k], name=f"unused_start[{i},{k}]")

        for j in customer_ids:
            first_stop_load = initial_load - f(customers[j], "demand_units") + f(customers[j], "pickup_units")
            model.addCons(
                onboard_after[j, k] >= first_stop_load - 500.0 * (1 - x[depot_id, j, k]),
                name=f"load_from_depot_lb[{j},{k}]",
            )
            model.addCons(
                onboard_after[j, k] <= first_stop_load + 500.0 * (1 - x[depot_id, j, k]),
                name=f"load_from_depot_ub[{j},{k}]",
            )
        for i in customer_ids:
            for j in customer_ids:
                if i == j:
                    continue
                next_stop_load = onboard_after[i, k] - f(customers[j], "demand_units") + f(customers[j], "pickup_units")
                model.addCons(
                    onboard_after[j, k] >= next_stop_load - 500.0 * (1 - x[i, j, k]),
                    name=f"load_arc_lb[{i},{j},{k}]",
                )
                model.addCons(
                    onboard_after[j, k] <= next_stop_load + 500.0 * (1 - x[i, j, k]),
                    name=f"load_arc_ub[{i},{j},{k}]",
                )
        model.addCons(quicksum(break_at[i, k] for i in customer_ids) >= use[k], name=f"driver_break[{k}]")

    for (i, j, k), arc_var in x.items():
        model.addCons(
            quicksum(arc_period[i, j, k, period["period_id"]] for period in data["traffic_periods"]) == arc_var,
            name=f"choose_traffic_period[{i},{j},{k}]",
        )
        departure = f(vehicles[k], "shift_start") if i == depot_id else start[i, k] + f(customers[i], "service_minutes")
        for period in data["traffic_periods"]:
            period_id = period["period_id"]
            y = arc_period[i, j, k, period_id]
            multiplier, allowed = traffic_multiplier_allowed(i, j, k, period_id)
            if not allowed:
                model.addCons(y == 0, name=f"forbid_traffic_arc[{i},{j},{k},{period_id}]")
            model.addCons(departure >= f(period, "start_minute") - big_m * (1 - y), name=f"period_start[{i},{j},{k},{period_id}]")
            model.addCons(departure <= f(period, "end_minute") + big_m * (1 - y), name=f"period_end[{i},{j},{k},{period_id}]")
            travel = dist(node_row(i), node_row(j)) * multiplier
            if j != depot_id:
                model.addCons(
                    start[j, k] >= departure + travel - big_m * (1 - y),
                    name=f"time_arc_period[{i},{j},{k},{period_id}]",
                )
                model.addCons(
                    start[j, k] >= departure + travel + f(data["driver_break_rules"][0], "required_break_minutes") - big_m * (2 - y - break_at[j, k]),
                    name=f"break_wait[{i},{j},{k},{period_id}]",
                )
                model.addCons(
                    departure + travel <= f(vehicles[k], "shift_start") + f(data["driver_break_rules"][0], "max_continuous_duty_minutes") + big_m * (2 - y - break_at[j, k]),
                    name=f"break_before_threshold[{i},{j},{k},{period_id}]",
                )

    for (dock_id, capacity_group), limit in data["dock_capacity"].items():
        terms = []
        for i in customer_ids:
            for k in vehicle_ids:
                for appt in data["appts_by_customer"][i]:
                    if appt["dock_id"] == dock_id and appt["capacity_group"] == capacity_group:
                        terms.append(q[i, k, appt["appointment_id"]])
        if terms:
            model.addCons(quicksum(terms) <= limit, name=f"dock_cap[{dock_id},{capacity_group}]")

    for k in vehicle_ids:
        for i in customer_ids:
            return_limit = min(f(vehicles[k], "shift_end"), f(vehicles[k], "shift_start") + f(vehicles[k], "max_route_minutes"))
            departure = start[i, k] + f(customers[i], "service_minutes")
            for period in data["traffic_periods"]:
                period_id = period["period_id"]
                multiplier, _allowed = traffic_multiplier_allowed(i, depot_id, k, period_id)
                model.addCons(
                    departure + dist(customers[i], data["depot"]) * multiplier
                    <= return_limit + big_m * (1 - arc_period[i, depot_id, k, period_id]),
                    name=f"return_time[{i},{k},{period_id}]",
                )

    for rule in data["escort_rules"]:
        first = rule["first_customer_id"]
        second = rule["second_customer_id"]
        for k in vehicle_ids:
            model.addCons(visit[first, k] == visit[second, k], name=f"escort_same_vehicle[{rule['rule_id']},{k}]")
            model.addCons(
                start[second, k] >= start[first, k] + f(customers[first], "service_minutes") + dist(customers[first], customers[second]) - big_m * (1 - visit[first, k]),
                name=f"escort_order[{rule['rule_id']},{k}]",
            )
            model.addCons(
                start[second, k] - start[first, k] <= f(rule, "max_start_gap_minutes") + big_m * (1 - visit[first, k]),
                name=f"escort_gap[{rule['rule_id']},{k}]",
            )

    for row in data["route_pair_conflicts"]:
        a = row["customer_id"]
        conflict = row["conflict_customer_id"]
        for k in vehicle_ids:
            model.addCons(visit[a, k] + visit[conflict, k] <= 1, name=f"route_conflict[{a},{conflict},{k}]")

    return model, data, {"x": x, "visit": visit, "use": use, "start": start, "appt": q, "onboard_after": onboard_after, "arc_period": arc_period, "break_at": break_at}


def extract_route(model: Model, data: dict, variables: dict, vehicle_id: str) -> list[str]:
    x = variables["x"]
    if model.getVal(variables["use"][vehicle_id]) < 0.5:
        return []
    route: list[str] = []
    current = "DEPOT"
    seen = set()
    while True:
        next_nodes = [
            j
            for (i, j, k), var in x.items()
            if i == current and k == vehicle_id and model.getVal(var) > 0.5
        ]
        if not next_nodes:
            break
        nxt = next_nodes[0]
        if nxt == "DEPOT":
            break
        if nxt in seen:
            raise RuntimeError(f"Cycle detected on {vehicle_id}: {route} -> {nxt}")
        route.append(nxt)
        seen.add(nxt)
        current = nxt
    return route


def selected_appointment(model: Model, data: dict, variables: dict, customer_id: str, vehicle_id: str) -> str:
    for appt in data["appts_by_customer"][customer_id]:
        var = variables["appt"][customer_id, vehicle_id, appt["appointment_id"]]
        if model.getVal(var) > 0.5:
            return appt["appointment_id"]
    raise RuntimeError(f"No appointment selected for {customer_id}/{vehicle_id}")


def write_solution(path: Path, model: Model, data: dict, variables: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    boundary_epsilon = 0.01
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(
            fobj,
            fieldnames=[
                "vehicle_id",
                "stop_sequence",
                "customer_id",
                "appointment_id",
                "arrival_time",
                "service_start_time",
                "departure_time",
            ],
        )
        writer.writeheader()
        for vehicle_id in data["vehicles"]:
            route = extract_route(model, data, variables, vehicle_id)
            current = data["depot"]
            current_departure = f(data["vehicles"][vehicle_id], "shift_start")
            current_is_depot = True
            for seq, customer_id in enumerate(route, start=1):
                customer = data["customers"][customer_id]
                travel, traffic_error = traffic_travel_time(
                    data,
                    current,
                    customer,
                    data["vehicles"][vehicle_id]["vehicle_type"],
                    current_departure,
                    from_is_depot=current_is_depot,
                )
                if traffic_error:
                    raise RuntimeError(f"Reference route uses forbidden traffic arc: {vehicle_id} {traffic_error}")
                arrival = current_departure + travel
                appointment_id = selected_appointment(model, data, variables, customer_id, vehicle_id)
                appointment = data["appointment_by_id"][appointment_id]
                service_start = model.getVal(variables["start"][customer_id, vehicle_id])
                departure = service_start + f(customer, "service_minutes")
                if seq < len(route):
                    next_customer = data["customers"][route[seq]]
                    _next_travel, next_error = traffic_travel_time(
                        data,
                        customer,
                        next_customer,
                        data["vehicles"][vehicle_id]["vehicle_type"],
                        departure,
                    )
                    if next_error:
                        adjusted_departure = departure + boundary_epsilon
                        _adjusted_travel, adjusted_error = traffic_travel_time(
                            data,
                            customer,
                            next_customer,
                            data["vehicles"][vehicle_id]["vehicle_type"],
                            adjusted_departure,
                        )
                        adjusted_start = service_start + boundary_epsilon
                        if adjusted_error is None and adjusted_start <= f(appointment, "window_end") + 1e-9:
                            service_start = adjusted_start
                            departure = adjusted_departure
                writer.writerow({
                    "vehicle_id": vehicle_id,
                    "stop_sequence": seq,
                    "customer_id": customer_id,
                    "appointment_id": appointment_id,
                    "arrival_time": f"{arrival:.6f}",
                    "service_start_time": f"{service_start:.6f}",
                    "departure_time": f"{departure:.6f}",
                })
                current = customer
                current_departure = departure
                current_is_depot = False


def solve(env_dir: Path, output: Path, time_limit: float, mip_gap: float, quiet: bool) -> dict:
    model, data, variables = build_model(env_dir)
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))
    if quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    status = str(model.getStatus())
    if status.lower() not in {"optimal", "timelimit", "gaplimit"}:
        raise RuntimeError(f"reference solve ended with status {status}")
    if model.getNSols() == 0:
        raise RuntimeError(f"reference solve found no incumbent; status {status}")
    write_solution(output, model, data, variables)
    evaluation = evaluate(output, env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(f"reference solution failed evaluator: {json.dumps(evaluation, indent=2)}")
    try:
        best_bound = float(model.getDualbound())
    except Exception:
        best_bound = None
    return {
        "status": status,
        "objective": float(evaluation["objective"]),
        "total_distance": float(evaluation["total_distance"]),
        "best_bound": best_bound,
        "mip_gap": mip_gap,
        "time_limit_seconds": time_limit,
        "solution_path": str(output),
        "evaluation": evaluation,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve IndustryOR_36_medium reference model.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/IndustryOR_36_medium_reference_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = solve(args.env_dir, args.output, args.time_limit, args.mip_gap, args.quiet)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
