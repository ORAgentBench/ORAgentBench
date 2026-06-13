#!/usr/bin/env python3
"""Multi-commodity fixed-charge network flow with independent validation."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from pyscipopt import Model, quicksum


def default_data() -> dict:
    return {
        "nodes": ["A", "B", "C", "D"],
        "arcs": [
            {"from": "A", "to": "B", "capacity": 5.0, "cost": 1.0, "fixed_cost": 2.0},
            {"from": "A", "to": "C", "capacity": 4.0, "cost": 2.0, "fixed_cost": 1.0},
            {"from": "B", "to": "C", "capacity": 4.0, "cost": 1.0, "fixed_cost": 1.0},
            {"from": "B", "to": "D", "capacity": 5.0, "cost": 3.0, "fixed_cost": 0.0},
            {"from": "C", "to": "D", "capacity": 7.0, "cost": 1.0, "fixed_cost": 2.0},
        ],
        "commodities": {
            "K1": {"source": "A", "sink": "D", "demand": 4.0},
            "K2": {"source": "B", "sink": "D", "demand": 3.0},
        },
    }


def normalize(data: dict) -> dict:
    nodes = [str(node) for node in data["nodes"]]
    arcs = []
    seen = set()
    for row in data["arcs"]:
        arc = (str(row["from"]), str(row["to"]))
        if arc in seen:
            raise ValueError(f"duplicate arc: {arc}")
        seen.add(arc)
        if arc[0] == arc[1]:
            raise ValueError(f"self loop is not supported in this example: {arc}")
        arcs.append(
            {
                "from": arc[0],
                "to": arc[1],
                "capacity": float(row["capacity"]),
                "cost": float(row["cost"]),
                "fixed_cost": float(row.get("fixed_cost", 0.0)),
            }
        )
    commodities = {
        str(key): {
            "source": str(value["source"]),
            "sink": str(value["sink"]),
            "demand": float(value["demand"]),
        }
        for key, value in data["commodities"].items()
    }
    return {"nodes": nodes, "arcs": arcs, "commodities": commodities}


def solve_network(data: dict, time_limit: float, gap: float) -> dict:
    data = normalize(data)
    nodes = data["nodes"]
    node_set = set(nodes)
    commodities = sorted(data["commodities"])
    arc_rows = {
        (row["from"], row["to"]): row for row in data["arcs"]
    }
    arcs = sorted(arc_rows)
    for left, right in arcs:
        if left not in node_set or right not in node_set:
            raise ValueError(f"arc references unknown node: {(left, right)}")
        if arc_rows[left, right]["capacity"] < 0:
            raise ValueError("arc capacity must be nonnegative")

    out_arcs = {node: [] for node in nodes}
    in_arcs = {node: [] for node in nodes}
    for arc in arcs:
        out_arcs[arc[0]].append(arc)
        in_arcs[arc[1]].append(arc)

    for commodity, row in data["commodities"].items():
        if row["source"] not in node_set or row["sink"] not in node_set:
            raise ValueError(f"commodity {commodity} references unknown node")
        if row["source"] == row["sink"] or row["demand"] <= 0:
            raise ValueError(f"commodity {commodity} needs distinct endpoints and positive demand")

    model = Model("multicommodity_fixed_charge")
    model.hideOutput()
    model.setParam("limits/time", time_limit)
    model.setParam("limits/gap", gap)

    design_arcs = [
        arc for arc in arcs if abs(arc_rows[arc]["fixed_cost"]) > 1e-12
    ]
    active = {
        arc: model.addVar(vtype="B", name=f"active[{arc[0]},{arc[1]}]")
        for arc in design_arcs
    }
    flow = {
        (commodity, *arc): model.addVar(
            lb=0.0,
            ub=arc_rows[arc]["capacity"],
            name=f"flow[{commodity},{arc[0]},{arc[1]}]",
        )
        for commodity in commodities
        for arc in arcs
    }

    for commodity in commodities:
        source = data["commodities"][commodity]["source"]
        sink = data["commodities"][commodity]["sink"]
        demand = data["commodities"][commodity]["demand"]
        for node in nodes:
            balance = demand if node == source else -demand if node == sink else 0.0
            model.addCons(
                quicksum(flow[(commodity, *arc)] for arc in out_arcs[node])
                - quicksum(flow[(commodity, *arc)] for arc in in_arcs[node])
                == balance,
                name=f"balance[{commodity},{node}]",
            )

    for arc in arcs:
        capacity_rhs = arc_rows[arc]["capacity"]
        if arc in active:
            capacity_rhs *= active[arc]
        model.addCons(
            quicksum(flow[(commodity, *arc)] for commodity in commodities)
            <= capacity_rhs,
            name=f"shared_capacity[{arc[0]},{arc[1]}]",
        )

    variable_cost = quicksum(
        arc_rows[arc]["cost"] * flow[(commodity, *arc)]
        for commodity in commodities
        for arc in arcs
    )
    fixed_cost = quicksum(
        arc_rows[arc]["fixed_cost"] * active[arc] for arc in design_arcs
    )
    model.setObjective(variable_cost + fixed_cost, "minimize")
    model.optimize()

    status = str(model.getStatus())
    if model.getNSols() == 0:
        raise RuntimeError(f"no incumbent: status={status}")

    exported_flow = []
    for commodity in commodities:
        for arc in arcs:
            quantity = float(model.getVal(flow[(commodity, *arc)]))
            if quantity > 1e-9:
                exported_flow.append(
                    {
                        "commodity": commodity,
                        "from": arc[0],
                        "to": arc[1],
                        "quantity": quantity,
                    }
                )
    exported_active = [
        {"from": arc[0], "to": arc[1]}
        for arc in design_arcs
        if model.getVal(active[arc]) > 0.5
    ]
    validation = validate_export(data, exported_flow, exported_active)
    solver_objective = float(model.getObjVal())
    if abs(validation["objective"] - solver_objective) > 1e-6:
        raise AssertionError("exported objective does not match solver objective")
    return {
        "status": status,
        "objective": solver_objective,
        "bound": float(model.getDualbound()),
        "gap": float(model.getGap()),
        "active_arcs": exported_active,
        "flows": exported_flow,
        "validation": validation,
    }


def validate_export(
    data: dict,
    exported_flow: list[dict],
    exported_active: list[dict],
) -> dict:
    data = normalize(data)
    nodes = data["nodes"]
    commodities = data["commodities"]
    arc_rows = {(row["from"], row["to"]): row for row in data["arcs"]}
    active = {(row["from"], row["to"]) for row in exported_active}
    if any(arc not in arc_rows for arc in active):
        raise AssertionError("activation export contains an unknown arc")
    quantities = {}
    for row in exported_flow:
        commodity = row["commodity"]
        arc = (row["from"], row["to"])
        quantity = float(row["quantity"])
        if commodity not in commodities:
            raise AssertionError(f"unknown commodity: {commodity}")
        if arc not in arc_rows:
            raise AssertionError(f"unknown arc: {arc}")
        if quantity < -1e-9:
            raise AssertionError("negative flow")
        key = (commodity, *arc)
        quantities[key] = quantities.get(key, 0.0) + quantity

    max_balance_residual = 0.0
    for commodity, row in commodities.items():
        for node in nodes:
            outflow = sum(
                quantities.get((commodity, left, right), 0.0)
                for left, right in arc_rows
                if left == node
            )
            inflow = sum(
                quantities.get((commodity, left, right), 0.0)
                for left, right in arc_rows
                if right == node
            )
            expected = (
                row["demand"]
                if node == row["source"]
                else -row["demand"]
                if node == row["sink"]
                else 0.0
            )
            residual = outflow - inflow - expected
            max_balance_residual = max(max_balance_residual, abs(residual))
            if abs(residual) > 1e-7:
                raise AssertionError(
                    f"balance violation for {(commodity, node)}: {residual}"
                )

    max_capacity_violation = 0.0
    for arc, arc_data in arc_rows.items():
        total = sum(
            quantities.get((commodity, *arc), 0.0) for commodity in commodities
        )
        violation = total - arc_data["capacity"]
        max_capacity_violation = max(max_capacity_violation, violation)
        if violation > 1e-7:
            raise AssertionError(f"capacity violation on {arc}: {violation}")
        if (
            total > 1e-9
            and abs(arc_data["fixed_cost"]) > 1e-12
            and arc not in active
        ):
            raise AssertionError(f"positive flow on inactive arc: {arc}")

    variable_cost = sum(
        arc_rows[left, right]["cost"] * quantity
        for (commodity, left, right), quantity in quantities.items()
    )
    fixed_cost = sum(arc_rows[arc]["fixed_cost"] for arc in active)
    return {
        "objective": variable_cost + fixed_cost,
        "variable_cost": variable_cost,
        "fixed_cost": fixed_cost,
        "max_balance_residual": max_balance_residual,
        "max_capacity_violation": max(0.0, max_capacity_violation),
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
    result = solve_network(data, args.time_limit, args.gap)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
