#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import os
import re
import shutil
from pathlib import Path
from typing import Any

from harness_common import (
    as_float,
    clamp,
    find_numeric,
    parse_json_stdout,
    read_text,
    rel,
    run_process,
    write_json,
)


SOLVER_METADATA_PATTERNS = ("solve_result*.json", "solver_result*.json")


def solution_candidates(submissions_dir: Path) -> list[Path]:
    search_dirs = [submissions_dir]
    nested_submissions = submissions_dir / "submissions"
    if nested_submissions.is_dir():
        search_dirs.append(nested_submissions)

    suffixes: list[str] = []
    for template in sorted(submissions_dir.glob("solution_template.*")):
        suffixes.append(template.suffix)
    suffixes.extend([".csv", ".json"])

    seen_suffixes: set[str] = set()
    ordered: list[Path] = []
    for suffix in suffixes:
        if suffix in seen_suffixes:
            continue
        seen_suffixes.add(suffix)
        for search_dir in search_dirs:
            candidate = search_dir / f"solution{suffix}"
            if candidate.exists() and candidate not in ordered:
                ordered.append(candidate)

    for search_dir in search_dirs:
        for candidate in sorted(search_dir.glob("solution.*")):
            if candidate.name.startswith("solution_template."):
                continue
            if candidate not in ordered:
                ordered.append(candidate)
    return ordered


def extract_minimized_metric(evaluation: dict[str, Any]) -> dict[str, Any] | None:
    for key in ("objective", "score", "total_cost"):
        value = as_float(evaluation.get(key))
        if value is not None:
            return {
                "name": key,
                "value": value,
                "minimized_value": value,
                "direction": "minimize",
            }

    profit = as_float(evaluation.get("profit"))
    if profit is not None:
        return {
            "name": "profit",
            "value": profit,
            "minimized_value": -profit,
            "direction": "maximize",
        }

    return None


def solution_output_paths(submissions_dir: Path) -> list[Path]:
    outputs = []
    search_dirs = [submissions_dir]
    nested_submissions = submissions_dir / "submissions"
    if nested_submissions.is_dir():
        search_dirs.append(nested_submissions)

    for search_dir in search_dirs:
        for path in sorted(search_dir.glob("solution.*")):
            if path.name.startswith("solution_template."):
                continue
            if path not in outputs:
                outputs.append(path)
    return outputs


def ensure_controlled_solve_path_compat(task_workdir: Path) -> list[dict[str, str]]:
    submissions_dir = task_workdir / "submissions"
    records: list[dict[str, str]] = []

    def record(path: Path, status: str, target: str | None = None, detail: str | None = None) -> None:
        try:
            display_path = str(path.relative_to(task_workdir))
        except ValueError:
            display_path = rel(path, task_workdir)
        item = {"path": display_path, "status": status}
        if target is not None:
            item["target"] = target
        if detail is not None:
            item["detail"] = detail
        records.append(item)

    def add_data_link(path: Path, target: str) -> None:
        if path.exists() or path.is_symlink():
            record(path, "exists")
            return
        try:
            path.symlink_to(target, target_is_directory=True)
            record(path, "created_symlink", target)
        except OSError as exc:
            record(path, "failed", target, str(exc))

    add_data_link(submissions_dir / "data", "../data")

    nested_submissions = submissions_dir / "submissions"
    if nested_submissions.exists() or nested_submissions.is_symlink():
        record(nested_submissions, "exists")
    else:
        nested_submissions.mkdir(parents=True, exist_ok=True)
        record(nested_submissions, "created_directory")

    if nested_submissions.is_dir():
        add_data_link(nested_submissions / "data", "../../data")

    return records


