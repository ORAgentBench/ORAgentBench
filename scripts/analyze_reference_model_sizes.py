#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import importlib.util
import inspect
import json
import os
import statistics
import subprocess
import sys
import traceback
from collections import defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TASKS_ROOT = ROOT / "harbor_tasks"
DEFAULT_DIFFICULTY_JSON = ROOT / "difficulty.json"
SOURCE_SCRIPTS = ROOT / "source" / "scripts"


SIZE_KEYS = {
    "variables",
    "constraints",
    "binary_variables",
    "integer_variables",
    "continuous_variables",
}
RUNTIME_KEYS = (
    "runtime_seconds",
    "solve_time_seconds",
    "solver_runtime_seconds",
    "elapsed_seconds",
    "case_search_runtime_seconds",
)


def load_json(path: Path) -> Any | None:
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except json.JSONDecodeError:
        return None


def load_difficulty(path: Path) -> dict[str, dict[str, Any]]:
    data = load_json(path) or {}
    tasks = data.get("tasks", {})
    return tasks if isinstance(tasks, dict) else {}


def immediate_task_dirs(tasks_root: Path) -> list[Path]:
    return sorted(p for p in tasks_root.iterdir() if (p / "task.toml").exists())


def reference_scripts(task_dir: Path) -> list[tuple[str, Path, Path]]:
    root_script = task_dir / "solution" / "solve_reference.py"
    if root_script.exists():
        return [("root", root_script, task_dir / "environment" / "app")]

    scripts: list[tuple[str, Path, Path]] = []
    for script in sorted((task_dir / "steps").glob("*/solution/solve_reference.py")):
        step_dir = script.parents[1]
        app_dir = step_dir / "workdir"
        if not app_dir.exists():
            app_dir = task_dir / "environment" / "app"
        scripts.append((step_dir.name, script, app_dir))
    return scripts


def metrics_paths(task_dir: Path, step: str) -> list[Path]:
    task = task_dir.name
    if step == "root":
        return [
            task_dir / "tests" / "reference_metrics.json",
            ROOT / "source" / "evals" / task / "reference_metrics.json",
        ]
    return [
        task_dir / "steps" / step / "tests" / "reference_metrics.json",
        ROOT / "source" / "evals" / task / "steps" / step / "tests" / "reference_metrics.json",
    ]


def first_number(data: Any, keys: tuple[str, ...]) -> float | None:
    if isinstance(data, dict):
        for key in keys:
            value = data.get(key)
            if isinstance(value, (int, float)):
                return float(value)
        for value in data.values():
            found = first_number(value, keys)
            if found is not None:
                return found
    elif isinstance(data, list):
        for value in data:
            found = first_number(value, keys)
            if found is not None:
                return found
    return None


def first_model_size(data: Any) -> dict[str, int]:
    if isinstance(data, dict):
        if {"variables", "constraints"}.issubset(data):
            return {
                key: int(value)
                for key, value in data.items()
                if key in SIZE_KEYS and isinstance(value, (int, float))
            }
        for value in data.values():
            found = first_model_size(value)
            if found:
                return found
    elif isinstance(data, list):
        for value in data:
            found = first_model_size(value)
            if found:
                return found
    return {}


def collect_existing_metrics(task_dir: Path, step: str) -> dict[str, Any]:
    for path in metrics_paths(task_dir, step):
        data = load_json(path)
        if not isinstance(data, dict):
            continue
        size = first_model_size(data)
        return {
            "metrics_path": str(path.relative_to(ROOT)),
            "metrics_model_size": size,
            "stored_runtime_seconds": first_number(data, RUNTIME_KEYS),
            "time_limit_seconds": first_number(data, ("time_limit_seconds",)),
            "reference_objective": data.get("reference_objective"),
            "best_bound": data.get("best_bound"),
        }
    return {
        "metrics_path": "",
        "metrics_model_size": {},
        "stored_runtime_seconds": None,
        "time_limit_seconds": None,
        "reference_objective": None,
        "best_bound": None,
    }


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def var_type_name(var: Any) -> str:
    for attr in ("VType", "vtype", "vartype"):
        value = getattr(var, attr, None)
        if callable(value):
            try:
                value = value()
            except Exception:
                value = None
        if value is not None:
            return str(value).upper()
    return ""


