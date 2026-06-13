#!/usr/bin/env python3
"""Small CVRPTW model with route extraction and independent replay."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from pyscipopt import Model, quicksum


def default_data() -> dict:
    return {
        "start": "S",
        "end": "T",
        "vehicles": {
            "V1": {"capacity": 7.0, "fixed_cost": 3.0},
            "V2": {"capacity": 7.0, "fixed_cost": 3.0},
        },
        "customers": {
            "A": {"demand": 2.0, "service": 1.0, "window": [1.0, 8.0]},
            "B": {"demand": 3.0, "service": 1.0, "window": [2.0, 11.0]},
            "C": {"demand": 2.0, "service": 1.0, "window": [4.0, 13.0]},
            "D": {"demand": 4.0, "service": 1.0, "window": [3.0, 15.0]},
        },
        "start_window": [0.0, 0.0],
        "end_window": [0.0, 24.0],
        "arcs": [
            ["S", "A", 2.0],
            ["S", "B", 4.0],
            ["S", "C", 5.0],
            ["S", "D", 6.0],
            ["A", "B", 2.0],
            ["A", "C", 4.0],
            ["A", "D", 5.0],
            ["B", "A", 2.0],
            ["B", "C", 2.0],
            ["B", "D", 3.0],
            ["C", "A", 4.0],
            ["C", "B", 2.0],
            ["C", "D", 2.0],
            ["D", "A", 5.0],
            ["D", "B", 3.0],
            ["D", "C", 2.0],
            ["A", "T", 4.0],
            ["B", "T", 3.0],
            ["C", "T", 3.0],
            ["D", "T", 2.0],
        ],
    }


def normalized_data(data: dict) -> dict:
    result = dict(data)
    result["vehicles"] = {
        str(key): dict(value) for key, value in data["vehicles"].items()
    }
    result["customers"] = {
        str(key): dict(value) for key, value in data["customers"].items()
    }
    result["start"] = str(data["start"])
    result["end"] = str(data["end"])
    result["arcs"] = [
        (str(left), str(right), float(cost)) for left, right, cost in data["arcs"]
    ]
    return result


def build_and_solve(data: dict, time_limit: float, gap: float) -> dict:
    data = normalized_data(data)
    start = data["start"]
    end = data["end"]
    vehicles = sorted(data["vehicles"])
    customers = sorted(data["customers"])
    nodes = [start, *customers, end]
    travel = {(left, right): cost for left, right, cost in data["arcs"]}
    arcs = sorted(travel)
    if len(arcs) != len(data["arcs"]):
        raise ValueError("duplicate arcs are not allowed")
    if any(left == right for left, right in arcs):
        raise ValueError("self loops are not allowed")

    earliest = {start: float(data["start_window"][0])}
    latest = {start: float(data["start_window"][1])}
    service = {start: 0.0, end: 0.0}
    demand = {start: 0.0, end: 0.0}
    earliest[end] = float(data["end_window"][0])
    latest[end] = float(data["end_window"][1])
    for customer, row in data["customers"].items():
        earliest[customer] = float(row["window"][0])
        latest[customer] = float(row["window"][1])
        service[customer] = float(row.get("service", 0.0))
        demand[customer] = float(row["demand"])
        if demand[customer] < 0:
            raise ValueError("this example supports delivery-only nonnegative demand")

    feasible_arcs = [
        (left, right)
        for left, right in arcs
        if left != end
        and right != start
        and left != right
        and earliest[left] + service[left] + travel[left, right] <= latest[right] + 1e-9
    ]
    out_arcs = {node: [] for node in nodes}
    in_arcs = {node: [] for node in nodes}
    for arc in feasible_arcs:
        out_arcs[arc[0]].append(arc)
        in_arcs[arc[1]].append(arc)
    for customer in customers:
        if not in_arcs[customer] or not out_arcs[customer]:
            raise ValueError(f"customer {customer} has no feasible predecessor/successor")

    model = Model("cvrptw")
    model.hideOutput()
    model.setParam("limits/time", time_limit)
    model.setParam("limits/gap", gap)

    used = {
        vehicle: model.addVar(vtype="B", name=f"used[{vehicle}]")
        for vehicle in vehicles
    }
    x = {
        (vehicle, left, right): model.addVar(
            vtype="B", name=f"x[{vehicle},{left},{right}]"
        )
        for vehicle in vehicles
        for left, right in feasible_arcs
    }
    visit = {
        (vehicle, customer): quicksum(
            x[vehicle, left, right]
            for left, right in in_arcs[customer]
        )
        for vehicle in vehicles
        for customer in customers
    }
    arrival = {
        (vehicle, node): model.addVar(
            lb=earliest[node],
            ub=latest[node],
            name=f"arrival[{vehicle},{node}]",
        )
        for vehicle in vehicles
        for node in nodes
    }
    load = {
        (vehicle, node): model.addVar(
            lb=0.0,
            ub=float(data["vehicles"][vehicle]["capacity"]),
            name=f"load[{vehicle},{node}]",
        )
        for vehicle in vehicles
        for node in [start, *customers]
    }

    for vehicle in vehicles:
        model.addCons(
            quicksum(x[(vehicle, *arc)] for arc in out_arcs[start]) == used[vehicle],
            name=f"depart[{vehicle}]",
        )
        model.addCons(
            quicksum(x[(vehicle, *arc)] for arc in in_arcs[end]) == used[vehicle],
            name=f"finish[{vehicle}]",
        )
        model.addCons(arrival[vehicle, start] == earliest[start])
        model.addCons(load[vehicle, start] == 0.0)
        for customer in customers:
            model.addCons(
                quicksum(x[(vehicle, *arc)] for arc in in_arcs[customer])
                == quicksum(x[(vehicle, *arc)] for arc in out_arcs[customer]),
                name=f"flow[{vehicle},{customer}]",
            )
            capacity = float(data["vehicles"][vehicle]["capacity"])
            model.addCons(
                load[vehicle, customer] >= demand[customer] * visit[vehicle, customer],
                name=f"load_lb[{vehicle},{customer}]",
            )
            model.addCons(
                load[vehicle, customer] <= capacity * visit[vehicle, customer],
                name=f"load_link[{vehicle},{customer}]",
            )

    for customer in customers:
        model.addCons(
            quicksum(visit[vehicle, customer] for vehicle in vehicles) == 1,
            name=f"cover[{customer}]",
        )

    for vehicle in vehicles:
        capacity = float(data["vehicles"][vehicle]["capacity"])
        for left, right in feasible_arcs:
            arc_used = x[vehicle, left, right]
            time_m = max(
                0.0,
                latest[left] + service[left] + travel[left, right] - earliest[right],
            )
            model.addCons(
                arrival[vehicle, right]
                >= arrival[vehicle, left] + service[left] + travel[left, right]
                - time_m * (1 - arc_used),
                name=f"time[{vehicle},{left},{right}]",
            )
            if right in customers:
                previous_load = 0.0 if left == start else load[vehicle, left]
                model.addCons(
                    load[vehicle, right]
                    >= previous_load
                    + demand[right]
                    - (capacity + demand[right]) * (1 - arc_used),
                    name=f"load_progress[{vehicle},{left},{right}]",
                )

    travel_cost = quicksum(
        travel[left, right] * x[vehicle, left, right]
        for vehicle in vehicles
        for left, right in feasible_arcs
    )
    fixed_cost = quicksum(
        float(data["vehicles"][vehicle].get("fixed_cost", 0.0)) * used[vehicle]
        for vehicle in vehicles
    )
    model.setObjective(travel_cost + fixed_cost, "minimize")
    model.optimize()

    status = str(model.getStatus())
    if model.getNSols() == 0:
        raise RuntimeError(f"no incumbent: status={status}")

    selected = {
        vehicle: [
            (left, right)
            for left, right in feasible_arcs
            if model.getVal(x[vehicle, left, right]) > 0.5
        ]
        for vehicle in vehicles
    }
    routes = extract_routes(start, end, customers, selected)
    validation = validate_routes(data, routes)
    solver_objective = float(model.getObjVal())
    if abs(validation["objective"] - solver_objective) > 1e-6:
        raise AssertionError("exported-route objective does not match solver objective")
    return {
        "status": status,
        "objective": solver_objective,
        "bound": float(model.getDualbound()),
        "gap": float(model.getGap()),
        "routes": routes,
        "validation": validation,
    }


def extract_routes(
    start: str,
    end: str,
    customers: list[str],
    selected: dict[str, list[tuple[str, str]]],
) -> dict[str, list[str]]:
    routes = {}
    customer_set = set(customers)
    for vehicle, arcs in selected.items():
        if not arcs:
            continue
        successor = {}
        for left, right in arcs:
            if left in successor:
                raise AssertionError(f"multiple successors for {vehicle}:{left}")
            successor[left] = right
        route = [start]
        seen = set()
        current = start
        while current != end:
            if current not in successor:
                raise AssertionError(f"route for {vehicle} terminates at {current}")
            current = successor[current]
            if current in seen:
                raise AssertionError(f"cycle in route for {vehicle}")
            seen.add(current)
            route.append(current)
        traversed = set(zip(route, route[1:]))
        if traversed != set(arcs):
            raise AssertionError(f"disconnected selected arcs for {vehicle}")
        if any(node not in customer_set | {start, end} for node in route):
            raise AssertionError("unknown node in route")
        routes[vehicle] = route
    return routes


def validate_routes(data: dict, routes: dict[str, list[str]]) -> dict:
    data = normalized_data(data)
    start = data["start"]
    end = data["end"]
    travel = {(left, right): cost for left, right, cost in data["arcs"]}
    served = []
    total_travel = 0.0
    total_fixed = 0.0
    replay = {}
    for vehicle, route in routes.items():
        if route[0] != start or route[-1] != end:
            raise AssertionError("invalid route endpoints")
        capacity = float(data["vehicles"][vehicle]["capacity"])
        clock = float(data["start_window"][0])
        load = 0.0
        events = []
        total_fixed += float(data["vehicles"][vehicle].get("fixed_cost", 0.0))
        for left, right in zip(route, route[1:]):
            if (left, right) not in travel:
                raise AssertionError(f"nonexistent arc {(left, right)}")
            clock += travel[left, right]
            total_travel += travel[left, right]
            if right == end:
                if clock > float(data["end_window"][1]) + 1e-7:
                    raise AssertionError("route finishes after depot closing")
                continue
            row = data["customers"][right]
            clock = max(clock, float(row["window"][0]))
            if clock > float(row["window"][1]) + 1e-7:
                raise AssertionError(f"time-window violation at {right}")
            load += float(row["demand"])
            if load > capacity + 1e-7:
                raise AssertionError(f"capacity violation for {vehicle}")
            served.append(right)
            events.append({"customer": right, "service_start": clock, "load": load})
            clock += float(row.get("service", 0.0))
        replay[vehicle] = events
    expected = sorted(data["customers"])
    if sorted(served) != expected:
        raise AssertionError(f"coverage mismatch: served={sorted(served)}, expected={expected}")
    objective = total_travel + total_fixed
    return {
        "objective": objective,
        "travel_cost": total_travel,
        "fixed_cost": total_fixed,
        "served_customers": sorted(served),
        "route_replay": replay,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path)
    parser.add_argument(
        "--time-limit",
        type=float,
        default=float(os.environ.get("ORCLAW_SOLVE_TIME_LIMIT_SECONDS", "30")),
    )
    parser.add_argument(
        "--gap",
        type=float,
        default=float(os.environ.get("ORCLAW_SCIP_GAP", "0.0005")),
    )
    args = parser.parse_args()
    data = json.loads(args.input.read_text()) if args.input else default_data()
    result = build_and_solve(data, args.time_limit, args.gap)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