def archive_generated_outputs(submissions_dir: Path, result_dir: Path) -> list[dict[str, str]]:
    archive_dir = result_dir / "agent_phase_outputs"
    archived: list[dict[str, str]] = []
    paths = solution_output_paths(submissions_dir)
    metadata_dirs = [submissions_dir]
    nested_submissions = submissions_dir / "submissions"
    if nested_submissions.is_dir():
        metadata_dirs.append(nested_submissions)
    for pattern in SOLVER_METADATA_PATTERNS:
        for metadata_dir in metadata_dirs:
            paths.extend(path for path in sorted(metadata_dir.glob(pattern)) if path not in paths)

    for path in paths:
        if not path.exists():
            continue
        archive_dir.mkdir(parents=True, exist_ok=True)
        destination = archive_dir / path.name
        counter = 1
        while destination.exists():
            destination = archive_dir / f"{path.stem}_{counter}{path.suffix}"
            counter += 1
        shutil.move(str(path), str(destination))
        archived.append({"from": rel(path, submissions_dir.parent), "to": rel(destination, result_dir)})
    return archived


def preferred_solution_suffix(submissions_dir: Path) -> str:
    templates = sorted(submissions_dir.glob("solution_template.*"))
    if templates:
        return templates[0].suffix
    return ".csv"


def load_solver_metadata_files(submissions_dir: Path) -> list[dict[str, Any]]:
    payloads: list[dict[str, Any]] = []
    search_dirs = [submissions_dir]
    nested_submissions = submissions_dir / "submissions"
    if nested_submissions.is_dir():
        search_dirs.append(nested_submissions)

    for pattern in SOLVER_METADATA_PATTERNS:
        for search_dir in search_dirs:
            for path in sorted(search_dir.glob(pattern)):
                try:
                    payload = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                if isinstance(payload, dict):
                    payloads.append(payload)
    return payloads


def parse_gap_from_text(text: str) -> float | None:
    number = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
    matches = re.findall(rf"\bgap\s*[=:]?\s*({number})\s*%", text, flags=re.IGNORECASE)
    if not matches:
        matches = re.findall(rf"\bSCIPGap\s*[=:]\s*({number})", text, flags=re.IGNORECASE)
        if matches:
            return as_float(matches[-1])
        return None
    percent = as_float(matches[-1])
    return None if percent is None else percent / 100.0


