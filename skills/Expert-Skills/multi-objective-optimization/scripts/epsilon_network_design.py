#!/usr/bin/env python3
"""Cost-service facility-location frontier using epsilon constraints."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pyscipopt import Model, quicksum


def default_data() -> dict:
    return {
        "facilities": {
            "F1": {"fixed_cost": 300.0, "capacity": 90.0},
            "F2": {"fixed_cost": 220.0, "capacity": 140.0},
            "F3": {"fixed_cost": 300.0, "capacity": 70.0},
        },
        "customers": {
            "C1": {"demand": 35.0},
            "C2": {"demand": 30.0},
            "C3": {"demand": 40.0},
            "C4": {"demand": 25.0},
        },
        "distance": {
            "C1": {"F1": 2.0, "F2": 7.0, "F3": 5.0},
            "C2": {"F1": 3.0, "F2": 4.0, "F3": 6.0},
            "C3": {"F1": 8.0, "F2": 2.0, "F3": 5.0},
            "C4": {"F1": 7.0, "F2": 5.0, "F3": 2.0},
        },
        "transport_cost_per_distance_unit": 1.0,
        "frontier_points": 9,
    }


def build_model(data: dict, objective: str, service_limit: float | None = None):
    facilities = sorted(data["facilities"])
    customers = sorted(data["customers"])
    model = Model(f"network_{objective}")
    model.hideOutput()

    opened = {
        facility: model.addVar(vtype="B", name=f"open[{facility}]")
        for facility in facilities
    }
    assign = {
        (customer, facility): model.addVar(
            vtype="B",
            name=f"assign[{customer},{facility}]",
        )
        for customer in customers
        for facility in facilities
    }

    for customer in customers:
        model.addCons(
            quicksum(assign[customer, facility] for facility in facilities) == 1,
            name=f"assign_once[{customer}]",
        )
    for facility in facilities:
        model.addCons(
            quicksum(
                float(data["customers"][customer]["demand"])
                * assign[customer, facility]
                for customer in customers
            )
            <= float(data["facilities"][facility]["capacity"]) * opened[facility],
            name=f"capacity[{facility}]",
        )
        for customer in customers:
            model.addCons(
                assign[customer, facility] <= opened[facility],
                name=f"open_link[{customer},{facility}]",
            )

    fixed_cost = quicksum(
        float(data["facilities"][facility]["fixed_cost"]) * opened[facility]
        for facility in facilities
    )
    service_distance = quicksum(
        float(data["customers"][customer]["demand"])
        * float(data["distance"][customer][facility])
        * assign[customer, facility]
        for customer in customers
        for facility in facilities
    )
    transport_cost = (
        float(data["transport_cost_per_distance_unit"]) * service_distance
    )
    total_cost = fixed_cost + transport_cost

    if service_limit is not None:
        model.addCons(
            service_distance <= service_limit,
            name="service_epsilon",
        )
    if objective == "cost":
        model.setObjective(total_cost, "minimize")
    elif objective == "service":
        model.setObjective(service_distance, "minimize")
    else:
        raise ValueError(f"unknown objective: {objective}")

    return model, opened, assign, total_cost, service_distance


def solve_point(
    data: dict,
    objective: str,
    service_limit: float | None,
    time_limit: float,
) -> dict | None:
    model, opened, assign, total_cost, service_distance = build_model(
        data,
        objective,
        service_limit,
    )
    model.setParam("limits/time", time_limit)
    model.optimize()
    if model.getNSols() == 0:
        return None

    facilities = sorted(data["facilities"])
    customers = sorted(data["customers"])
    assignment = {
        customer: next(
            facility
            for facility in facilities
            if model.getVal(assign[customer, facility]) > 0.5
        )
        for customer in customers
    }
    return {
        "status": str(model.getStatus()),
        "bound": model.getDualbound(),
        "gap": model.getGap(),
        "cost": model.getVal(total_cost),
        "service_distance": model.getVal(service_distance),
        "service_limit": service_limit,
        "open_facilities": [
            facility
            for facility in facilities
            if model.getVal(opened[facility]) > 0.5
        ],
        "assignment": assignment,
    }


def dominates(a: dict, b: dict, tolerance: float = 1e-8) -> bool:
    keys = ("cost", "service_distance")
    return (
        all(a[key] <= b[key] + tolerance for key in keys)
        and any(a[key] < b[key] - tolerance for key in keys)
    )


def pareto_filter(points: list[dict], tolerance: float = 1e-8) -> list[dict]:
    unique = []
    for point in points:
        if not any(
            abs(point["cost"] - other["cost"]) <= tolerance
            and abs(point["service_distance"] - other["service_distance"]) <= tolerance
            for other in unique
        ):
            unique.append(point)
    nondominated = [
        point
        for point in unique
        if not any(
            dominates(other, point, tolerance)
            for other in unique
            if other is not point
        )
    ]
    return sorted(nondominated, key=lambda point: point["service_distance"])


def generate_frontier(data: dict, time_limit: float) -> dict:
    min_cost = solve_point(data, "cost", None, time_limit)
    min_service = solve_point(data, "service", None, time_limit)
    if min_cost is None or min_service is None:
        raise RuntimeError("failed to solve single-objective endpoints")

    low = min_service["service_distance"]
    high = min_cost["service_distance"]
    count = max(2, int(data.get("frontier_points", 9)))
    limits = [
        low + index * (high - low) / (count - 1)
        for index in range(count)
    ]
    candidates = [min_cost, min_service]
    for limit in limits:
        point = solve_point(data, "cost", limit, time_limit)
        if point is not None:
            candidates.append(point)

    frontier = pareto_filter(candidates)
    return {
        "cost_endpoint": min_cost,
        "service_endpoint": min_service,
        "frontier": frontier,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path)
    parser.add_argument("--time-limit", type=float, default=30.0)
    args = parser.parse_args()
    data = json.loads(args.input.read_text()) if args.input else default_data()
    print(json.dumps(generate_frontier(data, args.time_limit), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
