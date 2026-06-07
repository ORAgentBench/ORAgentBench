#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

from pyscipopt import Model, quicksum

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_solution import DEFAULT_ENV_DIR, b, evaluate, f, load_data  # noqa: E402


PATH_TYPES = ("primary", "backup")


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[Model, dict, dict]:
    data = load_data(env_dir)
    config = data["config"]
    links = data["links"]
    services = data["services"]
    nodes = list(data["nodes"])
    model = Model("IndustryOR_100_multi_service_protected_routing")
    max_capacity = max(f(link, "capacity_mbps") for link in links.values())
    risk_groups = sorted({link["risk_group"] for link in links.values() if link["risk_group"].strip()})
    slots = list(data["slots"])

    x = {
        (service_id, path_type, link_id): model.addVar(vtype="B", name=f"x[{service_id},{path_type},{link_id}]")
        for service_id in services
        for path_type in PATH_TYPES
        for link_id in links
    }
    slot_choice = {
        (service_id, path_type, slot): model.addVar(vtype="B", name=f"slot[{service_id},{path_type},{slot}]")
        for service_id in services
        for path_type in PATH_TYPES
        for slot in slots
    }
    affected_by_outage = {
        (service_id, risk_group): model.addVar(vtype="B", name=f"affected[{service_id},{risk_group}]")
        for service_id in services
        for risk_group in risk_groups
    }
    active_in_outage = {
        (service_id, risk_group, link_id): model.addVar(vtype="B", name=f"active[{service_id},{risk_group},{link_id}]")
        for service_id in services
        for risk_group in risk_groups
        for link_id in links
    }
    z_primary = {
        service_id: model.addVar(lb=0.0, ub=max_capacity, vtype="C", name=f"primary_bottleneck[{service_id}]")
        for service_id in services
    }
    z_backup = {
        service_id: model.addVar(lb=0.0, ub=max_capacity, vtype="C", name=f"backup_bottleneck[{service_id}]")
        for service_id in services
    }

    total_latency = quicksum(
        0.001 * f(link, "latency_ms") * x[service_id, path_type, link_id]
        for service_id in services
        for path_type in PATH_TYPES
        for link_id, link in links.items()
    )
    model.setObjective(
        quicksum(f(service, "objective_weight") * z_primary[service_id] for service_id, service in services.items())
        - total_latency,
        "maximize",
    )

    for service_id, service in services.items():
        source = service["origin_node"]
        sink = service["destination_node"]
        service_node = service["service_node"]
        forbidden_provider = service.get("primary_forbidden_provider", "").strip()

        for path_type in PATH_TYPES:
            model.addCons(quicksum(slot_choice[service_id, path_type, slot] for slot in slots) == 1, name=f"choose_slot[{service_id},{path_type}]")
            for link_id, link in links.items():
                allowed_key = "primary_allowed" if path_type == "primary" else "backup_allowed"
                if not b(link, allowed_key):
                    model.addCons(x[service_id, path_type, link_id] == 0, name=f"eligibility[{service_id},{path_type},{link_id}]")
                if path_type == "primary" and forbidden_provider and link["provider"] == forbidden_provider:
                    model.addCons(
                        x[service_id, path_type, link_id] == 0,
                        name=f"provider_policy[{service_id},{path_type},{link_id}]",
                    )
                available_slots = [slot for slot in slots if (link_id, slot) in data["link_slots"] and b(data["link_slots"][(link_id, slot)], "available")]
                model.addCons(
                    x[service_id, path_type, link_id] <= quicksum(slot_choice[service_id, path_type, slot] for slot in available_slots),
                    name=f"slot_availability[{service_id},{path_type},{link_id}]",
                )

            for node in nodes:
                outflow = quicksum(
                    x[service_id, path_type, link_id]
                    for link_id, link in links.items()
                    if link["from_node"] == node
                )
                inflow = quicksum(
                    x[service_id, path_type, link_id]
                    for link_id, link in links.items()
                    if link["to_node"] == node
                )
                if node == source:
                    model.addCons(outflow - inflow == 1, name=f"source_flow[{service_id},{path_type},{node}]")
                elif node == sink:
                    model.addCons(inflow - outflow == 1, name=f"sink_flow[{service_id},{path_type},{node}]")
                else:
                    model.addCons(outflow - inflow == 0, name=f"flow_balance[{service_id},{path_type},{node}]")
                model.addCons(outflow <= 1, name=f"simple_out[{service_id},{path_type},{node}]")
                model.addCons(inflow <= 1, name=f"simple_in[{service_id},{path_type},{node}]")

            model.addCons(
                quicksum(x[service_id, path_type, link_id] for link_id, link in links.items() if link["to_node"] == service_node)
                == 1,
                name=f"service_in[{service_id},{path_type}]",
            )
            model.addCons(
                quicksum(x[service_id, path_type, link_id] for link_id, link in links.items() if link["from_node"] == service_node)
                == 1,
                name=f"service_out[{service_id},{path_type}]",
            )

            latency_limit = f(service, "max_primary_latency_ms") if path_type == "primary" else f(service, "max_backup_latency_ms")
            model.addCons(
                quicksum(f(link, "latency_ms") * x[service_id, path_type, link_id] for link_id, link in links.items())
                <= latency_limit,
                name=f"latency[{service_id},{path_type}]",
            )

        for link_id, link in links.items():
            model.addCons(
                z_primary[service_id] <= f(link, "capacity_mbps") + max_capacity * (1 - x[service_id, "primary", link_id]),
                name=f"primary_bottleneck[{service_id},{link_id}]",
            )
            model.addCons(
                z_backup[service_id] <= f(link, "capacity_mbps") + max_capacity * (1 - x[service_id, "backup", link_id]),
                name=f"backup_bottleneck[{service_id},{link_id}]",
            )
            model.addCons(
                x[service_id, "primary", link_id] + x[service_id, "backup", link_id] <= 1,
                name=f"link_disjoint[{service_id},{link_id}]",
            )

        for risk_group in risk_groups:
            primary_terms = [
                x[service_id, "primary", link_id]
                for link_id, link in links.items()
                if link["risk_group"] == risk_group
            ]
            backup_terms = [
                x[service_id, "backup", link_id]
                for link_id, link in links.items()
                if link["risk_group"] == risk_group
            ]
            model.addCons(quicksum(primary_terms) + quicksum(backup_terms) <= 1, name=f"risk_disjoint[{service_id},{risk_group}]")
            model.addCons(
                affected_by_outage[service_id, risk_group] == quicksum(primary_terms),
                name=f"outage_affects[{service_id},{risk_group}]",
            )

        model.addCons(z_primary[service_id] >= f(service, "min_primary_bottleneck_mbps"), name=f"primary_bandwidth_floor[{service_id}]")
        model.addCons(z_backup[service_id] >= f(service, "min_backup_bottleneck_mbps"), name=f"backup_bandwidth_floor[{service_id}]")
        for slot in slots:
            model.addCons(slot_choice[service_id, "primary", slot] + slot_choice[service_id, "backup", slot] <= 1, name=f"slot_disjoint[{service_id},{slot}]")

    utilization_limit = float(config["shared_capacity_utilization_limit"])
    for link_id, link in links.items():
        model.addCons(
            quicksum(
                f(service, "committed_mbps") * x[service_id, "primary", link_id]
                + f(service, "committed_mbps") * f(service, "backup_reservation_fraction") * x[service_id, "backup", link_id]
                for service_id, service in services.items()
            )
            <= f(link, "capacity_mbps") * utilization_limit,
            name=f"shared_capacity[{link_id}]",
        )

    outage_limit = float(config["outage_capacity_utilization_limit"])
    if config.get("single_risk_group_outage_test", True):
        for risk_group in risk_groups:
            for service_id, service in services.items():
                affected = affected_by_outage[service_id, risk_group]
                for link_id, link in links.items():
                    active = active_in_outage[service_id, risk_group, link_id]
                    primary = x[service_id, "primary", link_id]
                    backup = x[service_id, "backup", link_id]
                    model.addCons(active <= primary + affected, name=f"outage_active_primary_ub[{service_id},{risk_group},{link_id}]")
                    model.addCons(active >= primary - affected, name=f"outage_active_primary_lb[{service_id},{risk_group},{link_id}]")
                    model.addCons(active <= backup + 1 - affected, name=f"outage_active_backup_ub[{service_id},{risk_group},{link_id}]")
                    model.addCons(active >= backup - (1 - affected), name=f"outage_active_backup_lb[{service_id},{risk_group},{link_id}]")
                    if link["risk_group"] == risk_group:
                        model.addCons(active == 0, name=f"failed_link_unavailable[{service_id},{risk_group},{link_id}]")

            for link_id, link in links.items():
                model.addCons(
                    quicksum(
                        f(service, "committed_mbps") * active_in_outage[service_id, risk_group, link_id]
                        for service_id, service in services.items()
                    )
                    <= f(link, "capacity_mbps") * outage_limit,
                    name=f"outage_capacity[{risk_group},{link_id}]",
                )

    return model, data, {"x": x, "slot_choice": slot_choice, "z_primary": z_primary, "z_backup": z_backup}