def extract_solver_metadata(
    stdout: str,
    stderr: str,
    json_payloads: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    payloads: list[dict[str, Any]] = []
    parsed_stdout = parse_json_stdout(stdout)
    if parsed_stdout is not None:
        payloads.append(parsed_stdout)
    if json_payloads:
        payloads.extend(json_payloads)

    gap = None
    objective = None
    bound = None
    status = None
    for payload in payloads:
        if status is None:
            for key in ("solver_status", "status", "gurobi_status", "model_status"):
                value = payload.get(key)
                if value is not None:
                    status = value
                    break
        if objective is None:
            objective = find_numeric(payload, ("objective", "obj", "obj_val", "ObjVal", "candidate_path_objective"))
        if bound is None:
            bound = find_numeric(payload, ("objective_bound", "best_bound", "bound", "ObjBound"))
        if gap is None:
            gap = find_numeric(payload, ("mip_gap", "SCIPGap", "gap", "relative_gap", "candidate_path_gap"))

    combined_text = f"{stdout}\n{stderr}"
    if gap is None:
        gap = parse_gap_from_text(combined_text)
    if gap is None and objective is not None and bound is not None:
        gap = abs(objective - bound) / max(abs(objective), 1e-9)

    return {
        "solver_status": status,
        "reported_objective": objective,
        "objective_bound": bound,
        "mip_gap": gap,
        "metadata_sources": len(payloads),
    }


def evaluate_solution_file(
    task: Any,
    task_workdir: Path,
    solution_path: Path,
    result_dir: Path,
    python_bin: Path,
    eval_timeout_seconds: int,
    prefix: str,
    repo_root: Path,
) -> dict[str, Any]:
    argv = [
        str(python_bin),
        str(task.eval_script),
        "--solution",
        str(solution_path),
        "--env-dir",
        str(task_workdir),
    ]
    eval_env = os.environ.copy()
    eval_env["PYTHONDONTWRITEBYTECODE"] = "1"
    process_result = run_process(argv, task_workdir, eval_timeout_seconds, env=eval_env)

    (result_dir / f"{prefix}_stdout.log").write_text(process_result["stdout"], encoding="utf-8")
    (result_dir / f"{prefix}_stderr.log").write_text(process_result["stderr"], encoding="utf-8")

    evaluation = parse_json_stdout(process_result["stdout"])
    if evaluation is None:
        evaluation = {
            "feasible": False,
            "errors": ["Evaluator did not emit parseable JSON."],
            "error_count": 1,
            "raw_stdout_path": f"{prefix}_stdout.log",
            "raw_stderr_path": f"{prefix}_stderr.log",
        }

    metric = extract_minimized_metric(evaluation)
    return {
        "status": "completed" if not process_result["timed_out"] else "timeout",
        "returncode": process_result["returncode"],
        "elapsed_seconds": process_result["elapsed_seconds"],
        "solution_path": rel(solution_path, task_workdir),
        "command": [str(python_bin), rel(task.eval_script, repo_root), "--solution", rel(solution_path, task_workdir), "--env-dir", "."],
        "evaluation": evaluation,
        "solved": bool(evaluation.get("feasible")),
        "metric": None if metric is None else metric["value"],
        "minimized_metric": metric,
    }


def run_evaluation(
    task: Any,
    task_workdir: Path,
    result_dir: Path,
    python_bin: Path,
    eval_timeout_seconds: int,
    repo_root: Path,
) -> dict[str, Any]:
    candidates = solution_candidates(task_workdir / "submissions")
    if not candidates:
        payload = {
            "feasible": False,
            "solved": False,
            "errors": ["No submissions/solution.csv or submissions/solution.json file was produced."],
            "error_count": 1,
        }
        write_json(result_dir / "evaluation.json", payload)
        return {
            "status": "missing_solution",
            "returncode": None,
            "solution_path": None,
            "evaluation": payload,
            "solved": False,
            "metric": None,
        }

    solution_path = candidates[0]
    evaluation_result = evaluate_solution_file(
        task,
        task_workdir,
        solution_path,
        result_dir,
        python_bin,
        eval_timeout_seconds,
        "eval",
        repo_root,
    )
    write_json(result_dir / "evaluation.json", evaluation_result["evaluation"])
    return evaluation_result


def run_controlled_solve(
    task_workdir: Path,
    result_dir: Path,
    python_bin: Path,
    solve_timeout_seconds: int,
) -> dict[str, Any]:
    submissions_dir = task_workdir / "submissions"
    solve_py = submissions_dir / "solve.py"
    archived = archive_generated_outputs(submissions_dir, result_dir)
    path_compat = ensure_controlled_solve_path_compat(task_workdir)
    if not solve_py.exists():
        return {
            "status": "missing_solve_py",
            "returncode": None,
            "elapsed_seconds": None,
            "archived_agent_phase_outputs": archived,
            "path_compatibility": path_compat,
            "solution_paths": [],
            "solver_metadata": {},
        }

    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env["ORCLAW_CONTROLLED_SOLVE"] = "1"
    env["ORCLAW_SOLVE_TIME_LIMIT_SECONDS"] = str(solve_timeout_seconds)
    env["ORCLAW_SCIP_GAP"] = "0.0005"
    env["ORCLAW_TASK_ROOT"] = str(task_workdir)
    env["ORCLAW_DATA_DIR"] = str(task_workdir / "data")
    env["ORCLAW_SUBMISSIONS_DIR"] = str(submissions_dir)
    env["ORCLAW_RESULT_DIR"] = str(result_dir)

    process_result = run_process(
        [str(python_bin), str(solve_py)],
        task_workdir,
        solve_timeout_seconds,
        env=env,
    )
    (result_dir / "controlled_solve_stdout.log").write_text(process_result["stdout"], encoding="utf-8")
    (result_dir / "controlled_solve_stderr.log").write_text(process_result["stderr"], encoding="utf-8")

    metadata = extract_solver_metadata(
        process_result["stdout"],
        process_result["stderr"],
        load_solver_metadata_files(submissions_dir),
    )
    solution_paths = [rel(path, task_workdir) for path in solution_output_paths(submissions_dir)]

    return {
        "status": process_result["status"],
        "returncode": process_result["returncode"],
        "elapsed_seconds": process_result["elapsed_seconds"],
        "timed_out": process_result["timed_out"],
        "timeout_seconds": solve_timeout_seconds,
        "command": [str(python_bin), "submissions/solve.py"],
        "environment_overrides": {
            "ORCLAW_CONTROLLED_SOLVE": "1",
            "ORCLAW_SOLVE_TIME_LIMIT_SECONDS": str(solve_timeout_seconds),
            "ORCLAW_SCIP_GAP": "0.0005",
            "ORCLAW_TASK_ROOT": str(task_workdir),
            "ORCLAW_DATA_DIR": str(task_workdir / "data"),
            "ORCLAW_SUBMISSIONS_DIR": str(submissions_dir),
            "ORCLAW_RESULT_DIR": str(result_dir),
        },
        "archived_agent_phase_outputs": archived,
        "path_compatibility": path_compat,
        "solution_paths": solution_paths,
        "solver_metadata": metadata,
    }


def reference_output_flag(script_text: str) -> str | None:
    if "--output" in script_text:
        return "--output"
    if "--write" in script_text:
        return "--write"
    if "--solution" in script_text:
        return "--solution"
    return None


def run_reference_solve(
    task: Any,
    task_workdir: Path,
    result_dir: Path,
    python_bin: Path,
    reference_timeout_seconds: int,
    eval_timeout_seconds: int,
    repo_root: Path,
) -> dict[str, Any]:
    reference_script = task.eval_script.parent / "solve_reference.py"
    if not reference_script.exists():
        return {"status": "missing_reference_solver", "solved": False}

    script_text = read_text(reference_script, max_chars=200_000)
    solution_path = result_dir / f"reference_solution{preferred_solution_suffix(task_workdir / 'submissions')}"
    argv = [str(python_bin), str(reference_script), "--env-dir", str(task_workdir)]
    if "--time-limit" in script_text:
        argv.extend(["--time-limit", str(reference_timeout_seconds)])
    if "--mip-gap" in script_text:
        argv.extend(["--mip-gap", "0.0005"])
    if "--quiet" in script_text:
        argv.append("--quiet")

    output_flag = reference_output_flag(script_text)
    if output_flag is not None:
        argv.extend([output_flag, str(solution_path)])

    process_timeout = reference_timeout_seconds if "--time-limit" not in script_text else reference_timeout_seconds + 30
    process_result = run_process(argv, task_workdir, process_timeout)
    (result_dir / "reference_stdout.log").write_text(process_result["stdout"], encoding="utf-8")
    (result_dir / "reference_stderr.log").write_text(process_result["stderr"], encoding="utf-8")

    stdout_payload = parse_json_stdout(process_result["stdout"])
    metadata = extract_solver_metadata(
        process_result["stdout"],
        process_result["stderr"],
        [stdout_payload] if stdout_payload is not None else [],
    )

    evaluation_result = None
    if solution_path.exists():
        evaluation_result = evaluate_solution_file(
            task,
            task_workdir,
            solution_path,
            result_dir,
            python_bin,
            eval_timeout_seconds,
            "reference_eval",
            repo_root,
        )
        write_json(result_dir / "reference_evaluation.json", evaluation_result["evaluation"])

    result = {
        "status": process_result["status"],
        "returncode": process_result["returncode"],
        "elapsed_seconds": process_result["elapsed_seconds"],
        "timed_out": process_result["timed_out"],
        "timeout_seconds": reference_timeout_seconds,
        "process_timeout_seconds": process_timeout,
        "command": [rel(Path(arg), repo_root) if arg.startswith(str(repo_root)) else arg for arg in argv],
        "solution_path": rel(solution_path, task_workdir) if solution_path.exists() else None,
        "solver_metadata": metadata,
        "stdout_json": stdout_payload,
        "evaluation": None if evaluation_result is None else evaluation_result["evaluation"],
        "solved": False if evaluation_result is None else evaluation_result["solved"],
        "metric": None if evaluation_result is None else evaluation_result["metric"],
        "minimized_metric": None if evaluation_result is None else evaluation_result["minimized_metric"],
    }
    write_json(result_dir / "reference_run.json", result)
    return result


def compute_score(
    evaluation_result: dict[str, Any],
    controlled_solve_result: dict[str, Any] | None,
    reference_result: dict[str, Any] | None,
) -> dict[str, Any]:
    if not evaluation_result.get("solved"):
        return {
            "score": 0.0,
            "score_status": "infeasible",
            "score_components": {
                "quality_factor": 0.0,
                "speed_factor": 0.0,
                "gap_factor": 0.0,
            },
        }

    candidate_metric = evaluation_result.get("minimized_metric")
    reference_metric = None if reference_result is None else reference_result.get("minimized_metric")
    if candidate_metric is None or reference_metric is None:
        return {
            "score": None,
            "score_status": "missing_reference_metric",
            "candidate_metric": candidate_metric,
            "reference_metric": reference_metric,
        }

    candidate_value = as_float(candidate_metric.get("minimized_value"))
    reference_value = as_float(reference_metric.get("minimized_value"))
    if candidate_value is None or reference_value is None:
        return {
            "score": None,
            "score_status": "missing_numeric_metric",
            "candidate_metric": candidate_metric,
            "reference_metric": reference_metric,
        }

    rel_obj_gap = (candidate_value - reference_value) / max(abs(reference_value), 1.0)
    if rel_obj_gap <= 0:
        quality_factor = 1.0 + min(0.40, -8.0 * rel_obj_gap)
    else:
        quality_factor = max(0.02, math.exp(-20.0 * rel_obj_gap))

    candidate_time = as_float((controlled_solve_result or {}).get("elapsed_seconds"))
    reference_time = as_float((reference_result or {}).get("elapsed_seconds"))
    if candidate_time is not None and reference_time is not None and candidate_time > 0 and reference_time > 0:
        speed_ratio = clamp(reference_time / candidate_time, 0.25, 4.0)
        speed_factor = speed_ratio**0.20
    else:
        speed_ratio = None
        speed_factor = 1.0

    candidate_gap = as_float(((controlled_solve_result or {}).get("solver_metadata") or {}).get("mip_gap"))
    reference_gap = as_float(((reference_result or {}).get("solver_metadata") or {}).get("mip_gap"))
    if candidate_gap is not None and reference_gap is not None:
        gap_ratio = clamp((reference_gap + 5e-4) / (candidate_gap + 5e-4), 0.10, 10.0)
        gap_factor = gap_ratio**0.10
    elif candidate_gap is None and reference_gap is not None:
        gap_ratio = None
        gap_factor = 0.92
    else:
        gap_ratio = None
        gap_factor = 1.0

    score = 100.0 * quality_factor * speed_factor * gap_factor
    return {
        "score": round(score, 3),
        "score_status": "scored",
        "candidate_metric": candidate_metric,
        "reference_metric": reference_metric,
        "relative_objective_gap": rel_obj_gap,
        "candidate_runtime_seconds": candidate_time,
        "reference_runtime_seconds": reference_time,
        "candidate_mip_gap": candidate_gap,
        "reference_mip_gap": reference_gap,
        "score_components": {
            "quality_factor": round(quality_factor, 6),
            "speed_factor": round(speed_factor, 6),
            "gap_factor": round(gap_factor, 6),
            "speed_ratio": None if speed_ratio is None else round(speed_ratio, 6),
            "gap_ratio": None if gap_ratio is None else round(gap_ratio, 6),
        },
        "score_formula": (
            "100 * quality_factor * speed_factor * gap_factor; lower minimized metric is better; "
            "quality uses exp(-20 * relative_gap) when worse than reference and up to +40% bonus when better"
        ),
    }