def count_model(model: Any) -> dict[str, Any]:
    try:
        update = getattr(model, "update", None)
        if callable(update):
            update()
    except Exception:
        pass

    def get_int(*names: str) -> int | None:
        for name in names:
            value = getattr(model, name, None)
            if callable(value):
                try:
                    value = value()
                except Exception:
                    continue
            if is_number(value):
                return int(value)
        return None

    variables = get_int("NumVars", "numVars", "getNVars")
    constraints = get_int("NumConstrs", "numConstrs", "getNConss")
    binary = get_int("NumBinVars", "numBinVars", "getNBinVars")
    integer = get_int("NumIntVars", "numIntVars", "getNIntVars")
    continuous = get_int("NumContVars", "numContVars", "getNContVars")

    vars_list = None
    get_vars = getattr(model, "getVars", None)
    if callable(get_vars):
        try:
            vars_list = list(get_vars())
        except Exception:
            vars_list = None
    if variables is None and vars_list is not None:
        variables = len(vars_list)
    if (binary is None or integer is None or continuous is None) and vars_list is not None:
        counts = {"B": 0, "I": 0, "C": 0}
        for var in vars_list:
            vtype = var_type_name(var)
            if vtype.startswith("BIN") or vtype == "B":
                counts["B"] += 1
            elif vtype.startswith("INT") or vtype == "I":
                counts["I"] += 1
            elif vtype.startswith("CONT") or vtype == "C":
                counts["C"] += 1
        binary = counts["B"] if binary is None else binary
        integer = counts["I"] if integer is None else integer
        continuous = counts["C"] if continuous is None else continuous

    get_conss = getattr(model, "getConss", None)
    if constraints is None and callable(get_conss):
        try:
            constraints = len(list(get_conss()))
        except Exception:
            constraints = None

    if variables is None or constraints is None:
        return {}

    result: dict[str, Any] = {
        "variables": variables,
        "constraints": constraints,
    }
    if binary is not None:
        result["binary_variables"] = binary
    if integer is not None:
        result["integer_variables"] = integer
    if continuous is not None:
        result["continuous_variables"] = continuous

    name = getattr(model, "getProbName", None)
    if callable(name):
        try:
            result["model_name"] = str(name())
        except Exception:
            pass
    else:
        for attr in ("ModelName", "name"):
            value = getattr(model, attr, None)
            if isinstance(value, str):
                result["model_name"] = value
                break
    return result


def find_model_sizes(obj: Any, seen: set[int] | None = None) -> list[dict[str, Any]]:
    if seen is None:
        seen = set()
    obj_id = id(obj)
    if obj_id in seen:
        return []
    seen.add(obj_id)

    counted = count_model(obj)
    if counted:
        return [counted]

    found: list[dict[str, Any]] = []
    if isinstance(obj, dict):
        values = obj.values()
    elif isinstance(obj, (list, tuple, set)):
        values = obj
    else:
        return found

    for value in values:
        found.extend(find_model_sizes(value, seen))
    return found


def import_reference(script_path: Path) -> Any:
    module_name = f"_orclaw_ref_{abs(hash(str(script_path)))}"
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import {script_path}")
    module = importlib.util.module_from_spec(spec)
    old_path = list(sys.path)
    old_cwd = Path.cwd()
    try:
        sys.path.insert(0, str(script_path.parent))
        sys.path.insert(1, str(SOURCE_SCRIPTS))
        os.chdir(script_path.parent)
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = old_path
        os.chdir(old_cwd)
    return module


def call_build_model(module: Any, app_dir: Path, time_limit: float | None) -> Any:
    build_model = getattr(module, "build_model", None)
    if not callable(build_model):
        raise RuntimeError("solve_reference.py has no callable build_model")

    sig = inspect.signature(build_model)
    kwargs: dict[str, Any] = {}
    args: list[Any] = []
    for name, param in sig.parameters.items():
        if param.kind in (inspect.Parameter.VAR_KEYWORD, inspect.Parameter.VAR_POSITIONAL):
            continue
        lname = name.lower()
        if lname in {"env_dir", "envdir", "app_dir"}:
            kwargs[name] = app_dir
        elif lname == "data":
            load_data = getattr(module, "load_data", None)
            if not callable(load_data):
                raise RuntimeError("build_model expects data, but module has no load_data")
            kwargs[name] = load_data(app_dir)
        elif lname in {"time_limit", "timelimit"}:
            kwargs[name] = float(time_limit or 0.0)
        elif lname in {"mip_gap", "gap"}:
            kwargs[name] = 0.001
        elif lname == "quiet":
            kwargs[name] = True
        elif param.default is inspect._empty:
            args.append(app_dir)

    old_cwd = Path.cwd()
    try:
        os.chdir(Path(module.__file__).resolve().parent)
        return build_model(*args, **kwargs)
    finally:
        os.chdir(old_cwd)


