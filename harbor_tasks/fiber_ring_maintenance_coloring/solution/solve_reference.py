#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import COLUMNS, DEFAULT_ENV_DIR, evaluate, load_data


def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir)
    model = Model("fiber_ring_maintenance_coloring")
    x = {
        (link_id, window_id): model.addVar(vtype="B", name=f"x[{link_id},{window_id}]")
        for (link_id, window_id) in data["eligible"]
    }
    y = {
        window_id: model.addVar(vtype="B", name=f"open[{window_id}]")
        for window_id in data["windows"]
    }
    z = {
        (district, window_id): model.addVar(vtype="B", name=f"district[{district},{window_id}]")
        for district in data["districts"]
        for window_id in data["windows"]
    }
    over = {
        district: model.addVar(lb=0, vtype="I", name=f"fragment[{district}]")
        for district in data["districts"]
    }

    for link_id in data["links"]:
        model.addCons(
            quicksum(x[link_id, window_id] for window_id in data["windows"] if (link_id, window_id) in x)
            == 1
        )

    for (link_id, window_id), var in x.items():
        district = data["links"][link_id]["district"]
        model.addCons(var <= y[window_id])
        model.addCons(var <= z[district, window_id])

    for window_id, window in data["windows"].items():
        assigned_links = [link_id for link_id in data["links"] if (link_id, window_id) in x]
        model.addCons(
            quicksum(float(data["links"][link_id]["crew_hours"]) * x[link_id, window_id] for link_id in assigned_links)
            <= float(window["crew_capacity_hours"])
        )
        model.addCons(
            quicksum(float(data["links"][link_id]["rig_hours"]) * x[link_id, window_id] for link_id in assigned_links)
            <= float(window["rig_capacity_hours"])
        )
        model.addCons(
            quicksum(int(data["links"][link_id]["critical"]) * x[link_id, window_id] for link_id in assigned_links)
            <= int(window["max_critical_links"])
        )

    for district, row in data["districts"].items():
        district_links = [link_id for link_id, link in data["links"].items() if link["district"] == district]
        model.addCons(
            quicksum(z[district, window_id] for window_id in data["windows"])
            <= int(row["preferred_max_windows"]) + over[district]
        )
        for window_id in data["windows"]:
            usable = [link_id for link_id in district_links if (link_id, window_id) in x]
            model.addCons(
                quicksum(x[link_id, window_id] for link_id in usable)
                <= int(row["max_links_per_window"])
            )
            model.addCons(
                quicksum(float(data["links"][link_id]["crew_hours"]) * x[link_id, window_id] for link_id in usable)
                <= float(row["max_crew_hours_per_window"])
            )

    for link_a, link_b in data["conflict_pairs"]:
        for window_id in data["windows"]:
            terms = []
            if (link_a, window_id) in x:
                terms.append(x[link_a, window_id])
            if (link_b, window_id) in x:
                terms.append(x[link_b, window_id])
            if len(terms) == 2:
                model.addCons(quicksum(terms) <= 1)

    for group_id, group in data["service_groups"].items():
        members = data["service_members"].get(group_id, [])
        for window_id in data["windows"]:
            model.addCons(
                quicksum(x[link_id, window_id] for link_id in members if (link_id, window_id) in x)
                <= int(group["max_links_per_window"])
            )

    for row in data["district_recovery_rules"]:
        district = row["district"]
        first = row["first_window_id"]
        second = row["second_window_id"]
        district_links = [link_id for link_id, link in data["links"].items() if link["district"] == district]
        model.addCons(
            quicksum(
                int(data["links"][link_id]["critical"]) * x[link_id, window_id]
                for link_id in district_links
                for window_id in (first, second)
                if (link_id, window_id) in x
            )
            <= int(row["max_combined_critical_links"])
        )
        model.addCons(
            quicksum(
                float(data["links"][link_id]["crew_hours"]) * x[link_id, window_id]
                for link_id in district_links
                for window_id in (first, second)
                if (link_id, window_id) in x
            )
            <= float(row["max_combined_crew_hours"])
        )

    ranks = {window_id: int(row["rank"]) for window_id, row in data["windows"].items()}
    specialist_by_link: dict[str, list[dict[str, str]]] = {}
    for row in data["specialist_requirements"]:
        specialist_by_link.setdefault(row["link_id"], []).append(row)
    for row in data["specialist_capacity"]:
        window_id = row["window_id"]
        specialist_type = row["specialist_type"]
        model.addCons(
            quicksum(
                float(req["hours"]) * x[link_id, window_id]
                for link_id, reqs in specialist_by_link.items()
                for req in reqs
                if req["specialist_type"] == specialist_type and (link_id, window_id) in x
            ) <= float(row["capacity_hours"]),
            name=f"specialist_capacity[{window_id},{specialist_type}]",
        )

    for row in data["rolling_service_limits"]:
        group_id = row["group_id"]
        start_rank = ranks[row["start_window_id"]]
        end_rank = ranks[row["end_window_id"]]
        members = data["service_members"].get(group_id, [])
        model.addCons(
            quicksum(
                x[link_id, window_id]
                for link_id in members
                for window_id in data["windows"]
                if (link_id, window_id) in x and start_rank <= ranks[window_id] <= end_rank
            ) <= int(row["max_links_in_block"]),
            name=f"rolling_service[{group_id},{row['start_window_id']},{row['end_window_id']}]",
        )

    for row in data["recovery_pair_rules"]:
        left = row["link_id_a"]
        right = row["link_id_b"]
        min_sep = int(row["min_rank_separation"])
        for left_window in data["windows"]:
            for right_window in data["windows"]:
                if abs(ranks[left_window] - ranks[right_window]) >= min_sep:
                    continue
                terms = []
                if (left, left_window) in x:
                    terms.append(x[left, left_window])
                if (right, right_window) in x:
                    terms.append(x[right, right_window])
                if len(terms) == 2:
                    model.addCons(quicksum(terms) <= 1)

    cutsets: dict[str, dict[str, object]] = {}
    for row in data["continuity_cutsets"]:
        cutset = cutsets.setdefault(row["cutset_id"], {"links": [], "limit": int(row["max_out_in_window"])})
        cutset["links"].append(row["link_id"])
    for cutset_id, info in cutsets.items():
        links = [link_id for link_id in info["links"] if link_id in data["links"]]
        limit = int(info["limit"])
        for window_id in data["windows"]:
            model.addCons(
                quicksum(x[link_id, window_id] for link_id in links if (link_id, window_id) in x) <= limit,
                name=f"continuity_cutset[{cutset_id},{window_id}]",
            )

    for row in data["precedence"]:
        before = row["before_link_id"]
        after = row["after_link_id"]
        before_rank = quicksum(
            ranks[window_id] * x[before, window_id]
            for window_id in data["windows"]
            if (before, window_id) in x
        )
        after_rank = quicksum(
            ranks[window_id] * x[after, window_id]
            for window_id in data["windows"]
            if (after, window_id) in x
        )
        model.addCons(after_rank - before_rank >= int(row["min_rank_gap"]))

    objective = quicksum(
        (
            float(data["links"][link_id]["duration_hours"])
            * float(data["links"][link_id]["impact_cost_per_hour"])
            * float(data["windows"][window_id]["traffic_multiplier"])
            + float(data["eligible"][(link_id, window_id)]["extra_access_cost"])
        )
        * x[link_id, window_id]
        for (link_id, window_id) in x
    )
    objective += quicksum(
        float(data["windows"][window_id]["activation_cost"]) * y[window_id]
        for window_id in data["windows"]
    )
    objective += quicksum(
        float(data["districts"][district]["mobilization_cost_per_window"]) * z[district, window_id]
        for (district, window_id) in z
    )
    objective += quicksum(
        float(data["districts"][district]["extra_fragmentation_penalty"]) * over[district]
        for district in over
    )
    model.setObjective(objective, "minimize")
    return model, x


def write_solution(path: Path, model: Model, x: dict[tuple[str, str], object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        for (link_id, window_id), var in sorted(x.items()):
            if model.getVal(var) > 0.5:
                writer.writerow({"link_id": link_id, "window_id": window_id})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/fiber_ring_maintenance_coloring_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    model, x = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")
    write_solution(args.output, model, x)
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
                "evaluation_objective": evaluation["objective"],
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