def extract_path(data: dict, selected_links: set[str], service_id: str, path_type: str) -> list[str]:
    links = data["links"]
    service = data["services"][service_id]
    current = service["origin_node"]
    destination = service["destination_node"]
    path: list[str] = []
    seen_nodes = {current}
    while current != destination:
        outgoing = [
            link_id
            for link_id in selected_links
            if links[link_id]["from_node"] == current
        ]
        if len(outgoing) != 1:
            raise RuntimeError(f"{service_id}/{path_type}: could not extract a unique path from {current}: {outgoing}")
        link_id = outgoing[0]
        path.append(link_id)
        current = links[link_id]["to_node"]
        if current in seen_nodes and current != destination:
            raise RuntimeError(f"{service_id}/{path_type}: loop detected at {current}")
        seen_nodes.add(current)
    return path


def write_solution(path: Path, model: Model, data: dict, variables: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=["service_id", "path_type", "sequence", "link_id", "slot_id"])
        writer.writeheader()
        for service_id in data["services"]:
            for path_type in PATH_TYPES:
                selected = {
                    link_id
                    for (candidate_service, candidate_type, link_id), var in variables["x"].items()
                    if candidate_service == service_id and candidate_type == path_type and model.getVal(var) > 0.5
                }
                ordered = extract_path(data, selected, service_id, path_type)
                chosen_slot = next(slot for slot in data["slots"] if model.getVal(variables["slot_choice"][service_id, path_type, slot]) > 0.5)
                for sequence, link_id in enumerate(ordered, start=1):
                    writer.writerow(
                        {
                            "service_id": service_id,
                            "path_type": path_type,
                            "sequence": sequence,
                            "link_id": link_id,
                            "slot_id": chosen_slot,
                        }
                    )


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
    best_bound = sum(
        f(service, "objective_weight")
        * max(f(link, "capacity_mbps") for link in data["links"].values() if b(link, "primary_allowed"))
        for service in data["services"].values()
    )
    return {
        "status": status,
        "profit": float(evaluation["profit"]),
        "weighted_primary_bottleneck_score": float(evaluation["weighted_primary_bottleneck_score"]),
        "service_primary_bottleneck_mbps": evaluation["service_primary_bottleneck_mbps"],
        "service_backup_bottleneck_mbps": evaluation["service_backup_bottleneck_mbps"],
        "best_bound": best_bound,
        "mip_gap": mip_gap,
        "time_limit_seconds": time_limit,
        "solution_path": str(output),
        "evaluation": evaluation,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve IndustryOR_100 reference model.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/IndustryOR_100_reference_solution.csv"))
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
