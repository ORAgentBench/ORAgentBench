#!/usr/bin/env python3
"""Two-stage production planning with expected recourse cost and CVaR."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pyscipopt import Model, quicksum


def default_data() -> dict:
    return {
        "products": ["A", "B"],
        "capacity": 180.0,
        "production_cost": {"A": 2.0, "B": 2.5},
        "holding_cost": {"A": 0.4, "B": 0.5},
        "backorder_cost": {"A": 8.0, "B": 10.0},
        "alpha": 0.8,
        "risk_weight": 0.25,
        "scenarios": [
            {
                "id": "low",
                "probability": 0.25,
                "demand": {"A": 60.0, "B": 55.0},
            },
            {
                "id": "base",
                "probability": 0.50,
                "demand": {"A": 90.0, "B": 80.0},
            },
            {
                "id": "high",
                "probability": 0.25,
                "demand": {"A": 120.0, "B": 105.0},
            },
        ],
    }


def solve(data: dict, time_limit: float) -> dict:
    products = list(data["products"])
    scenarios = list(data["scenarios"])
    probability = {row["id"]: float(row["probability"]) for row in scenarios}
    if any(value < 0 for value in probability.values()):
        raise ValueError("scenario probabilities must be nonnegative")
    if abs(sum(probability.values()) - 1.0) > 1e-9:
        raise ValueError("scenario probabilities must sum to one")

    alpha = float(data["alpha"])
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0,1)")

    model = Model("two_stage_cvar")
    model.hideOutput()
    model.setParam("limits/time", time_limit)

    produce = {
        product: model.addVar(lb=0.0, name=f"produce[{product}]")
        for product in products
    }
    inventory = {}
    backlog = {}
    for scenario in scenarios:
        scenario_id = scenario["id"]
        for product in products:
            inventory[scenario_id, product] = model.addVar(
                lb=0.0,
                name=f"inventory[{scenario_id},{product}]",
            )
            backlog[scenario_id, product] = model.addVar(
                lb=0.0,
                name=f"backlog[{scenario_id},{product}]",
            )

    model.addCons(
        quicksum(produce[product] for product in products)
        <= float(data["capacity"]),
        name="first_stage_capacity",
    )

    scenario_loss = {}
    for scenario in scenarios:
        scenario_id = scenario["id"]
        for product in products:
            model.addCons(
                produce[product] + backlog[scenario_id, product]
                == float(scenario["demand"][product])
                + inventory[scenario_id, product],
                name=f"balance[{scenario_id},{product}]",
            )
        scenario_loss[scenario_id] = quicksum(
            float(data["holding_cost"][product])
            * inventory[scenario_id, product]
            + float(data["backorder_cost"][product])
            * backlog[scenario_id, product]
            for product in products
        )

    eta = model.addVar(lb=None, ub=None, name="eta")
    excess = {
        scenario["id"]: model.addVar(lb=0.0, name=f"excess[{scenario['id']}]")
        for scenario in scenarios
    }
    for scenario in scenarios:
        scenario_id = scenario["id"]
        model.addCons(
            excess[scenario_id] >= scenario_loss[scenario_id] - eta,
            name=f"cvar_excess[{scenario_id}]",
        )

    first_stage_cost = quicksum(
        float(data["production_cost"][product]) * produce[product]
        for product in products
    )
    expected_loss = quicksum(
        probability[scenario_id] * scenario_loss[scenario_id]
        for scenario_id in probability
    )
    cvar = eta + quicksum(
        probability[scenario_id] * excess[scenario_id]
        for scenario_id in probability
    ) / (1.0 - alpha)
    model.setObjective(
        first_stage_cost + expected_loss + float(data["risk_weight"]) * cvar,
        "minimize",
    )
    model.optimize()

    status = str(model.getStatus())
    if model.getNSols() == 0:
        return {"status": status}

    production = {
        product: model.getVal(produce[product])
        for product in products
    }
    outcomes = []
    for scenario in scenarios:
        scenario_id = scenario["id"]
        outcomes.append(
            {
                "scenario": scenario_id,
                "probability": probability[scenario_id],
                "inventory": {
                    product: model.getVal(inventory[scenario_id, product])
                    for product in products
                },
                "backlog": {
                    product: model.getVal(backlog[scenario_id, product])
                    for product in products
                },
                "loss": model.getVal(scenario_loss[scenario_id]),
            }
        )

    expected_value = sum(row["probability"] * row["loss"] for row in outcomes)
    sorted_losses = sorted(
        ((row["loss"], row["probability"]) for row in outcomes),
        reverse=True,
    )
    tail_mass = 1.0 - alpha
    remaining = tail_mass
    weighted_tail = 0.0
    for loss, mass in sorted_losses:
        take = min(mass, remaining)
        weighted_tail += take * loss
        remaining -= take
        if remaining <= 1e-12:
            break
    empirical_cvar = weighted_tail / tail_mass

    return {
        "status": status,
        "objective": model.getObjVal(),
        "bound": model.getDualbound(),
        "gap": model.getGap(),
        "production": production,
        "first_stage_cost": sum(
            float(data["production_cost"][product]) * production[product]
            for product in products
        ),
        "expected_recourse_loss": expected_value,
        "cvar": model.getVal(cvar),
        "empirical_cvar_check": empirical_cvar,
        "outcomes": outcomes,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path)
    parser.add_argument("--time-limit", type=float, default=30.0)
    args = parser.parse_args()
    data = json.loads(args.input.read_text()) if args.input else default_data()
    print(json.dumps(solve(data, args.time_limit), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