def collect_one(script_path: Path, app_dir: Path, time_limit: float | None) -> dict[str, Any]:
    try:
        module = import_reference(script_path)
        built = call_build_model(module, app_dir, time_limit)
        sizes = find_model_sizes(built)
        if not sizes:
            return {"ok": False, "error": "build_model returned no countable model object"}
        sizes.sort(key=lambda item: (item.get("variables", 0), item.get("constraints", 0)), reverse=True)
        return {"ok": True, "build_model_size": sizes[0]}
    except Exception as exc:
        return {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(limit=6),
        }


def run_collect_subprocess(
    script_path: Path,
    app_dir: Path,
    time_limit: float | None,
    timeout: float,
) -> dict[str, Any]:
    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--collect-one",
        str(script_path),
        "--app-dir",
        str(app_dir),
    ]
    if time_limit is not None:
        cmd.extend(["--time-limit", str(time_limit)])
    try:
        proc = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"model build timed out after {timeout:g}s"}
    if proc.returncode != 0:
        return {"ok": False, "error": proc.stderr.strip() or proc.stdout.strip()}
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "error": f"collector returned non-json output: {proc.stdout[:500]}"}


def flatten_row(row: dict[str, Any]) -> dict[str, Any]:
    size = row.get("build_model_size") or row.get("metrics_model_size") or {}

    def blank_none(value: Any) -> Any:
        return "" if value is None else value

    return {
        "task": row["task"],
        "step": row["step"],
        "band": row.get("band") or "",
        "level": row.get("level") or "",
        "difficulty_total": row.get("difficulty_total") or "",
        "variables": size.get("variables", ""),
        "constraints": size.get("constraints", ""),
        "binary_variables": size.get("binary_variables", ""),
        "integer_variables": size.get("integer_variables", ""),
        "continuous_variables": size.get("continuous_variables", ""),
        "size_source": row.get("size_source", ""),
        "stored_runtime_seconds": blank_none(row.get("stored_runtime_seconds", "")),
        "time_limit_seconds": blank_none(row.get("time_limit_seconds", "")),
        "reference_objective": blank_none(row.get("reference_objective", "")),
        "best_bound": blank_none(row.get("best_bound", "")),
        "metrics_path": row.get("metrics_path", ""),
        "reference_script": row.get("reference_script", ""),
        "error": row.get("error", ""),
    }


