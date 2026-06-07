#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ENV_NAME = "second_life_battery_pack_assembly"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS = ["row_type", "line_id", "order_id", "lot_id", "value"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    return {
        "config": json.loads((data_dir / "config.json").read_text(encoding="utf-8")),
        "lines": {row["line_id"]: row for row in read_csv(data_dir / "assembly_lines.csv")},
        "orders": {row["order_id"]: row for row in read_csv(data_dir / "pack_orders.csv")},
        "lots": {row["lot_id"]: row for row in read_csv(data_dir / "cell_lots.csv")},
        "line_family": {
            (row["line_id"], row["pack_family"]): row
            for row in read_csv(data_dir / "line_family_eligibility.csv")
        },
        "compat": {
            (row["order_id"], row["lot_id"]): row
            for row in read_csv(data_dir / "lot_order_compatibility.csv")
        },
    }


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    tol = float(data["config"]["feasibility_tolerance"])
    integer_tol = float(data["config"].get("integer_tolerance", 1e-5))
    warranty_risk_cost_scale = float(data["config"].get("warranty_risk_cost_scale", 35.0))
    errors: list[str] = []
    setup: defaultdict[tuple[str, str], float] = defaultdict(float)
    build: defaultdict[tuple[str, str, str], float] = defaultdict(float)

    families = {row["pack_family"] for row in data["orders"].values()}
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
            line_id = row["line_id"].strip()
            order_id = row["order_id"].strip()
            lot_id = row["lot_id"].strip()
            try:
                value = float(row["value"])
            except ValueError:
                errors.append(f"Line {line}: value is not numeric")
                continue
            if value < -tol:
                errors.append(f"Line {line}: negative value")
                continue
            if row_type == "setup":
                if (line_id, order_id) not in data["line_family"] or lot_id:
                    errors.append(f"Line {line}: invalid setup row")
                    continue
                setup[line_id, order_id] += value
            elif row_type == "build":
                if line_id not in data["lines"] or order_id not in data["orders"] or (order_id, lot_id) not in data["compat"]:
                    errors.append(f"Line {line}: invalid build row")
                    continue
                family = data["orders"][order_id]["pack_family"]
                if (line_id, family) not in data["line_family"]:
                    errors.append(f"Line {line}: line cannot build order family")
                    continue
                build[line_id, order_id, lot_id] += value
            else:
                errors.append(f"Line {line}: unknown row_type {row_type}")

    for key, value in setup.items():
        if value > 1.0 + tol:
            errors.append(f"{key[0]},{key[1]} setup value exceeds 1")
        if abs(value - round(value)) > integer_tol:
            errors.append(f"{key[0]},{key[1]} setup must be binary")
    for key, value in build.items():
        if abs(value - round(value)) > integer_tol:
            errors.append(f"{key[1]} build quantity from {key[2]} must be integer")

    profit = 0.0
    line_hours: defaultdict[str, float] = defaultdict(float)
    lot_cells: defaultdict[str, float] = defaultdict(float)
    order_packs: defaultdict[str, float] = defaultdict(float)
    soh_weight: defaultdict[str, float] = defaultdict(float)
    safety_weight: defaultdict[str, float] = defaultdict(float)

    for (line_id, family), value in setup.items():
        if value <= tol:
            continue
        row = data["line_family"][line_id, family]
        line_hours[line_id] += float(row["setup_hours"]) * value
        profit -= float(row["setup_cost"]) * value

    for (line_id, order_id, lot_id), packs in build.items():
        if packs <= tol:
            continue
        order = data["orders"][order_id]
        family = order["pack_family"]
        lot = data["lots"][lot_id]
        compat = data["compat"][order_id, lot_id]
        line_family = data["line_family"][line_id, family]
        if setup[line_id, family] + tol < 1.0:
            errors.append(f"{line_id} builds {family} without setup")
        if packs > float(compat["max_packs"]) + tol:
            errors.append(f"{order_id},{lot_id} exceeds compatible pack limit")
        cells = packs * float(order["cells_per_pack"])
        lot_cells[lot_id] += cells
        order_packs[order_id] += packs
        soh_weight[order_id] += packs * float(lot["state_of_health"])
        safety_weight[order_id] += packs * float(lot["safety_score"])
        hours = packs * float(line_family["base_hours_per_pack"]) * float(compat["hours_multiplier"])
        line_hours[line_id] += hours
        profit += packs * float(order["revenue_per_pack"])
        profit -= cells * float(lot["cell_cost"])
        profit -= hours * float(data["lines"][line_id]["variable_cost_per_hour"])
        profit -= packs * (
            float(compat["test_cost_per_pack"])
            + warranty_risk_cost_scale * float(lot["warranty_factor"])
        )

    for line_id, row in data["lines"].items():
        if line_hours[line_id] > float(row["available_hours"]) + tol:
            errors.append(f"{line_id} exceeds available hours")
    for lot_id, row in data["lots"].items():
        if lot_cells[lot_id] > float(row["available_cells"]) + tol:
            errors.append(f"{lot_id} exceeds available cells")

    for order_id, order in data["orders"].items():
        packs = order_packs[order_id]
        requested = float(order["requested_packs"])
        if packs > requested + tol:
            errors.append(f"{order_id} exceeds requested packs")
        if packs + tol < float(order["minimum_fill_rate"]) * requested:
            errors.append(f"{order_id} misses fill commitment")
        if packs > tol:
            if soh_weight[order_id] + tol < float(order["min_avg_soh"]) * packs:
                errors.append(f"{order_id} misses average SOH threshold")
            if safety_weight[order_id] + tol < float(order["min_avg_safety_score"]) * packs:
                errors.append(f"{order_id} misses average safety threshold")

    return {
        "environment": ENV_NAME,
        "feasible": not errors,
        "profit": profit,
        "built_packs": sum(order_packs.values()),
        "active_setups": sum(1 for value in setup.values() if value > 0.5),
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
