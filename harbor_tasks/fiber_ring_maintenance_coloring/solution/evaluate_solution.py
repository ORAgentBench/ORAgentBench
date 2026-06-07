#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ENV_NAME = "fiber_ring_maintenance_coloring"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS = ["link_id", "window_id"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    links = {row["link_id"]: row for row in read_csv(data_dir / "links.csv")}
    windows = {row["window_id"]: row for row in read_csv(data_dir / "windows.csv")}
    districts = {row["district"]: row for row in read_csv(data_dir / "districts.csv")}
    eligible = {
        (row["link_id"], row["window_id"]): row
        for row in read_csv(data_dir / "eligible_windows.csv")
    }
    conflict_pairs = [
        (row["link_id_a"], row["link_id_b"]) for row in read_csv(data_dir / "conflict_pairs.csv")
    ]
    service_groups = {
        row["group_id"]: row for row in read_csv(data_dir / "service_groups.csv")
    }
    service_members = defaultdict(list)
    for row in read_csv(data_dir / "service_group_links.csv"):
        service_members[row["group_id"]].append(row["link_id"])
    precedence = read_csv(data_dir / "precedence.csv")
    district_recovery_rules = read_csv(data_dir / "district_recovery_rules.csv")
    recovery_pair_rules = read_csv(data_dir / "recovery_pair_rules.csv")
    continuity_cutsets = read_csv(data_dir / "continuity_cutsets.csv")
    specialist_requirements = read_csv(data_dir / "specialist_requirements.csv") if (data_dir / "specialist_requirements.csv").exists() else []
    specialist_capacity = read_csv(data_dir / "specialist_capacity.csv") if (data_dir / "specialist_capacity.csv").exists() else []
    rolling_service_limits = read_csv(data_dir / "rolling_service_limits.csv") if (data_dir / "rolling_service_limits.csv").exists() else []
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    return {
        "config": config,
        "links": links,
        "windows": windows,
        "districts": districts,
        "eligible": eligible,
        "conflict_pairs": conflict_pairs,
        "service_groups": service_groups,
        "service_members": dict(service_members),
        "precedence": precedence,
        "district_recovery_rules": district_recovery_rules,
        "recovery_pair_rules": recovery_pair_rules,
        "continuity_cutsets": continuity_cutsets,
        "specialist_requirements": specialist_requirements,
        "specialist_capacity": specialist_capacity,
        "rolling_service_limits": rolling_service_limits,
    }


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    errors: list[str] = []
    assigned: dict[str, str] = {}

    try:
        with solution_path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != COLUMNS:
                return {
                    "environment": ENV_NAME,
                    "feasible": False,
                    "errors": [f"Solution columns must be exactly {COLUMNS}"],
                    "error_count": 1,
                }
            for line_no, row in enumerate(reader, start=2):
                link_id = row["link_id"].strip()
                window_id = row["window_id"].strip()
                if link_id not in data["links"]:
                    errors.append(f"Line {line_no}: unknown link_id {link_id}")
                    continue
                if window_id not in data["windows"]:
                    errors.append(f"Line {line_no}: unknown window_id {window_id}")
                    continue
                if link_id in assigned:
                    errors.append(f"Line {line_no}: duplicate assignment for {link_id}")
                    continue
                assigned[link_id] = window_id
    except OSError as exc:
        return {
            "environment": ENV_NAME,
            "feasible": False,
            "errors": [f"Could not read solution: {exc}"],
            "error_count": 1,
        }

    for link_id in data["links"]:
        if link_id not in assigned:
            errors.append(f"Missing assignment for {link_id}")
    for link_id, window_id in assigned.items():
        if (link_id, window_id) not in data["eligible"]:
            errors.append(f"{link_id} is not eligible for {window_id}")

    by_window: dict[str, list[str]] = defaultdict(list)
    by_district_window: dict[tuple[str, str], list[str]] = defaultdict(list)
    for link_id, window_id in assigned.items():
        if link_id in data["links"] and window_id in data["windows"]:
            district = data["links"][link_id]["district"]
            by_window[window_id].append(link_id)
            by_district_window[(district, window_id)].append(link_id)

    for window_id, links in by_window.items():
        window = data["windows"][window_id]
        crew = sum(float(data["links"][link_id]["crew_hours"]) for link_id in links)
        rig = sum(float(data["links"][link_id]["rig_hours"]) for link_id in links)
        critical = sum(int(data["links"][link_id]["critical"]) for link_id in links)
        if crew > float(window["crew_capacity_hours"]) + 1e-6:
            errors.append(f"{window_id} exceeds crew capacity")
        if rig > float(window["rig_capacity_hours"]) + 1e-6:
            errors.append(f"{window_id} exceeds splice-rig capacity")
        if critical > int(window["max_critical_links"]):
            errors.append(f"{window_id} exceeds critical-span limit")

    for district_window, links in by_district_window.items():
        district, window_id = district_window
        district_row = data["districts"][district]
        crew = sum(float(data["links"][link_id]["crew_hours"]) for link_id in links)
        if len(links) > int(district_row["max_links_per_window"]):
            errors.append(f"{district} has too many links in {window_id}")
        if crew > float(district_row["max_crew_hours_per_window"]) + 1e-6:
            errors.append(f"{district} exceeds local crew hours in {window_id}")

    for link_a, link_b in data["conflict_pairs"]:
        if assigned.get(link_a) is not None and assigned.get(link_a) == assigned.get(link_b):
            errors.append(f"Conflict pair {link_a},{link_b} scheduled in {assigned[link_a]}")

    for group_id, group in data["service_groups"].items():
        max_links = int(group["max_links_per_window"])
        members = data["service_members"].get(group_id, [])
        for window_id in data["windows"]:
            count = sum(1 for link_id in members if assigned.get(link_id) == window_id)
            if count > max_links:
                errors.append(f"{group_id} has {count} links in {window_id}, limit {max_links}")

    for row in data["district_recovery_rules"]:
        district = row["district"]
        first = row["first_window_id"]
        second = row["second_window_id"]
        affected = [
            link_id
            for link_id, link in data["links"].items()
            if link["district"] == district and assigned.get(link_id) in {first, second}
        ]
        critical = sum(int(data["links"][link_id]["critical"]) for link_id in affected)
        crew = sum(float(data["links"][link_id]["crew_hours"]) for link_id in affected)
        if critical > int(row["max_combined_critical_links"]):
            errors.append(f"{district} recovery rule {first}-{second} exceeds combined critical-link limit")
        if crew > float(row["max_combined_crew_hours"]) + 1e-6:
            errors.append(f"{district} recovery rule {first}-{second} exceeds combined crew-hour limit")

    rank = {window_id: int(row["rank"]) for window_id, row in data["windows"].items()}
    for row in data["recovery_pair_rules"]:
        left = row["link_id_a"]
        right = row["link_id_b"]
        if left in assigned and right in assigned:
            separation = abs(rank[assigned[left]] - rank[assigned[right]])
            if separation < int(row["min_rank_separation"]):
                errors.append(
                    f"Recovery pair {left},{right} has rank separation {separation}, below {row['min_rank_separation']}"
                )

    cutsets: dict[str, dict[str, object]] = defaultdict(lambda: {"links": [], "limit": None})
    for row in data["continuity_cutsets"]:
        cutset = cutsets[row["cutset_id"]]
        cutset["links"].append(row["link_id"])
        limit = int(row["max_out_in_window"])
        if cutset["limit"] is None:
            cutset["limit"] = limit
        elif cutset["limit"] != limit:
            errors.append(f"Continuity cutset {row['cutset_id']} has inconsistent limits")
    for cutset_id, info in cutsets.items():
        links = [link_id for link_id in info["links"] if link_id in data["links"]]
        limit = int(info["limit"])
        for window_id in data["windows"]:
            count = sum(1 for link_id in links if assigned.get(link_id) == window_id)
            if count > limit:
                errors.append(
                    f"Continuity cutset {cutset_id} has {count} simultaneous outages in {window_id}, limit {limit}"
                )

    specialist_by_link = defaultdict(list)
    for row in data["specialist_requirements"]:
        specialist_by_link[row["link_id"]].append(row)
    for row in data["specialist_capacity"]:
        window_id = row["window_id"]
        specialist_type = row["specialist_type"]
        used = sum(
            float(req["hours"])
            for link_id in by_window.get(window_id, [])
            for req in specialist_by_link.get(link_id, [])
            if req["specialist_type"] == specialist_type
        )
        if used > float(row["capacity_hours"]) + 1e-6:
            errors.append(f"{window_id}/{specialist_type}: specialist hours {used:.3f} exceed capacity {row['capacity_hours']}")

    for row in data["rolling_service_limits"]:
        group_id = row["group_id"]
        start_rank = rank[row["start_window_id"]]
        end_rank = rank[row["end_window_id"]]
        members = data["service_members"].get(group_id, [])
        count = sum(
            1 for link_id in members
            if link_id in assigned and start_rank <= rank[assigned[link_id]] <= end_rank
        )
        if count > int(row["max_links_in_block"]):
            errors.append(f"{group_id}: rolling block {row['start_window_id']}-{row['end_window_id']} has {count} links, limit {row['max_links_in_block']}")

    for row in data["precedence"]:
        before = row["before_link_id"]
        after = row["after_link_id"]
        if before in assigned and after in assigned:
            gap = rank[assigned[after]] - rank[assigned[before]]
            if gap < int(row["min_rank_gap"]):
                errors.append(f"Precedence {before} before {after} violated")

    objective = 0.0
    used_windows = set(by_window)
    used_district_windows = set(by_district_window)
    for link_id, window_id in assigned.items():
        if (link_id, window_id) not in data["eligible"]:
            continue
        link = data["links"][link_id]
        window = data["windows"][window_id]
        eligible = data["eligible"][(link_id, window_id)]
        objective += (
            float(link["duration_hours"])
            * float(link["impact_cost_per_hour"])
            * float(window["traffic_multiplier"])
            + float(eligible["extra_access_cost"])
        )
    for window_id in used_windows:
        objective += float(data["windows"][window_id]["activation_cost"])
    district_used_counts: dict[str, int] = defaultdict(int)
    for district, window_id in used_district_windows:
        district_row = data["districts"][district]
        objective += float(district_row["mobilization_cost_per_window"])
        district_used_counts[district] += 1
    for district, count in district_used_counts.items():
        district_row = data["districts"][district]
        excess = max(0, count - int(district_row["preferred_max_windows"]))
        objective += excess * float(district_row["extra_fragmentation_penalty"])

    return {
        "environment": ENV_NAME,
        "feasible": not errors,
        "objective": objective,
        "total_cost": objective,
        "used_window_count": len(used_windows),
        "used_district_windows": len(used_district_windows),
        "errors": errors[:200],
        "error_count": len(errors),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", required=True, type=Path)
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.solution, args.env_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