def percentile(values: list[int], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    pos = (len(ordered) - 1) * pct
    lower = int(pos)
    upper = min(lower + 1, len(ordered) - 1)
    frac = pos - lower
    return ordered[lower] * (1.0 - frac) + ordered[upper] * frac


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_task: dict[str, dict[str, Any]] = {}
    for row in rows:
        flat = flatten_row(row)
        if flat["variables"] == "" or flat["constraints"] == "":
            continue
        task = flat["task"]
        current = by_task.setdefault(
            task,
            {
                "task": task,
                "band": flat["band"],
                "level": flat["level"],
                "difficulty_total": flat["difficulty_total"],
                "model_count": 0,
                "max_variables": 0,
                "max_constraints": 0,
                "sum_variables": 0,
                "sum_constraints": 0,
                "max_runtime_seconds": None,
                "max_time_limit_seconds": None,
            },
        )
        variables = int(flat["variables"])
        constraints = int(flat["constraints"])
        current["model_count"] += 1
        current["max_variables"] = max(current["max_variables"], variables)
        current["max_constraints"] = max(current["max_constraints"], constraints)
        current["sum_variables"] += variables
        current["sum_constraints"] += constraints
        for key in ("stored_runtime_seconds", "time_limit_seconds"):
            if flat[key] == "":
                continue
            target = "max_runtime_seconds" if key == "stored_runtime_seconds" else "max_time_limit_seconds"
            value = float(flat[key])
            current[target] = value if current[target] is None else max(current[target], value)

    bands: dict[str, dict[str, Any]] = {}
    for band in ("easy", "medium", "hard", "unknown"):
        members = [item for item in by_task.values() if (item.get("band") or "unknown") == band]
        var_values = [int(item["max_variables"]) for item in members]
        con_values = [int(item["max_constraints"]) for item in members]
        bands[band] = {
            "tasks_with_size": len(members),
            "variables": stats(var_values),
            "constraints": stats(con_values),
            "sum_variables_across_steps": stats([int(item["sum_variables"]) for item in members]),
            "sum_constraints_across_steps": stats([int(item["sum_constraints"]) for item in members]),
        }

    return {
        "task_rollups": sorted(by_task.values(), key=lambda item: item["task"]),
        "by_band": bands,
        "rows_with_size": sum(1 for row in rows if flatten_row(row)["variables"] != ""),
        "rows_total": len(rows),
    }


def stats(values: list[int]) -> dict[str, Any]:
    if not values:
        return {"min": None, "median": None, "mean": None, "p75": None, "max": None}
    return {
        "min": min(values),
        "median": statistics.median(values),
        "mean": round(statistics.mean(values), 2),
        "p75": round(percentile(values, 0.75) or 0, 2),
        "max": max(values),
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(flatten_row(rows[0]).keys()) if rows else [
        "task",
        "step",
        "band",
        "level",
        "difficulty_total",
        "variables",
        "constraints",
        "binary_variables",
        "integer_variables",
        "continuous_variables",
        "size_source",
        "stored_runtime_seconds",
        "time_limit_seconds",
        "reference_objective",
        "best_bound",
        "metrics_path",
        "reference_script",
        "error",
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(flatten_row(row))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Collect ORAgentBench reference model variable/constraint sizes without solving models."
    )
    parser.add_argument("--tasks-root", default=DEFAULT_TASKS_ROOT, type=Path)
    parser.add_argument("--difficulty-json", default=DEFAULT_DIFFICULTY_JSON, type=Path)
    parser.add_argument("--output-csv", default=ROOT / "analysis" / "reference_model_sizes.csv", type=Path)
    parser.add_argument("--summary-json", default=ROOT / "analysis" / "reference_model_size_summary.json", type=Path)
    parser.add_argument("--task", action="append", help="Only analyze the named task; may be repeated.")
    parser.add_argument("--build-timeout", default=30.0, type=float, help="Seconds allowed for each no-solve model build.")
    parser.add_argument("--existing-only", action="store_true", help="Only use existing reference_metrics.json data.")
    parser.add_argument("--collect-one", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--app-dir", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--time-limit", type=float, help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.collect_one:
        if args.app_dir is None:
            raise SystemExit("--app-dir is required with --collect-one")
        print(json.dumps(collect_one(args.collect_one, args.app_dir, args.time_limit), ensure_ascii=False))
        return

    difficulty = load_difficulty(args.difficulty_json)
    selected = set(args.task or [])
    rows: list[dict[str, Any]] = []

    for task_dir in immediate_task_dirs(args.tasks_root):
        task = task_dir.name
        if selected and task not in selected:
            continue
        task_diff = difficulty.get(task, {})
        scripts = reference_scripts(task_dir)
        if not scripts:
            rows.append(
                {
                    "task": task,
                    "step": "",
                    "band": task_diff.get("band", ""),
                    "level": task_diff.get("level", ""),
                    "difficulty_total": task_diff.get("total", ""),
                    "metrics_model_size": {},
                    "build_model_size": {},
                    "size_source": "",
                    "stored_runtime_seconds": None,
                    "time_limit_seconds": None,
                    "reference_objective": None,
                    "best_bound": None,
                    "metrics_path": "",
                    "reference_script": "",
                    "error": "no solution/solve_reference.py found",
                }
            )
            continue
        for step, script_path, app_dir in scripts:
            existing = collect_existing_metrics(task_dir, step)
            build = {"ok": False, "error": ""}
            if not args.existing_only:
                build = run_collect_subprocess(
                    script_path,
                    app_dir,
                    existing.get("time_limit_seconds"),
                    args.build_timeout,
                )
            build_size = build.get("build_model_size", {}) if build.get("ok") else {}
            metrics_size = existing.get("metrics_model_size") or {}
            rows.append(
                {
                    "task": task,
                    "step": step,
                    "band": task_diff.get("band", ""),
                    "level": task_diff.get("level", ""),
                    "difficulty_total": task_diff.get("total", ""),
                    "metrics_model_size": metrics_size,
                    "build_model_size": build_size,
                    "size_source": "build_model" if build_size else ("reference_metrics" if metrics_size else ""),
                    "stored_runtime_seconds": existing.get("stored_runtime_seconds"),
                    "time_limit_seconds": existing.get("time_limit_seconds"),
                    "reference_objective": existing.get("reference_objective"),
                    "best_bound": existing.get("best_bound"),
                    "metrics_path": existing.get("metrics_path", ""),
                    "reference_script": str(script_path.relative_to(ROOT)),
                    "error": "" if build_size or metrics_size else build.get("error", ""),
                }
            )

    summary = summarize(rows)
    args.summary_json.parent.mkdir(parents=True, exist_ok=True)
    args.summary_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_csv(args.output_csv, rows)

    print(f"wrote {args.output_csv}")
    print(f"wrote {args.summary_json}")
    print(f"reference rows with size: {summary['rows_with_size']} / {summary['rows_total']}")
    for band, data in summary["by_band"].items():
        print(
            f"{band:7s} tasks={data['tasks_with_size']:3d} "
            f"vars median={data['variables']['median']} max={data['variables']['max']} "
            f"cons median={data['constraints']['median']} max={data['constraints']['max']}"
        )


if __name__ == "__main__":
    main()
