#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import DefaultDict


ENV_NAME = "IndustryOR_96"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    SOURCE_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = SOURCE_ROOT / "agent_envs" / ENV_NAME
else:
    SOURCE_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
SOLUTION_COLUMNS = ["row_type", "pattern_id", "lot_id", "shift_id", "rank", "size_id", "quantity"]
ROW_TYPES = {"use", "cut"}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fobj:
        return list(csv.DictReader(fobj))


def keyed(rows: list[dict[str, str]], keys: tuple[str, ...], table_name: str) -> dict[tuple[str, ...], dict[str, str]]:
    result: dict[tuple[str, ...], dict[str, str]] = {}
    for row in rows:
        key = tuple(row[item] for item in keys)
        if key in result:
            raise ValueError(f"{table_name}: duplicate key {key}")
        result[key] = row
    return result


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    lots = keyed(read_csv(data_dir / "pipe_lots.csv"), ("lot_id",), "pipe_lots.csv")
    sizes = keyed(read_csv(data_dir / "finished_sizes.csv"), ("size_id",), "finished_sizes.csv")
    shifts = keyed(read_csv(data_dir / "saw_shifts.csv"), ("shift_id",), "saw_shifts.csv")
    ranks = keyed(read_csv(data_dir / "rank_surcharges.csv"), ("rank",), "rank_surcharges.csv")
    return {
        "config": config,
        "lots": {key[0]: row for key, row in lots.items()},
        "sizes": {key[0]: row for key, row in sizes.items()},
        "shifts": {key[0]: row for key, row in shifts.items()},
        "rank_surcharges": {int(key[0]): row for key, row in ranks.items()},
        "forbidden_pairings": read_csv(data_dir / "forbidden_pairings.csv"),
        "shift_commitments": read_csv(data_dir / "shift_commitments.csv"),
    }


def f(row: dict[str, str], key: str, default: float | None = None) -> float:
    value = row.get(key, "")
    if value == "" and default is not None:
        return default
    return float(value)


def i(row: dict[str, str], key: str) -> int:
    return int(round(f(row, key)))


def b(row: dict[str, str], key: str) -> bool:
    return str(row[key]).strip() in {"1", "true", "True", "YES", "yes"}


def close(a: float, b_value: float, tol: float) -> bool:
    return abs(a - b_value) <= tol


def is_int(value: float, tol: float) -> bool:
    return close(value, round(value), tol)


def eligible(lot: dict[str, str], size: dict[str, str]) -> bool:
    if i(lot, "grade_score") < i(size, "min_grade_score"):
        return False
    if b(size, "requires_galvanized") and not b(lot, "galvanized_cert"):
        return False
    if b(size, "requires_precision") and not b(lot, "precision_cert"):
        return False
    return True


def positive_sizes(cuts: dict[str, int]) -> list[str]:
    return [size_id for size_id, qty in cuts.items() if qty > 0]


def pattern_metrics(data: dict, lot_id: str, shift_id: str, cuts: dict[str, int]) -> dict[str, float]:
    lot = data["lots"][lot_id]
    shift = data["shifts"][shift_id]
    size_ids = positive_sizes(cuts)
    pieces = sum(cuts.values())
    consumed = sum(f(data["sizes"][size_id], "length_mm") * qty for size_id, qty in cuts.items())
    consumed += f(lot, "kerf_mm") * max(0, pieces - 1)
    usable = f(lot, "raw_length_mm") - f(lot, "trim_allowance_mm")
    remnant = usable - consumed
    per_pipe_minutes = f(lot, "load_unload_minutes") + sum(
        f(data["sizes"][size_id], "cut_minutes_per_piece") * qty for size_id, qty in cuts.items()
    )
    setup_minutes = (
        f(shift, "setup_base_minutes")
        + f(lot, "setup_calibration_minutes")
        + f(shift, "blade_change_minutes") * max(0, len(size_ids) - 1)
    )
    return {
        "pieces": pieces,
        "distinct_sizes": len(size_ids),
        "usable_mm": usable,
        "consumed_mm": consumed,
        "remnant_mm": remnant,
        "per_pipe_minutes": per_pipe_minutes,
        "setup_minutes": setup_minutes,
    }


def pattern_rule_errors(data: dict, lot_id: str, cuts: dict[str, int]) -> list[str]:
    errors: list[str] = []
    lot = data["lots"][lot_id]
    metrics = pattern_metrics(data, lot_id, next(iter(data["shifts"])), cuts)
    if metrics["pieces"] <= 0:
        errors.append("pattern has no pieces")
    if metrics["pieces"] > int(data["config"]["max_pieces_per_pipe"]):
        errors.append(f"pattern has {metrics['pieces']} pieces")
    if metrics["distinct_sizes"] > int(data["config"]["max_distinct_sizes_per_pattern"]):
        errors.append(f"pattern has {metrics['distinct_sizes']} distinct sizes")
    if metrics["remnant_mm"] < -1e-7:
        errors.append(f"pattern exceeds usable length by {-metrics['remnant_mm']:.4f} mm")
    if metrics["remnant_mm"] > f(lot, "max_remnant_mm") + 1e-7:
        errors.append(f"pattern remnant {metrics['remnant_mm']:.4f} exceeds lot maximum")
    for size_id in positive_sizes(cuts):
        if not eligible(lot, data["sizes"][size_id]):
            errors.append(f"{size_id} is not eligible for {lot_id}")
    present = set(positive_sizes(cuts))
    for row in data["forbidden_pairings"]:
        if row["size_id"] in present and row["conflict_size_id"] in present:
            errors.append(f"forbidden pairing {row['size_id']}/{row['conflict_size_id']}")
    return errors


