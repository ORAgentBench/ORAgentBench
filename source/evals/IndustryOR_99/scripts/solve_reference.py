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
from evaluate_solution import DEFAULT_ENV_DIR, b, evaluate, f, i, load_data  # noqa: E402


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[Model, dict, dict]:
    data = load_data(env_dir)
    config = data["config"]
    components = data["components"]
    reliability = data["reliability"]
    profiles = data["mission_profiles"]
    derating = data["derating"]
    levels_by_component: dict[str, list[int]] = {component_id: [] for component_id in components}
    for component_id, spare_level in reliability:
        levels_by_component[component_id].append(spare_level)
    for levels in levels_by_component.values():
        levels.sort()

    model = Model("IndustryOR_99_medium_reliability_allocation")
    x = {
        (component_id, spare_level): model.addVar(vtype="B", name=f"x[{component_id},{spare_level}]")
        for component_id, levels in levels_by_component.items()
        for spare_level in levels
    }
    eta = model.addVar(lb=-20.0, ub=0.0, vtype="C", name="worst_profile_log_reliability")
    model.setObjective(eta, "maximize")

    for component_id, levels in levels_by_component.items():
        model.addCons(quicksum(x[component_id, spare_level] for spare_level in levels) == 1, name=f"choose[{component_id}]")

    for profile_id, profile in profiles.items():
        profile_log_reliability = quicksum(
            math.log(reliability[(component_id, spare_level)] * derating[(profile_id, component_id)])
            * x[component_id, spare_level]
            for component_id, levels in levels_by_component.items()
            for spare_level in levels
        )
        model.addCons(eta <= profile_log_reliability, name=f"worst_profile[{profile_id}]")
        model.addCons(profile_log_reliability >= math.log(f(profile, "min_system_reliability")), name=f"profile_floor[{profile_id}]")

    def selected_level(component_id: str):
        return quicksum(spare_level * x[component_id, spare_level] for spare_level in levels_by_component[component_id])

    def selected_reliability(component_id: str):
        return quicksum(
            reliability[(component_id, spare_level)] * x[component_id, spare_level]
            for spare_level in levels_by_component[component_id]
        )

    total_cost_terms = []
    total_weight_terms = []
    total_power_terms = []
    total_spare_terms = []
    zone_area_terms = {zone_id: [] for zone_id in data["zone_limits"]}
    zone_weight_terms = {zone_id: [] for zone_id in data["zone_limits"]}
    supplier_spare_terms = {supplier: [] for supplier in data["supplier_limits"]}
    supplier_spend_terms = {supplier: [] for supplier in data["supplier_limits"]}

    for component_id, component in components.items():
        for spare_level in levels_by_component[component_id]:
            qualification = spare_level >= i(component, "high_redundancy_threshold")
            qual_cost = f(component, "qualification_cost") if qualification else 0.0
            qual_weight = f(component, "qualification_weight_kg") if qualification else 0.0
            cost = spare_level * f(component, "unit_cost") + qual_cost
            weight = spare_level * f(component, "unit_weight_kg") + qual_weight
            power = spare_level * f(component, "unit_power_w") * float(config["standby_power_fraction_per_spare"])
            for bundle in data["qualification_bundles"]:
                if bundle["component_id"].strip() == component_id and spare_level >= i(bundle, "min_spare_level"):
                    cost += f(bundle, "additional_cost")
                    weight += f(bundle, "additional_weight_kg")
            area = spare_level * f(component, "unit_area_cm2")
            var = x[component_id, spare_level]
            total_cost_terms.append(cost * var)
            total_weight_terms.append(weight * var)
            total_power_terms.append(power * var)
            total_spare_terms.append(spare_level * var)
            zone_area_terms[component["zone_id"]].append(area * var)
            zone_weight_terms[component["zone_id"]].append(weight * var)
            supplier_spare_terms[component["supplier"]].append(spare_level * var)
            supplier_spend_terms[component["supplier"]].append(cost * var)

        if b(component, "safety_critical"):
            model.addCons(
                selected_reliability(component_id) >= f(component, "min_required_reliability"),
                name=f"safety_reliability[{component_id}]",
            )

    model.addCons(quicksum(total_cost_terms) <= float(config["max_total_cost"]), name="total_cost")
    model.addCons(quicksum(total_weight_terms) <= float(config["max_total_weight_kg"]), name="total_weight")
    model.addCons(quicksum(total_power_terms) <= float(config["max_standby_power_w"]), name="standby_power")
    model.addCons(quicksum(total_spare_terms) <= int(config["max_total_spares"]), name="total_spares")

    for zone_id, zone in data["zone_limits"].items():
        model.addCons(quicksum(zone_area_terms[zone_id]) <= f(zone, "max_area_cm2"), name=f"zone_area[{zone_id}]")
        model.addCons(quicksum(zone_weight_terms[zone_id]) <= f(zone, "max_weight_kg"), name=f"zone_weight[{zone_id}]")

    for supplier, limit in data["supplier_limits"].items():
        model.addCons(quicksum(supplier_spare_terms[supplier]) <= int(limit["max_spare_units"]), name=f"supplier_spares[{supplier}]")
        model.addCons(quicksum(supplier_spend_terms[supplier]) <= f(limit, "max_spend"), name=f"supplier_spend[{supplier}]")

    for group in data["common_cause_groups"]:
        members = [item.strip() for item in group["component_ids"].split("|") if item.strip()]
        active_spares = quicksum(selected_level(component_id) for component_id in members)
        # Public data currently fixes each member's supplier and zone. Enforce the published service-kit
        # trigger so low-redundancy shortcuts cannot bypass common-cause review.
        model.addCons(active_spares >= f(group, "min_active_spares"), name=f"common_cause_min[{group['group_id']}]")

    for kit in data["maintenance_kits"]:
        members = [item.strip() for item in kit["component_ids"].split("|") if item.strip()]
        total = quicksum(selected_level(component_id) for component_id in members)
        model.addCons(total >= f(kit, "min_total_spares"), name=f"kit_min[{kit['kit_id']}]")
        model.addCons(total <= f(kit, "max_total_spares"), name=f"kit_max[{kit['kit_id']}]")

    for rule in data["interface_rules"]:
        component_a = rule["component_a"].strip()
        component_b = rule["component_b"].strip()
        diff = selected_level(component_a) - selected_level(component_b)
        if rule.get("max_abs_spare_difference", "").strip():
            max_abs = int(rule["max_abs_spare_difference"])
            model.addCons(diff <= max_abs, name=f"balance_upper[{rule['rule_id']}]")
            model.addCons(diff >= -max_abs, name=f"balance_lower[{rule['rule_id']}]")
        if rule.get("min_a_minus_b", "").strip():
            model.addCons(diff >= int(rule["min_a_minus_b"]), name=f"balance_min[{rule['rule_id']}]")
        if rule.get("max_a_minus_b", "").strip():
            model.addCons(diff <= int(rule["max_a_minus_b"]), name=f"balance_max[{rule['rule_id']}]")

    return model, data, {"x": x, "levels_by_component": levels_by_component, "eta": eta}


def write_solution(path: Path, model: Model, data: dict, variables: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=["component_id", "spare_level"])
        writer.writeheader()
        for component_id in data["components"]:
            selected = [
                spare_level
                for spare_level in variables["levels_by_component"][component_id]
                if model.getVal(variables["x"][component_id, spare_level]) > 0.5
            ]
            if len(selected) != 1:
                raise RuntimeError(f"{component_id}: expected one selected level, got {selected}")
            writer.writerow({"component_id": component_id, "spare_level": selected[0]})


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
    return {
        "status": status,
        "profit": float(evaluation["profit"]),
        "worst_profile_reliability": float(evaluation["worst_profile_reliability"]),
        "nominal_system_reliability": float(evaluation["nominal_system_reliability"]),
        "profile_reliability": evaluation["profile_reliability"],
        "best_bound": 1.0,
        "mip_gap": mip_gap,
        "time_limit_seconds": time_limit,
        "solution_path": str(output),
        "evaluation": evaluation,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve IndustryOR_99 reference model.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/IndustryOR_99_reference_solution.csv"))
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
