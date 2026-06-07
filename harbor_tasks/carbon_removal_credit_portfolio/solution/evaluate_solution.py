#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ENV_NAME = "carbon_removal_credit_portfolio"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS = ["row_type", "buyer_id", "project_id", "value"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    return {
        "config": json.loads((data_dir / "config.json").read_text(encoding="utf-8")),
        "buyers": {row["buyer_id"]: row for row in read_csv(data_dir / "buyers.csv")},
        "projects": {row["project_id"]: row for row in read_csv(data_dir / "projects.csv")},
        "elig": {
            (row["buyer_id"], row["project_id"]): row
            for row in read_csv(data_dir / "buyer_project_eligibility.csv")
        },
    }


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    tol = float(data["config"]["feasibility_tolerance"])
    durable_years = float(data["config"]["durable_year_threshold"])
    errors: list[str] = []
    contract: defaultdict[str, float] = defaultdict(float)
    allocate: defaultdict[tuple[str, str], float] = defaultdict(float)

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
            buyer_id = row["buyer_id"].strip()
            project_id = row["project_id"].strip()
            try:
                value = float(row["value"])
            except ValueError:
                errors.append(f"Line {line}: value is not numeric")
                continue
            if value < -tol:
                errors.append(f"Line {line}: negative value")
                continue
            if row_type == "contract":
                if buyer_id or project_id not in data["projects"]:
                    errors.append(f"Line {line}: invalid contract row")
                    continue
                contract[project_id] += value
            elif row_type == "allocate":
                if (buyer_id, project_id) not in data["elig"]:
                    errors.append(f"Line {line}: invalid allocation pair")
                    continue
                allocate[buyer_id, project_id] += value
            else:
                errors.append(f"Line {line}: unknown row_type {row_type}")

    for project_id, value in contract.items():
        if value > 1.0 + tol:
            errors.append(f"{project_id} contract value exceeds 1")
        if abs(value - round(value)) > 1e-5:
            errors.append(f"{project_id} contract value must be binary")

    objective = 0.0
    buyer_cost: defaultdict[str, float] = defaultdict(float)
    for project_id, project in data["projects"].items():
        total = sum(allocate[buyer_id, project_id] for buyer_id in data["buyers"])
        if total > float(project["available_tonnes"]) + tol:
            errors.append(f"{project_id} exceeds available tonnes")
        if total > tol and contract[project_id] + tol < 1.0:
            errors.append(f"{project_id} receives allocation without a contract")
        if contract[project_id] > 0.5 and total + tol < float(project["min_contract_tonnes"]):
            errors.append(f"{project_id} misses minimum contract tonnes")
        objective += float(project["fixed_onboarding_kusd"]) * contract[project_id]

    for (buyer_id, project_id), tonnes in allocate.items():
        if tonnes <= tol:
            continue
        elig = data["elig"][buyer_id, project_id]
        if tonnes > float(elig["max_tonnes"]) + tol:
            errors.append(f"{buyer_id},{project_id} exceeds buyer-project maximum")
        project = data["projects"][project_id]
        net_cost = tonnes * (float(project["price_per_tonne"]) - float(elig["preference_bonus_per_tonne"])) / 1000.0
        objective += net_cost
        buyer_cost[buyer_id] += tonnes * float(project["price_per_tonne"]) / 1000.0

    for buyer_id, buyer in data["buyers"].items():
        target = float(buyer["target_tonnes"])
        total = sum(allocate[buyer_id, project_id] for project_id in data["projects"])
        if abs(total - target) > 1e-4:
            errors.append(f"{buyer_id} target tonnes not met")
        if buyer_cost[buyer_id] > float(buyer["budget_kusd"]) + tol:
            errors.append(f"{buyer_id} exceeds budget")
        durable = sum(
            allocate[buyer_id, project_id]
            for project_id, project in data["projects"].items()
            if float(project["permanence_years"]) >= durable_years
        )
        if durable + tol < float(buyer["min_durable_share"]) * target:
            errors.append(f"{buyer_id} misses durable-removal share")
        local = sum(
            allocate[buyer_id, project_id]
            for project_id, project in data["projects"].items()
            if project["region"] == buyer["home_region"]
        )
        if local + tol < float(buyer["min_home_region_share"]) * target:
            errors.append(f"{buyer_id} misses home-region share")
        for project_id in data["projects"]:
            if allocate[buyer_id, project_id] > float(buyer["max_single_project_share"]) * target + tol:
                errors.append(f"{buyer_id} exceeds concentration cap on {project_id}")

    return {
        "environment": ENV_NAME,
        "feasible": not errors,
        "objective": objective,
        "total_cost": objective,
        "contracted_projects": sum(1 for value in contract.values() if value > 0.5),
        "allocated_tonnes": sum(allocate.values()),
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