def parse_solution(path: Path, data: dict) -> dict:
    errors: list[str] = []
    use_rows: dict[str, dict] = {}
    cuts: DefaultDict[str, DefaultDict[str, int]] = defaultdict(lambda: defaultdict(int))
    pattern_lot_shift: dict[str, tuple[str, str]] = {}
    lot_ids = set(data["lots"])
    shift_ids = set(data["shifts"])
    size_ids = set(data["sizes"])

    with path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != SOLUTION_COLUMNS:
            return {"use_rows": use_rows, "cuts": cuts, "errors": [f"Solution columns must be exactly {SOLUTION_COLUMNS}"]}
        for line_no, row in enumerate(reader, start=2):
            row_type = row["row_type"].strip()
            pattern_id = row["pattern_id"].strip()
            lot_id = row["lot_id"].strip()
            shift_id = row["shift_id"].strip()
            size_id = row["size_id"].strip()
            try:
                quantity = float(row["quantity"])
            except ValueError:
                errors.append(f"Line {line_no}: quantity is not numeric")
                continue
            if row_type not in ROW_TYPES:
                errors.append(f"Line {line_no}: unknown row_type {row_type}")
                continue
            if not pattern_id:
                errors.append(f"Line {line_no}: missing pattern_id")
                continue
            if lot_id not in lot_ids:
                errors.append(f"Line {line_no}: unknown lot_id {lot_id}")
                continue
            if shift_id not in shift_ids:
                errors.append(f"Line {line_no}: unknown shift_id {shift_id}")
                continue
            if quantity < -1e-9:
                errors.append(f"Line {line_no}: negative quantity {quantity}")
                continue
            if not is_int(quantity, float(data["config"]["integrality_tolerance"])):
                errors.append(f"Line {line_no}: quantity {quantity} is not integer")
                continue
            key = (lot_id, shift_id)
            if pattern_id in pattern_lot_shift and pattern_lot_shift[pattern_id] != key:
                errors.append(f"Line {line_no}: pattern {pattern_id} uses inconsistent lot/shift")
                continue
            pattern_lot_shift[pattern_id] = key
            qty_int = int(round(quantity))
            if row_type == "use":
                if pattern_id in use_rows:
                    errors.append(f"Line {line_no}: duplicate use row for {pattern_id}")
                    continue
                if size_id:
                    errors.append(f"Line {line_no}: use rows must leave size_id blank")
                    continue
                if qty_int <= 0:
                    errors.append(f"Line {line_no}: use quantity must be positive")
                    continue
                try:
                    rank = int(row["rank"])
                except ValueError:
                    errors.append(f"Line {line_no}: use row rank is not an integer")
                    continue
                use_rows[pattern_id] = {"lot_id": lot_id, "shift_id": shift_id, "rank": rank, "quantity": qty_int}
            else:
                if row["rank"].strip():
                    errors.append(f"Line {line_no}: cut rows must leave rank blank")
                    continue
                if size_id not in size_ids:
                    errors.append(f"Line {line_no}: unknown size_id {size_id}")
                    continue
                if qty_int > 0:
                    cuts[pattern_id][size_id] += qty_int

    for pattern_id in set(cuts) - set(use_rows):
        errors.append(f"{pattern_id}: cut rows without a use row")
    for pattern_id in set(use_rows) - set(cuts):
        errors.append(f"{pattern_id}: use row without positive cut rows")
    return {"use_rows": use_rows, "cuts": cuts, "errors": errors}


