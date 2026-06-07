#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import json
import math
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


BENCH_ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = BENCH_ROOT / "source"
SOURCE_SCRIPTS_DIR = SOURCE_ROOT / "scripts"
REFERENCE_METRICS_FILENAME = "reference_metrics.json"


def subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    additions = [str(BENCH_ROOT.parent), str(SOURCE_SCRIPTS_DIR)]
    env["PYTHONPATH"] = os.pathsep.join(additions + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
    return env


def discover_tasks(requested: list[str] | None) -> list[str]:
    env_root = SOURCE_ROOT / "agent_envs"
    eval_root = SOURCE_ROOT / "evals"
    tasks = [
        path.name
        for path in sorted(env_root.iterdir())
        if path.is_dir()
        and (path / "AGENT_BRIEF.md").exists()
        and (eval_root / path.name / "scripts" / "solve_reference.py").exists()
        and (eval_root / path.name / "scripts" / "evaluate_solution.py").exists()
    ]
    if not requested:
        return tasks
    missing = sorted(set(requested) - set(tasks))
    if missing:
        raise SystemExit(f"Unknown task(s): {', '.join(missing)}")
    return [task for task in requested if task in tasks]


def solution_suffix(env_dir: Path) -> str:
    if (env_dir / "submissions" / "solution_template.json").exists():
        return ".json"
    return ".csv"


def supports_flag(script_text: str, flag: str) -> bool:
    return flag in script_text


def build_reference_command(
    python_executable: str,
    script_path: Path,
    env_dir: Path,
    output_path: Path,
    time_limit: float,
    mip_gap: float,
) -> list[str]:
    text = script_path.read_text(encoding="utf-8")
    command = [python_executable, str(script_path), "--env-dir", str(env_dir)]
    if supports_flag(text, "--time-limit"):
        command.extend(["--time-limit", str(time_limit)])
    if supports_flag(text, "--mip-gap"):
        command.extend(["--mip-gap", str(mip_gap)])
    if supports_flag(text, "--quiet"):
        command.append("--quiet")
    if supports_flag(text, "--output"):
        command.extend(["--output", str(output_path)])
    elif supports_flag(text, "--write"):
        command.extend(["--write", str(output_path)])
    elif supports_flag(text, "--solution"):
        command.extend(["--solution", str(output_path)])
    return command


def extract_json(stdout: str) -> Any:
    decoder = json.JSONDecoder()
    stripped = stdout.strip()
    for index, char in enumerate(stripped):
        if char not in "[{":
            continue
        try:
            value, end = decoder.raw_decode(stripped[index:])
        except json.JSONDecodeError:
            continue
        if stripped[index + end :].strip():
            continue
        return value
    try:
        return ast.literal_eval(stripped)
    except (SyntaxError, ValueError):
        pass
    raise ValueError("reference solver stdout did not end with a JSON payload")


def numeric(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def comparable_objective(evaluation: dict[str, Any]) -> tuple[float, str, str]:
    profit = numeric(evaluation.get("profit"))
    if profit is not None:
        return profit, "profit", "maximize"
    for key in ("objective", "score", "total_cost"):
        value = numeric(evaluation.get(key))
        if value is not None:
            return value, key, "minimize"
    raise ValueError("evaluator did not report objective, score, total_cost, or profit")


def walk_values(payload: Any):
    if isinstance(payload, dict):
        for key, value in payload.items():
            yield key, value
            yield from walk_values(value)
    elif isinstance(payload, list):
        for item in payload:
            yield from walk_values(item)


def extract_bound(payload: Any) -> tuple[float, str]:
    preferred_keys = (
        "best_bound",
        "bound",
        "objective_bound",
        "ObjBound",
        "candidate_path_bound",
        "dual_bound",
    )
    for preferred in preferred_keys:
        for key, value in walk_values(payload):
            if key == preferred:
                number = numeric(value)
                if number is not None:
                    return number, key
    raise ValueError("reference solver JSON did not contain a numeric best bound")


def run_evaluator(python_executable: str, evaluator_path: Path, solution_path: Path, env_dir: Path) -> dict[str, Any]:
    command = [
        python_executable,
        str(evaluator_path),
        "--solution",
        str(solution_path),
        "--env-dir",
        str(env_dir),
    ]
    completed = subprocess.run(
        command,
        cwd=evaluator_path.parent,
        env=subprocess_env(),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    return extract_json(completed.stdout)


def scrub_generated_paths(payload: Any, output_path: Path) -> Any:
    if isinstance(payload, dict):
        return {key: scrub_generated_paths(value, output_path) for key, value in payload.items()}
    if isinstance(payload, list):
        return [scrub_generated_paths(item, output_path) for item in payload]
    if isinstance(payload, str) and payload == str(output_path):
        return f"reference_solutions/{output_path.name}"
    return payload


def checked_run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        command,
        cwd=cwd,
        env=subprocess_env(),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "Command failed with exit code "
            f"{completed.returncode}: {' '.join(command)}\n"
            f"stdout:\n{completed.stdout}\n"
            f"stderr:\n{completed.stderr}"
        )
    return completed


def generate_for_task(task_name: str, args: argparse.Namespace) -> dict[str, Any]:
    env_dir = SOURCE_ROOT / "agent_envs" / task_name
    eval_dir = SOURCE_ROOT / "evals" / task_name
    script_path = eval_dir / "scripts" / "solve_reference.py"
    evaluator_path = eval_dir / "scripts" / "evaluate_solution.py"
    output_path = args.output_root / f"{task_name}_reference_solution{solution_suffix(env_dir)}"
    command = build_reference_command(
        args.python,
        script_path,
        env_dir,
        output_path,
        args.time_limit,
        args.mip_gap,
    )
    completed = checked_run(command, script_path.parent)
    solver_payload = scrub_generated_paths(extract_json(completed.stdout), output_path)
    evaluation = run_evaluator(args.python, evaluator_path, output_path, env_dir)
    if not evaluation.get("feasible"):
        raise RuntimeError(f"reference solution for {task_name} failed evaluation: {evaluation}")
    reference_objective, objective_source, objective_sense = comparable_objective(evaluation)
    try:
        best_bound, bound_source = extract_bound(solver_payload)
    except ValueError:
        best_bound, bound_source = None, None
    bound_sense = "upper" if objective_sense == "maximize" else "lower"
    quality_formula = (
        "clip(1 + (O - R) / (B - R), 0, 2) if B exists and B - R >= max(abs(R), 1e-8) * mip_gap; otherwise let d=(O - R)/(max(abs(R), 1e-8)*mip_gap), quality=clip(2+d if d>=-1 else 1.5+0.5*d, 0, 2); if no R, quality = 2"
        if objective_sense == "maximize"
        else "clip(1 + (R - O) / (R - B), 0, 2) if B exists and R - B >= max(abs(R), 1e-8) * mip_gap; otherwise let d=(R - O)/(max(abs(R), 1e-8)*mip_gap), quality=clip(2+d if d>=-1 else 1.5+0.5*d, 0, 2); if no R, quality = 2"
    )
    metrics = {
        "task_name": task_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "objective_sense": objective_sense,
        "bound_sense": bound_sense,
        "quality_formula": quality_formula,
        "reference_objective": reference_objective,
        "reference_objective_source": objective_source,
        "best_bound": best_bound,
        "best_bound_source": bound_source,
        "time_limit_seconds": args.time_limit,
        "mip_gap": args.mip_gap,
        "solution_path": f"reference_solutions/{output_path.name}",
        "solver_summary": solver_payload,
        "evaluation_summary": {
            key: evaluation.get(key)
            for key in ("feasible", "objective", "score", "total_cost", "profit", "error_count")
            if key in evaluation
        },
    }
    destination = eval_dir / REFERENCE_METRICS_FILENAME
    destination.write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return metrics


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate hidden reference objective/bound metrics for ORAgentBench tasks.")
    parser.add_argument("--tasks", nargs="*", default=None)
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--output-root", type=Path, default=Path("/private/tmp/oragentbench_reference_solutions"))
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--continue-on-error", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    args.output_root.mkdir(parents=True, exist_ok=True)
    failures = []
    for task_name in discover_tasks(args.tasks):
        try:
            metrics = generate_for_task(task_name, args)
        except Exception as exc:
            if not args.continue_on_error:
                raise
            failures.append({"task_name": task_name, "error": str(exc)})
            print(json.dumps({"task_name": task_name, "error": str(exc)}, sort_keys=True), file=sys.stderr)
            continue
        print(
            json.dumps(
                {
                    "task_name": task_name,
                    "reference_objective": metrics["reference_objective"],
                    "best_bound": metrics["best_bound"],
                    "reference_objective_source": metrics["reference_objective_source"],
                },
                sort_keys=True,
            )
        )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
