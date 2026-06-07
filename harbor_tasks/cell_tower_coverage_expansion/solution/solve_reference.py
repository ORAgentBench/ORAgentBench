#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, area_value, evaluate, load_data


def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir)
    cfg = data["config"]
    model = Model("cell_tower_coverage_expansion")

    build = {tower_id: model.addVar(vtype="B", name=f"build[{tower_id}]") for tower_id in data["towers"]}
    serve = {key: model.addVar(vtype="B", name=f"serve[{key[0]},{key[1]}]") for key in data["links"]}
    channels = sorted({row["radio_channel"] for row in data["towers"].values()})
    districts = sorted({row["district"] for row in data["areas"].values()})
    channel_active = {
        (district, channel): model.addVar(vtype="B", name=f"channel_active[{district},{channel}]")
        for district in districts
        for channel in channels
    }
    resilient_channel = {
        (district, channel): model.addVar(vtype="B", name=f"resilient_channel[{district},{channel}]")
        for district in districts
        for channel in channels
    }

    model.addCons(
        quicksum(float(row["build_cost_kusd"]) * build[tower_id] for tower_id, row in data["towers"].items())
        <= float(cfg["budget_kusd"]),
        name="budget",
    )
    model.addCons(
        quicksum(build[tower_id] for tower_id, row in data["towers"].items() if int(row["fiber_ready"]))
        >= float(cfg["min_fiber_ready_towers"]),
        name="global_fiber_ready",
    )
    model.addCons(
        quicksum(build[tower_id] for tower_id, row in data["towers"].items() if int(row["backup_power"]))
        >= float(cfg["min_backup_power_towers"]),
        name="global_backup_power",
    )

    for area_id in data["areas"]:
        model.addCons(
            quicksum(serve[tower_id, area_id] for tower_id in data["towers"] if (tower_id, area_id) in serve) <= 1,
            name=f"assign_once[{area_id}]",
        )

    for tower_id, tower in data["towers"].items():
        tower_links = [(t, a) for (t, a) in serve if t == tower_id]
        model.addCons(quicksum(serve[key] for key in tower_links) <= float(tower["max_area_assignments"]) * build[tower_id], name=f"tower_count[{tower_id}]")
        model.addCons(
            quicksum(float(data["links"][key]["demand_mbps"]) * serve[key] for key in tower_links)
            <= float(tower["capacity_mbps"]) * build[tower_id],
            name=f"tower_capacity[{tower_id}]",
        )

    for (tower_id, area_id), link in data["links"].items():
        area = data["areas"][area_id]
        tower = data["towers"][tower_id]
        if int(area["critical_facility"]) and (
            float(link["latency_ms"]) > float(cfg["critical_max_latency_ms"])
            or not (int(tower["fiber_ready"]) and int(tower["backup_power"]))
        ):
            model.addCons(serve[tower_id, area_id] == 0, name=f"critical_link_forbidden[{tower_id},{area_id}]")

    for group_id, group in data["backhaul"].items():
        group_towers = [tower_id for tower_id, row in data["towers"].items() if row["backhaul_group"] == group_id]
        group_links = [key for key in serve if data["towers"][key[0]]["backhaul_group"] == group_id]
        model.addCons(quicksum(build[tower_id] for tower_id in group_towers) <= float(group["max_active_towers"]), name=f"backhaul_active[{group_id}]")
        model.addCons(
            quicksum(build[tower_id] for tower_id in group_towers if int(data["towers"][tower_id]["fiber_ready"]))
            >= float(group["min_fiber_ready_towers"]),
            name=f"backhaul_fiber[{group_id}]",
        )
        model.addCons(
            quicksum(float(data["links"][key]["demand_mbps"]) * serve[key] for key in group_links)
            <= float(group["capacity_mbps"]),
            name=f"backhaul_capacity[{group_id}]",
        )

    total_critical_population = sum(float(area["population"]) for area in data["areas"].values() if int(area["critical_facility"]))
    model.addCons(
        quicksum(
            float(data["areas"][area_id]["population"]) * serve[tower_id, area_id]
            for (tower_id, area_id) in serve
            if int(data["areas"][area_id]["critical_facility"])
        )
        >= float(cfg["critical_coverage_floor"]) * total_critical_population,
        name="critical_population_floor",
    )

    for district, req in data["district_requirements"].items():
        district_areas = [area_id for area_id, area in data["areas"].items() if area["district"] == district]
        total_population = sum(float(data["areas"][area_id]["population"]) for area_id in district_areas)
        model.addCons(
            quicksum(
                float(data["areas"][area_id]["population"]) * serve[tower_id, area_id]
                for (tower_id, area_id) in serve
                if area_id in district_areas
            )
            >= float(req["min_population_coverage_share"]) * total_population,
            name=f"district_population[{district}]",
        )
        model.addCons(
            quicksum(
                float(data["areas"][area_id]["enterprise_devices"]) * serve[tower_id, area_id]
                for (tower_id, area_id) in serve
                if area_id in district_areas
            )
            >= float(req["min_enterprise_devices"]),
            name=f"district_devices[{district}]",
        )
        model.addCons(
            quicksum(
                serve[tower_id, area_id]
                for (tower_id, area_id) in serve
                if area_id in district_areas and int(data["areas"][area_id]["critical_facility"])
            )
            >= float(req["min_critical_areas"]),
            name=f"district_critical[{district}]",
        )

    for tower_type, rule in data["type_rules"].items():
        active = quicksum(build[tower_id] for tower_id, row in data["towers"].items() if row["tower_type"] == tower_type)
        model.addCons(active >= float(rule["min_active"]), name=f"type_min[{tower_type}]")
        model.addCons(active <= float(rule["max_active"]), name=f"type_max[{tower_type}]")

    for district in districts:
        district_towers = [tower_id for tower_id, row in data["towers"].items() if row["district"] == district]
        for channel in channels:
            channel_towers = [tower_id for tower_id in district_towers if data["towers"][tower_id]["radio_channel"] == channel]
            resilient_towers = [
                tower_id for tower_id in channel_towers
                if int(data["towers"][tower_id]["fiber_ready"]) and int(data["towers"][tower_id]["backup_power"])
            ]
            model.addCons(channel_active[district, channel] <= quicksum(build[tower_id] for tower_id in channel_towers), name=f"channel_lb[{district},{channel}]")
            for tower_id in channel_towers:
                model.addCons(channel_active[district, channel] >= build[tower_id], name=f"channel_ub[{district},{channel},{tower_id}]")
            model.addCons(resilient_channel[district, channel] <= quicksum(build[tower_id] for tower_id in resilient_towers), name=f"res_channel_lb[{district},{channel}]")
            for tower_id in resilient_towers:
                model.addCons(resilient_channel[district, channel] >= build[tower_id], name=f"res_channel_ub[{district},{channel},{tower_id}]")
        rule = data["channel_diversity"].get(district)
        if rule:
            model.addCons(quicksum(channel_active[district, channel] for channel in channels) >= float(rule["min_active_channels"]), name=f"district_channels[{district}]")
            model.addCons(quicksum(resilient_channel[district, channel] for channel in channels) >= float(rule["min_resilient_channels"]), name=f"district_res_channels[{district}]")

    for (tower_id, area_id), variable in serve.items():
        area = data["areas"][area_id]
        if int(area["critical_facility"]):
            district = area["district"]
            rule = data["channel_diversity"].get(district)
            if rule and int(float(rule["critical_requires_alt_channel"])):
                tower_channel = data["towers"][tower_id]["radio_channel"]
                model.addCons(
                    variable <= quicksum(resilient_channel[district, channel] for channel in channels if channel != tower_channel),
                    name=f"critical_alt_channel[{tower_id},{area_id}]",
                )

    for row in data["interference_pairs"]:
        model.addCons(
            build[row["tower_id"]] + build[row["conflict_tower_id"]] <= float(row["max_built"]),
            name=f"interference[{row['tower_id']},{row['conflict_tower_id']}]",
        )

    objective = quicksum(
        area_value(data["areas"][area_id], data["links"][tower_id, area_id], cfg) * variable
        for (tower_id, area_id), variable in serve.items()
    )
    objective -= quicksum(
        float(row["annual_opex_kusd"]) * float(cfg["opex_penalty_weight"]) * build[tower_id]
        for tower_id, row in data["towers"].items()
    )
    objective -= quicksum(
        float(group["lease_cost_kusd"]) * float(cfg["backhaul_lease_penalty_weight"])
        for group in data["backhaul"].values()
    )
    model.setObjective(objective, "maximize")
    return model, build, serve


def write_solution(path: Path, model: Model, build: dict, serve: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["row_type", "tower_id", "area_id", "value"])
        writer.writeheader()
        for tower_id, variable in sorted(build.items()):
            if model.getVal(variable) > 0.5:
                writer.writerow({"row_type": "build", "tower_id": tower_id, "area_id": "", "value": "1"})
        for (tower_id, area_id), variable in sorted(serve.items()):
            if model.getVal(variable) > 0.5:
                writer.writerow({"row_type": "serve", "tower_id": tower_id, "area_id": area_id, "value": "1"})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/cell_tower_coverage_expansion_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    model, build, serve = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")
    write_solution(args.output, model, build, serve)
    evaluation = evaluate(args.output, args.env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(json.dumps(evaluation, indent=2, sort_keys=True))
    print(
        json.dumps(
            {
                "status": str(model.getStatus()),
                "objective": model.getObjVal(),
                "best_bound": model.getDualbound(),
                "mip_gap": model.getGap(),
                "solution": str(args.output),
                "evaluation_profit": evaluation["profit"],
                "served_areas": evaluation["served_areas"],
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
