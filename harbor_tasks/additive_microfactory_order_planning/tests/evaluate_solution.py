#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ENV_NAME = "additive_microfactory_order_planning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS = ["row_type", "printer_id", "material_id", "order_id", "value"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    return {
        "config": json.loads((data_dir / "config.json").read_text(encoding="utf-8")),
        "printers": {row["printer_id"]: row for row in read_csv(data_dir / "printers.csv")},
        "materials": {row["material_id"]: row for row in read_csv(data_dir / "materials.csv")},
        "orders": {row["order_id"]: row for row in read_csv(data_dir / "orders.csv")},
        "elig": {
            (row["printer_id"], row["material_id"]): row
            for row in read_csv(data_dir / "printer_material_eligibility.csv")
        },
    }


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    tol = float(data["config"]["feasibility_tolerance"])
    integer_tol = float(data["config"].get("integer_tolerance", 1e-5))
    errors: list[str] = []
    setup: defaultdict[tuple[str, str], float] = defaultdict(float)
    produce: defaultdict[tuple[str, str, str], float] = defaultdict(float)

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
            printer_id = row["printer_id"].strip()
            material_id = row["material_id"].strip()
            order_id = row["order_id"].strip()
            try:
                value = float(row["value"])
            except ValueError:
                errors.append(f"Line {line}: value is not numeric")
                continue
            if value < -tol:
                errors.append(f"Line {line}: negative value")
                continue
            if row_type == "setup":
                if (printer_id, material_id) not in data["elig"] or order_id:
                    errors.append(f"Line {line}: invalid setup row")
                    continue
                setup[printer_id, material_id] += value
            elif row_type == "produce":
                if order_id not in data["orders"]:
                    errors.append(f"Line {line}: invalid order")
                    continue
                expected_material = data["orders"][order_id]["material_id"]
                if material_id != expected_material or (printer_id, material_id) not in data["elig"]:
                    errors.append(f"Line {line}: invalid produce row")
                    continue
                produce[printer_id, material_id, order_id] += value
            else:
                errors.append(f"Line {line}: unknown row_type {row_type}")

    for key, value in setup.items():
        if value > 1.0 + tol:
            errors.append(f"{key[0]},{key[1]} setup value exceeds 1")
        if abs(value - round(value)) > integer_tol:
            errors.append(f"{key[0]},{key[1]} setup value must be binary")
    for key, value in produce.items():
        if abs(value - round(value)) > integer_tol:
            errors.append(f"{key[2]} production on {key[0]} must be an integer part count")

    profit = 0.0
    produced_by_order: defaultdict[str, float] = defaultdict(float)
    material_used: defaultdict[str, float] = defaultdict(float)
    printer_hours: defaultdict[str, float] = defaultdict(float)

    for (printer_id, material_id), value in setup.items():
        if value <= tol:
            continue
        elig = data["elig"][printer_id, material_id]
        printer_hours[printer_id] += float(elig["setup_hours"]) * value
        profit -= float(elig["setup_cost"]) * value

    for (printer_id, material_id, order_id), quantity in produce.items():
        if quantity <= tol:
            continue
        order = data["orders"][order_id]
        elig = data["elig"][printer_id, material_id]
        printer = data["printers"][printer_id]
        if setup[printer_id, material_id] + tol < 1.0:
            errors.append(f"{order_id} produced on {printer_id} without material setup")
        if int(order["regulated"]) and not int(printer["medical_certified"]):
            errors.append(f"{order_id} is regulated and cannot use uncertified {printer_id}")
        if produced_by_order[order_id] + quantity > float(order["requested_parts"]) + tol:
            errors.append(f"{order_id} exceeds requested parts")
        produced_by_order[order_id] += quantity
        hours = quantity * float(order["print_hours_per_part"]) / float(elig["speed_multiplier"])
        material = quantity * float(order["material_kg_per_part"]) * (1.0 + float(elig["scrap_rate"]))
        printer_hours[printer_id] += hours
        material_used[material_id] += material
        profit += quantity * float(order["revenue_per_part"])
        profit -= hours * float(elig["variable_cost_per_hour"])
        profit -= material * float(data["materials"][material_id]["material_cost_per_kg"])

    for printer_id, printer in data["printers"].items():
        if printer_hours[printer_id] > float(printer["available_hours"]) + tol:
            errors.append(f"{printer_id} exceeds available printer hours")
    for material_id, material in data["materials"].items():
        if material_used[material_id] > float(material["inventory_kg"]) + tol:
            errors.append(f"{material_id} exceeds qualified inventory")

    for order_id, order in data["orders"].items():
        requested = float(order["requested_parts"])
        if produced_by_order[order_id] > requested + tol:
            errors.append(f"{order_id} exceeds requested quantity")
        floor = float(order["minimum_fill_rate"]) * requested
        if produced_by_order[order_id] + tol < floor:
            errors.append(f"{order_id} misses required fill rate")

    return {
        "environment": ENV_NAME,
        "feasible": not errors,
        "profit": profit,
        "produced_parts": sum(produced_by_order.values()),
        "active_setups": sum(1 for value in setup.values() if value > tol),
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