def compute_components(data: dict, parsed: dict) -> dict[str, float]:
    use_rows = parsed["use_rows"]
    cuts = parsed["cuts"]
    produced: DefaultDict[str, float] = defaultdict(float)
    produced_by_shift: DefaultDict[tuple[str, str], float] = defaultdict(float)
    lot_usage: DefaultDict[str, float] = defaultdict(float)
    shift_minutes: DefaultDict[str, float] = defaultdict(float)
    shift_setups: DefaultDict[str, float] = defaultdict(float)
    raw_pipe_cost = 0.0
    labor_cost = 0.0

    for pattern_id, use in use_rows.items():
        lot_id = use["lot_id"]
        shift_id = use["shift_id"]
        count = use["quantity"]
        cut_counts = {size_id: int(cuts[pattern_id].get(size_id, 0)) for size_id in data["sizes"]}
        metrics = pattern_metrics(data, lot_id, shift_id, cut_counts)
        lot = data["lots"][lot_id]
        shift = data["shifts"][shift_id]
        raw_pipe_cost += f(lot, "base_cost") * count
        minutes = metrics["setup_minutes"] + metrics["per_pipe_minutes"] * count
        shift_minutes[shift_id] += minutes
        shift_setups[shift_id] += 1.0
        labor_cost += minutes * f(shift, "labor_cost_per_minute")
        lot_usage[lot_id] += count
        for size_id, qty in cut_counts.items():
            produced[size_id] += qty * count
            produced_by_shift[(shift_id, size_id)] += qty * count

    active_count = len(use_rows)
    rank_surcharge = sum(
        f(data["rank_surcharges"][rank], "surcharge_rate") * float(data["config"]["reference_pipe_value"])
        for rank in range(1, active_count + 1)
        if rank in data["rank_surcharges"]
    )
    surplus_penalty = 0.0
    for size_id, size in data["sizes"].items():
        surplus_penalty += max(0.0, produced[size_id] - f(size, "demand_units")) * f(size, "surplus_penalty")
    total_cost = raw_pipe_cost + labor_cost + rank_surcharge + surplus_penalty
    return {
        "raw_pipe_cost": raw_pipe_cost,
        "labor_cost": labor_cost,
        "rank_surcharge": rank_surcharge,
        "surplus_penalty": surplus_penalty,
        "total_cost": total_cost,
        "objective": total_cost,
        "active_patterns": float(active_count),
        "produced": dict(produced),
        "produced_by_shift": {f"{k[0]}|{k[1]}": v for k, v in produced_by_shift.items()},
        "lot_usage": dict(lot_usage),
        "shift_minutes": dict(shift_minutes),
        "shift_setups": dict(shift_setups),
    }


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    parsed = parse_solution(solution_path, data)
    errors: list[str] = list(parsed["errors"])
    use_rows = parsed["use_rows"]
    cuts = parsed["cuts"]
    tol = float(data["config"]["feasibility_tolerance"])

    if len(use_rows) > int(data["config"]["max_active_patterns"]):
        errors.append(f"active pattern count {len(use_rows)} exceeds maximum")

    ranks = [row["rank"] for row in use_rows.values()]
    if sorted(ranks) != list(range(1, len(use_rows) + 1)):
        errors.append("ranks must be unique and contiguous starting at 1")
    ranked = sorted(use_rows.items(), key=lambda item: item[1]["rank"])
    for (pat_a, row_a), (pat_b, row_b) in zip(ranked, ranked[1:]):
        if row_a["quantity"] + tol < row_b["quantity"]:
            errors.append(f"rank order violation: {pat_a} has fewer pipes than {pat_b}")

    for pattern_id, use in use_rows.items():
        cut_counts = {size_id: int(cuts[pattern_id].get(size_id, 0)) for size_id in data["sizes"]}
        for message in pattern_rule_errors(data, use["lot_id"], cut_counts):
            errors.append(f"{pattern_id}: {message}")

    components = compute_components(data, parsed)
    for size_id, size in data["sizes"].items():
        produced = float(components["produced"].get(size_id, 0.0))
        demand = f(size, "demand_units")
        max_allowed = demand + f(size, "max_surplus_units")
        if produced + tol < demand:
            errors.append(f"{size_id}: produced {produced} below demand {demand}")
        if produced - tol > max_allowed:
            errors.append(f"{size_id}: produced {produced} exceeds allowed maximum {max_allowed}")

    for lot_id, lot in data["lots"].items():
        used = float(components["lot_usage"].get(lot_id, 0.0))
        if used - tol > f(lot, "available_pipes"):
            errors.append(f"{lot_id}: uses {used} pipes beyond availability")
        if used > tol and used + tol < f(lot, "min_release_pipes"):
            errors.append(f"{lot_id}: uses {used} pipes below minimum release")

    for shift_id, shift in data["shifts"].items():
        minutes = float(components["shift_minutes"].get(shift_id, 0.0))
        setups = float(components["shift_setups"].get(shift_id, 0.0))
        if minutes - tol > f(shift, "available_minutes"):
            errors.append(f"{shift_id}: uses {minutes:.4f} minutes beyond availability")
        if setups - tol > f(shift, "max_pattern_setups"):
            errors.append(f"{shift_id}: uses {setups} setups beyond shift limit")

    for row in data["shift_commitments"]:
        value = float(components["produced_by_shift"].get(f"{row['shift_id']}|{row['size_id']}", 0.0))
        min_units = f(row, "min_units", 0.0)
        if value + tol < min_units:
            errors.append(f"{row['shift_id']}/{row['size_id']}: produced {value} below commitment {min_units}")
        if row.get("max_units", "").strip():
            max_units = f(row, "max_units")
            if value - tol > max_units:
                errors.append(f"{row['shift_id']}/{row['size_id']}: produced {value} above commitment maximum {max_units}")

    result = {
        "feasible": not errors,
        "errors": errors,
        "error_count": len(errors),
    }
    for key, value in components.items():
        if isinstance(value, (int, float)) and math.isfinite(float(value)):
            result[key] = float(value)
        else:
            result[key] = value
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate an IndustryOR_96 solution.")
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    print(json.dumps(evaluate(args.solution, args.env_dir), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
