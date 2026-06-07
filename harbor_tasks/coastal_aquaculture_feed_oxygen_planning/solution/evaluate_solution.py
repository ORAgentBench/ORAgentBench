#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ENV_NAME = "coastal_aquaculture_feed_oxygen_planning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS = ["row_type", "cage_id", "day", "feed_id", "value"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    return {
        "config": json.loads((data_dir / "config.json").read_text(encoding="utf-8")),
        "cages": {row["cage_id"]: row for row in read_csv(data_dir / "cages.csv")},
        "feeds": {row["feed_id"]: row for row in read_csv(data_dir / "feed_options.csv")},
        "days": {row["day"]: row for row in read_csv(data_dir / "days.csv")},
        "conditions": {
            (row["cage_id"], row["day"]): row
            for row in read_csv(data_dir / "cage_day_conditions.csv")
        },
    }


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    cfg = data["config"]
    tol = float(cfg["feasibility_tolerance"])
    errors: list[str] = []
    feed: defaultdict[tuple[str, str, str], float] = defaultdict(float)
    aeration: defaultdict[tuple[str, str], float] = defaultdict(float)

    with solution_path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != COLUMNS:
            return {
                "environment": ENV_NAME,
                "feasible": False,
                "errors": [f"Solution columns must be exactly {COLUMNS}"],
                "error_count": 1,
            }
        for line, row in enumerate(reader, start=2):
            row_type = row["row_type"].strip()
            cage_id = row["cage_id"].strip()
            day = row["day"].strip()
            feed_id = row["feed_id"].strip()
            try:
                value = float(row["value"])
            except ValueError:
                errors.append(f"Line {line}: value is not numeric")
                continue
            if value < -tol:
                errors.append(f"Line {line}: negative value")
                continue
            if row_type == "feed":
                if cage_id not in data["cages"] or day not in data["days"] or feed_id not in data["feeds"]:
                    errors.append(f"Line {line}: invalid feed row")
                    continue
                feed[cage_id, day, feed_id] += value
            elif row_type == "aeration":
                if cage_id not in data["cages"] or day not in data["days"] or feed_id:
                    errors.append(f"Line {line}: invalid aeration row")
                    continue
                aeration[cage_id, day] += value
            else:
                errors.append(f"Line {line}: unknown row_type {row_type}")

    objective = 0.0
    for cage_id, cage in data["cages"].items():
        for day, day_row in data["days"].items():
            cond = data["conditions"][cage_id, day]
            total_feed = sum(feed[cage_id, day, f] for f in data["feeds"])
            min_feed = float(cage["min_feed_kg"]) * float(cond["appetite_factor"])
            max_feed = float(cage["max_feed_kg"]) * float(cond["appetite_factor"])
            if total_feed + tol < min_feed:
                errors.append(f"{cage_id},{day} misses minimum ration")
            if total_feed > max_feed + tol:
                errors.append(f"{cage_id},{day} exceeds maximum ration")
            protein = sum(feed[cage_id, day, f] * float(data["feeds"][f]["protein_fraction"]) for f in data["feeds"])
            if protein + tol < float(cage["min_protein_fraction"]) * total_feed:
                errors.append(f"{cage_id},{day} misses protein blend")
            oxygen_load = sum(feed[cage_id, day, f] * float(data["feeds"][f]["oxygen_load_per_kg"]) for f in data["feeds"])
            oxygen = (
                float(day_row["baseline_oxygen_mg_l"])
                + aeration[cage_id, day] * float(cfg["aeration_oxygen_gain_per_hour"])
                - float(cond["oxygen_sensitivity"]) * float(cage["biomass_tonnes"])
                - 0.0012 * oxygen_load
            )
            if oxygen + tol < float(cage["min_oxygen_mg_l"]):
                errors.append(f"{cage_id},{day} misses dissolved-oxygen safeguard")
            objective += aeration[cage_id, day] * (
                float(cfg["aeration_fixed_cost_per_hour"]) + float(day_row["power_cost_per_hour"]) * 42.0
            )
            for feed_id, feed_row in data["feeds"].items():
                objective += feed[cage_id, day, feed_id] * float(feed_row["cost_per_kg"])

    for day, day_row in data["days"].items():
        total_feed = sum(feed[cage_id, day, feed_id] for cage_id in data["cages"] for feed_id in data["feeds"])
        if total_feed > float(day_row["feed_barge_capacity_kg"]) + tol:
            errors.append(f"{day} exceeds feed barge capacity")
        total_aeration = sum(aeration[cage_id, day] for cage_id in data["cages"])
        if total_aeration > float(day_row["aerator_hour_limit"]) + tol:
            errors.append(f"{day} exceeds aerator-hour limit")
        fishmeal = sum(
            feed[cage_id, day, feed_id] * float(data["feeds"][feed_id]["fishmeal_share"])
            for cage_id in data["cages"]
            for feed_id in data["feeds"]
        )
        if fishmeal > float(day_row["max_fishmeal_kg"]) + tol:
            errors.append(f"{day} exceeds fishmeal limit")

    return {
        "environment": ENV_NAME,
        "feasible": not errors,
        "objective": objective,
        "total_cost": objective,
        "total_feed_kg": sum(feed.values()),
        "total_aeration_hours": sum(aeration.values()),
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
