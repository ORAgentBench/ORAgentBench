#!/usr/bin/env python3
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import shutil
import stat
from pathlib import Path


BENCH_ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = BENCH_ROOT / "source"
SOURCE_SCRIPTS_DIR = SOURCE_ROOT / "scripts"
DEFAULT_OUTPUT_DIR = BENCH_ROOT / "harbor_tasks"
DEFAULT_BASE_IMAGE = "oragentbench-base:py311-scip"
DEFAULT_AGENT_TIMEOUT_SECONDS = 45 * 60
DEFAULT_VERIFIER_TIMEOUT_SECONDS = 6 * 60
HARBOR_EXCLUDED_DATA_DIRS = {"source"}
REFERENCE_METRICS_FILENAME = "reference_metrics.json"
MULTI_STEP_CONFIG_FILENAME = "multi_step.json"
AGENT_ARTIFACTS = ["/app/submissions"]


def toml_string(value: str) -> str:
    return json.dumps(value)


def discover_tasks(requested: list[str] | None) -> list[str]:
    env_root = SOURCE_ROOT / "agent_envs"
    eval_root = SOURCE_ROOT / "evals"
    tasks: list[str] = []
    for env_dir in sorted(env_root.iterdir() if env_root.exists() else []):
        if not env_dir.is_dir():
            continue
        if not (env_dir / "AGENT_BRIEF.md").exists():
            continue
        if not (eval_root / env_dir.name / "scripts" / "evaluate_solution.py").exists():
            continue
        tasks.append(env_dir.name)

    if not requested:
        return tasks

    missing = sorted(set(requested) - set(tasks))
    if missing:
        available = ", ".join(tasks)
        raise SystemExit(f"Unknown task(s): {', '.join(missing)}\nAvailable tasks: {available}")
    return [name for name in requested if name in tasks]


def ignore_harbor_app_files(src: str, names: list[str]) -> set[str]:
    source_path = Path(src)
    ignored = {
        name
        for name in names
        if name in {"__pycache__", ".DS_Store", "result"} or fnmatch.fnmatch(name, "*.pyc")
    }
    if source_path.name == "data":
        ignored.update(name for name in names if name in HARBOR_EXCLUDED_DATA_DIRS)
    return ignored


def ignore_harbor_skill_files(src: str, names: list[str]) -> set[str]:
    ignored = ignore_harbor_app_files(src, names)
    ignored.update(name for name in names if name == "README.md")
    return ignored


def scrub_harbor_source_references(text: str) -> str:
    text = re.sub(
        r"\n?`data/source/[^`]+`\n\n(?:- .+\n)+",
        "\n",
        text,
    )
    lines = [
        line
        for line in text.splitlines()
        if "data/source/" not in line and "/app/data/source/" not in line
    ]
    return "\n".join(lines).rstrip() + "\n"


def copy_public_env(task_name: str, task_dir: Path) -> None:
    source = SOURCE_ROOT / "agent_envs" / task_name
    destination = task_dir / "environment" / "app"
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(
        source,
        destination,
        ignore=ignore_harbor_app_files,
    )
    for markdown_path in (destination / "AGENT_BRIEF.md", destination / "PROBLEM_STATEMENT.md"):
        if markdown_path.exists():
            markdown_path.write_text(
                scrub_harbor_source_references(markdown_path.read_text(encoding="utf-8")),
                encoding="utf-8",
            )

    submissions_dir = destination / "submissions"
    submissions_dir.mkdir(parents=True, exist_ok=True)
    for path in submissions_dir.iterdir():
        if path.name.startswith("solution_template."):
            continue
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()


def write_executable(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def write_instruction(task_name: str, task_dir: Path) -> None:
    instruction = """You are solving an operations-research benchmark task inside a sandbox.

Work only inside `/app`. Do not use the internet, hidden evaluator files, reference models, package registries, or remote data.

Required workflow:
1. Read `/app/PROBLEM_STATEMENT.md`, and every file under `/app/data/`.
2. Write a complete mathematical model to `/app/submissions/model.md` before finalizing code.
3. Implement the solver in `/app/submissions/solve.py` using PySCIPOpt.
4. Use SCIP relative gap `0.0005`. If `ORCLAW_SOLVE_TIME_LIMIT_SECONDS` is set, use a time limit no larger than that value. Preserve solution values with precision up to `1e-8` after the decimal point.
5. Make `/app/submissions/solve.py` solve from scratch when run as `python /app/submissions/solve.py`.
6. Write the required solution file under `/app/submissions/` using the task schema.
7. Write `/app/submissions/solve_log.md` with commands, solver status, objective or score if available, and validation checks.

Note:
You may improve the modeling and solving strategy based on preliminary results, but each individual solve attempt is limited to 5 minutes. The whole workflow is also time-limited, so do not perform unlimited full solve-and-iterate cycles.

Before running expensive solves, reason about the problem structure and choose an efficient approach. You may:
1. Use stronger mathematical formulations and more sophisticated modeling strategies tailored to the structure, special properties, and scale of the given problem instance.
2. Solve directly with SCIP when the model is tractable.
3. Design effective heuristic, local-search, repair, or rounding methods when exact optimization is too slow.
4. Combine heuristics with SCIP, for example by generating an initial feasible solution, fixing or relaxing selected variables, using warm starts if supported, or solving restricted subproblems.
5. Run short diagnostic solves to estimate difficulty, then refine the model or solution method.

Do not default to a naive formulation. Before coding, explicitly analyze whether the problem is better represented as an assignment model, network flow model, set partitioning model, time-indexed model, interval/order-based scheduling model, routing model, or decomposition-based model and so on. Choose the formulation that is likely to give the strongest relaxation and fastest solution for the given instance size. Use preprocessing, dominance filtering, bound tightening, valid inequalities, symmetry breaking, and heuristic warm starts whenever applicable.

Use the limited iteration budget wisely:
- First ensure feasibility and correct output schema.
- Then improve objective quality.
- Prefer targeted refinements over repeated full solves.
- Stop iterating when additional improvements are unlikely within the remaining time.
- Record every meaningful solve attempt and validation result in `/app/submissions/solve_log.md`.

The final submission should prioritize correctness, feasibility, and robust execution from scratch under the time limit.
"""
    task_dir.joinpath("instruction.md").write_text(instruction, encoding="utf-8")


def task_description(task_name: str) -> str:
    statement_path = SOURCE_ROOT / "agent_envs" / task_name / "PROBLEM_STATEMENT.md"
    if not statement_path.exists():
        return f"Operations-research optimization task {task_name}."
    for line in statement_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip(" #")
        if stripped:
            return stripped[:180]
    return f"Operations-research optimization task {task_name}."


def task_solve_time_limit_seconds(task_name: str) -> int:
    metrics_path = SOURCE_ROOT / "evals" / task_name / REFERENCE_METRICS_FILENAME
    if metrics_path.exists():
        try:
            metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
            value = float(metrics.get("time_limit_seconds", 300))
            if value > 0:
                return int(round(value))
        except (OSError, TypeError, ValueError, json.JSONDecodeError):
            pass
    return 300


def multi_step_config(task_name: str) -> dict | None:
    config_path = SOURCE_ROOT / "evals" / task_name / MULTI_STEP_CONFIG_FILENAME
    if not config_path.exists():
        return None
    return json.loads(config_path.read_text(encoding="utf-8"))


def multi_step_solution_artifacts(config: dict) -> list[str]:
    artifacts: list[str] = []
    for step in config.get("steps", []):
        name = str(step.get("name", ""))
        if name == "initial_plan":
            artifacts.append("submissions/initial_plan.csv")
            continue
        match = re.search(r"(step\d+)", name)
        if match:
            artifacts.append(f"submissions/{match.group(1)}_replan.csv")
            continue
        match = re.search(r"(week\d+)", name)
        if match:
            artifacts.append(f"submissions/{match.group(1)}_replan.csv")
    return artifacts or ["submissions/solution.csv"]


def multi_step_state_artifact(task_name: str) -> str:
    data_dir = SOURCE_ROOT / "agent_envs" / task_name / "data"
    for filename in ("current_wave.json", "current_week.json", "current_step.json"):
        if (data_dir / filename).exists():
            return f"/app/data/{filename}"
    return "/app/data/current_week.json"


def write_task_toml(task_name: str, task_dir: Path, args: argparse.Namespace) -> None:
    solve_time_limit_seconds = task_solve_time_limit_seconds(task_name)
    text = f"""schema_version = "1.1"
artifacts = {json.dumps(AGENT_ARTIFACTS)}

[task]
name = "oragentbench/{task_name}"
description = {toml_string(task_description(task_name))}
keywords = ["operations-research", "optimization", "pyscipopt", "scip", "benchmark"]

[metadata]
benchmark = "ORAgentBench"
source_public_env = "source/agent_envs/{task_name}"
source_hidden_eval = "source/evals/{task_name}/scripts/evaluate_solution.py"
base_image = {toml_string(args.base_image)}
requires_gurobi = false
solution_artifacts = ["submissions/model.md", "submissions/solve.py", "submissions/solve_log.md", "submissions/solution.csv or submissions/solution.json"]

[agent]
timeout_sec = {float(args.agent_timeout_seconds):.1f}

[verifier]
timeout_sec = {float(args.verifier_timeout_seconds):.1f}
user = "root"

[solution]
env = {{ ORCLAW_SOLVE_TIME_LIMIT_SECONDS = "{solve_time_limit_seconds}", ORCLAW_SCIP_GAP = "0.0005" }}

[environment]
skills_dir = "/skills"
build_timeout_sec = 600.0
os = "linux"
cpus = 4
memory_mb = 8192
storage_mb = 20480
gpus = 0
allow_internet = true
"""
    task_dir.joinpath("task.toml").write_text(text, encoding="utf-8")


def write_multi_step_task_toml(task_name: str, task_dir: Path, args: argparse.Namespace, config: dict) -> None:
    solution_artifacts = multi_step_solution_artifacts(config)
    step_artifacts = [
        "/app/state",
        multi_step_state_artifact(task_name),
        "/app/EVENT_NOTICE.md",
    ]
    lines = [
        'schema_version = "1.1"',
        f"artifacts = {json.dumps(AGENT_ARTIFACTS)}",
        f'multi_step_reward_strategy = {toml_string(config.get("reward_strategy", "mean"))}',
        "",
        "[task]",
        f'name = "oragentbench/{task_name}"',
        f"description = {toml_string(task_description(task_name))}",
        'keywords = ["operations-research", "optimization", "pyscipopt", "scip", "multi-step", "dynamic-replanning"]',
        "",
        "[metadata]",
        'benchmark = "ORAgentBench"',
        f'source_public_env = "source/agent_envs/{task_name}"',
        f'source_hidden_eval = "source/evals/{task_name}/scripts/evaluate_solution.py"',
        f"base_image = {toml_string(args.base_image)}",
        "requires_gurobi = false",
        f"solution_artifacts = {toml_string(solution_artifacts)}",
        "",
        "[environment]",
        'skills_dir = "/skills"',
        "build_timeout_sec = 600.0",
        'os = "linux"',
        "cpus = 4",
        "memory_mb = 8192",
        "storage_mb = 20480",
        "gpus = 0",
        "allow_internet = true",
        'workdir = "/app"',
        "",
        "[solution]",
        'env = { ORCLAW_SOLVE_TIME_LIMIT_SECONDS = "300", ORCLAW_SCIP_GAP = "0.0005" }',
        "",
    ]
    for step in config.get("steps", []):
        lines.extend(
            [
                "[[steps]]",
                f'name = {toml_string(step["name"])}',
                f"artifacts = {json.dumps(step_artifacts)}",
            ]
        )
        if "min_reward" in step:
            lines.append(f'min_reward = {float(step["min_reward"]):.6g}')
        lines.extend(
            [
                "[steps.agent]",
                f'timeout_sec = {float(step.get("agent_timeout_sec", args.agent_timeout_seconds)):.1f}',
                "[steps.verifier]",
                f'timeout_sec = {float(step.get("verifier_timeout_sec", args.verifier_timeout_seconds)):.1f}',
                "",
            ]
        )
    task_dir.joinpath("task.toml").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def write_dockerfile(task_dir: Path, args: argparse.Namespace) -> None:
    task_name = task_dir.name
    solve_time_limit_seconds = task_solve_time_limit_seconds(task_name)
    skills_dir = task_dir.joinpath("environment", "skills")
    source_skills_dir = BENCH_ROOT / "skills"
    if skills_dir.exists():
        shutil.rmtree(skills_dir)
    if source_skills_dir.exists():
        shutil.copytree(source_skills_dir, skills_dir, ignore=ignore_harbor_skill_files)
    else:
        skills_dir.mkdir(parents=True, exist_ok=True)
    text = f"""FROM {args.base_image}

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV ORCLAW_SOLVE_TIME_LIMIT_SECONDS={solve_time_limit_seconds}
ENV ORCLAW_SCIP_GAP=0.0005

WORKDIR /app
COPY app/ /app/
COPY skills/ /skills/
RUN mkdir -p /app/submissions /logs/verifier /logs/agent
"""
    task_dir.joinpath("environment", "Dockerfile").write_text(text, encoding="utf-8")


def make_harbor_portable_python_script(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    text = re.sub(
        r"from ORAgentBench\.source\.evals\.[A-Za-z0-9_]+\.scripts\.evaluate_solution import",
        "from evaluate_solution import",
        text,
    )
    text = text.replace(
        'sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))',
        '_THIS_FILE = Path(__file__).resolve()\n'
        'if len(_THIS_FILE.parents) > 3:\n'
        '    sys.path.insert(0, str(_THIS_FILE.parents[3] / "scripts"))',
    )
    text = text.replace(
        'REPO_ROOT = Path(__file__).resolve().parents[3]\n'
        'DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME',
        '_THIS_FILE = Path(__file__).resolve()\n'
        'if len(_THIS_FILE.parents) > 3:\n'
        '    REPO_ROOT = _THIS_FILE.parents[3]\n'
        '    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME\n'
        'else:\n'
        '    REPO_ROOT = Path("/")\n'
        '    DEFAULT_ENV_DIR = Path("/app")',
    )
    path.write_text(text, encoding="utf-8")


def write_tests(task_name: str, task_dir: Path) -> None:
    tests_dir = task_dir / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SOURCE_ROOT / "evals" / task_name / "scripts" / "evaluate_solution.py", tests_dir / "evaluate_solution.py")
    make_harbor_portable_python_script(tests_dir / "evaluate_solution.py")
    shutil.copy2(SOURCE_SCRIPTS_DIR / "scip_compat.py", tests_dir / "scip_compat.py")
    reference_metrics = SOURCE_ROOT / "evals" / task_name / REFERENCE_METRICS_FILENAME
    if reference_metrics.exists():
        shutil.copy2(reference_metrics, tests_dir / REFERENCE_METRICS_FILENAME)
    test_sh = """#!/usr/bin/env bash
set -uo pipefail

mkdir -p /logs/verifier
solution=""
for candidate in /app/submissions/solution.csv /app/submissions/solution.json /app/submissions/submissions/solution.csv /app/submissions/submissions/solution.json; do
  if [[ -f "${candidate}" ]]; then
    solution="${candidate}"
    break
  fi
done

if [[ -z "${solution}" ]]; then
  printf '{"feasible": false, "errors": ["No solution file found."], "error_count": 1}\\n' > /logs/verifier/evaluation.json
  printf '0\\n' > /logs/verifier/reward.txt
  printf '{"feasibility": 0.0, "quality": 0.0}\\n' > /logs/verifier/reward.json
  printf '{"feasibility": 0.0, "quality": 0.0, "quality_status": "missing_solution"}\\n' > /logs/verifier/reward_details.json
  exit 0
fi

python /tests/evaluate_solution.py --solution "${solution}" --env-dir /app \
  > /logs/verifier/evaluation.json \
  2> /logs/verifier/test-stderr.txt
status=$?

python - <<'PY'
import json
import math
import re
from pathlib import Path

evaluation_path = Path("/logs/verifier/evaluation.json")
try:
    payload = json.loads(evaluation_path.read_text())
except Exception as exc:
    payload = {"feasible": False, "errors": [f"Could not parse evaluator JSON: {exc}"], "error_count": 1}
    evaluation_path.write_text(json.dumps(payload, indent=2) + "\\n")

NUMERIC_TOLERANCE = 1e-5
NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])[-+]?(?:\\d+\\.\\d*|\\.\\d+|\\d+)(?:[eE][-+]?\\d+)?(?![A-Za-z0-9_])")

def tolerance_numbers(text):
    values = []
    for match in NUMBER_RE.finditer(text):
        try:
            number = float(match.group(0))
        except ValueError:
            continue
        if math.isfinite(number):
            values.append(number)
    return values

def tolerance_delta(error):
    low = error.lower()
    values = tolerance_numbers(error)
    if len(values) >= 2:
        comparison_phrases = (
            "does not match",
            "mismatch",
            "must equal",
            "balance failed",
            "balance fails",
            "failed",
            "below reserve",
            "below target",
            "below required",
            "below minimum",
            "below min",
            "below safety",
            "above reserve",
            "above target",
            "above maximum",
            "above max",
            "exceeds",
            "exceeded",
            "earlier than",
            "less than",
            "greater than",
            "violated",
        )
        if any(phrase in low for phrase in comparison_phrases) or "<" in error or ">" in error:
            return abs(values[-1] - values[-2])
    if len(values) == 1 and " by " in f" {low} ":
        return abs(values[0])
    return None

def apply_numeric_tolerance(payload):
    errors = payload.get("errors")
    if not isinstance(errors, list):
        return payload
    kept = []
    filtered = []
    max_delta = 0.0
    for error in errors:
        if not isinstance(error, str):
            kept.append(error)
            continue
        delta = tolerance_delta(error)
        if delta is not None and delta <= NUMERIC_TOLERANCE:
            filtered.append(error)
            max_delta = max(max_delta, delta)
        else:
            kept.append(error)
    if not filtered:
        return payload
    payload = dict(payload)
    previous_errors = list(errors)
    payload["errors"] = kept
    payload["error_count"] = len(kept)
    payload["feasible"] = len(kept) == 0
    payload["errors_before_tolerance_filter"] = previous_errors
    payload["tolerance_filtered_errors"] = filtered
    payload["tolerance_filter"] = {
        "applied": True,
        "tolerance": NUMERIC_TOLERANCE,
        "max_delta": max_delta,
    }
    return payload

payload = apply_numeric_tolerance(payload)
evaluation_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\\n")


def numeric(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None

def comparable_objective(data, objective_sense):
    if objective_sense == "maximize":
        for key in ("profit", "objective", "score"):
            value = numeric(data.get(key))
            if value is not None:
                return value, key
        return None, None
    for key in ("objective", "score", "total_cost"):
        value = numeric(data.get(key))
        if value is not None:
            return value, key
    return None, None

def fallback_gap_scale(reference_objective, mip_gap):
    gap = numeric(mip_gap)
    if gap is None or gap <= 0:
        gap = 0.0005
    return max(abs(reference_objective), 1e-8), gap

def directional_improvement(candidate_objective, reference_objective, objective_sense):
    if objective_sense == "maximize":
        return candidate_objective - reference_objective
    return reference_objective - candidate_objective

def clip_quality(value):
    return min(2.0, max(0.0, value))

reference_path = Path("/tests/reference_metrics.json")
reference = {}
if reference_path.exists():
    try:
        reference = json.loads(reference_path.read_text())
    except Exception as exc:
        reference = {"reference_error": f"Could not parse reference metrics: {exc}"}

feasibility = 1.0 if payload.get("feasible") else 0.0
quality = 0.0
quality_status = "infeasible"
objective_sense = reference.get("objective_sense", "minimize")
if objective_sense not in {"minimize", "maximize"}:
    objective_sense = "minimize"
agent_objective, objective_source = comparable_objective(payload, objective_sense)
reference_objective = numeric(reference.get("reference_objective"))
best_bound = numeric(reference.get("best_bound"))
formula = (
    "clip(1 + (O - R) / (B - R), 0, 2) when B exists and B - R >= max(abs(R), 1e-8) * mip_gap"
    if objective_sense == "maximize"
    else "clip(1 + (R - O) / (R - B), 0, 2) when B exists and R - B >= max(abs(R), 1e-8) * mip_gap"
)
fallback_reference_scale = None
fallback_mip_gap = None
signed_improvement = None
bound_improvement = None
quality_scale_width = None

if feasibility:
    quality_status = "scored"
    if reference_objective is None:
        quality = 2.0
        quality_status = "no_reference_full_credit"
        formula = "feasible solution receives full quality credit because no reference objective is available"
    elif agent_objective is None:
        quality_status = "missing_agent_objective"
    else:
        scale = max(abs(reference_objective), abs(best_bound) if best_bound is not None else 0.0, 1e-8)
        signed_improvement = directional_improvement(agent_objective, reference_objective, objective_sense)
        fallback_reference_scale, fallback_mip_gap = fallback_gap_scale(reference_objective, reference.get("mip_gap"))
        fallback_width = max(fallback_reference_scale * fallback_mip_gap, 1e-9 * scale)
        if best_bound is not None:
            bound_improvement = directional_improvement(best_bound, reference_objective, objective_sense)
        if best_bound is not None and bound_improvement >= fallback_width:
            quality_status = "scored_with_best_bound"
            quality_scale_width = bound_improvement
            quality = 1.0 + signed_improvement / bound_improvement
        else:
            quality_status = "scored_with_mip_gap_fallback" if best_bound is None else "bound_gap_below_mip_gap"
            quality_scale_width = fallback_width
            formula = (
                "clip(2 + d if d >= -1 else 1.5 + 0.5*d, 0, 2), d = (O - R) / (max(abs(R), 1e-8) * mip_gap)"
                if objective_sense == "maximize"
                else "clip(2 + d if d >= -1 else 1.5 + 0.5*d, 0, 2), d = (R - O) / (max(abs(R), 1e-8) * mip_gap)"
            )
            normalized_gap_improvement = signed_improvement / quality_scale_width
            quality = (
                2.0 + normalized_gap_improvement
                if normalized_gap_improvement >= -1.0
                else 1.5 + 0.5 * normalized_gap_improvement
            )
        quality = clip_quality(quality)

reward_payload = {
    "feasibility": feasibility,
    "quality": quality,
}
Path("/logs/verifier/reward.json").write_text(json.dumps(reward_payload, indent=2, sort_keys=True) + "\\n")
Path("/logs/verifier/reward.txt").write_text(f"{(feasibility + quality) / 3.0}\\n")
Path("/logs/verifier/reward_details.json").write_text(json.dumps({
    "feasibility": feasibility,
    "quality": quality,
    "scalar_reward": (feasibility + quality) / 3.0,
    "scalar_reward_formula": "(feasibility + quality) / 3.0",
    "quality_status": quality_status,
    "formula": formula,
    "objective_sense": objective_sense,
    "bound_sense": reference.get("bound_sense"),
    "agent_objective": agent_objective,
    "agent_objective_source": objective_source,
    "reference_objective": reference_objective,
    "best_bound": best_bound,
    "signed_improvement": signed_improvement,
    "bound_improvement": bound_improvement,
    "quality_scale_width": quality_scale_width,
    "fallback_reference_scale": fallback_reference_scale,
    "fallback_mip_gap": fallback_mip_gap,
    "reference_metrics": reference,
    "evaluation_diagnostics": {
        "objective": payload.get("objective"),
        "score": payload.get("score"),
        "total_cost": payload.get("total_cost"),
        "profit": payload.get("profit"),
        "error_count": payload.get("error_count"),
    },
}, indent=2, sort_keys=True) + "\\n")
PY

exit 0
"""
    write_executable(tests_dir / "test.sh", test_sh)


def write_solution(task_name: str, task_dir: Path) -> None:
    solution_dir = task_dir / "solution"
    solution_dir.mkdir(parents=True, exist_ok=True)
    reference = SOURCE_ROOT / "evals" / task_name / "scripts" / "solve_reference.py"
    if reference.exists():
        shutil.copy2(reference, solution_dir / "solve_reference.py")
        make_harbor_portable_python_script(solution_dir / "solve_reference.py")
    evaluator = SOURCE_ROOT / "evals" / task_name / "scripts" / "evaluate_solution.py"
    if evaluator.exists():
        shutil.copy2(evaluator, solution_dir / "evaluate_solution.py")
        make_harbor_portable_python_script(solution_dir / "evaluate_solution.py")
    shutil.copy2(SOURCE_SCRIPTS_DIR / "scip_compat.py", solution_dir / "scip_compat.py")
    solve_sh = """#!/usr/bin/env bash
set -euo pipefail

mkdir -p /app/submissions

suffix=".csv"
if [[ -f /app/submissions/solution_template.json ]]; then
  suffix=".json"
fi
output="/app/submissions/solution${suffix}"

if [[ ! -f /solution/solve_reference.py ]]; then
  echo "No reference solver is bundled for this task." >&2
  exit 1
fi

args=(python /solution/solve_reference.py --env-dir /app)
if grep -q -- "--time-limit" /solution/solve_reference.py; then
  args+=(--time-limit "${ORCLAW_SOLVE_TIME_LIMIT_SECONDS:-300}")
fi
if grep -q -- "--mip-gap" /solution/solve_reference.py; then
  args+=(--mip-gap "${ORCLAW_SCIP_GAP:-0.0005}")
fi
if grep -q -- "--quiet" /solution/solve_reference.py; then
  args+=(--quiet)
fi
if grep -q -- "--output" /solution/solve_reference.py; then
  args+=(--output "${output}")
elif grep -q -- "--write" /solution/solve_reference.py; then
  args+=(--write "${output}")
elif grep -q -- "--solution" /solution/solve_reference.py; then
  args+=(--solution "${output}")
fi

"${args[@]}"
"""
    write_executable(solution_dir / "solve.sh", solve_sh)


def copy_multi_step_assets(task_name: str, task_dir: Path) -> None:
    source_steps = SOURCE_ROOT / "evals" / task_name / "steps"
    destination_steps = task_dir / "steps"
    if destination_steps.exists():
        shutil.rmtree(destination_steps)
    shutil.copytree(source_steps, destination_steps, ignore=ignore_harbor_app_files)

    source_eval = SOURCE_ROOT / "evals" / task_name / "scripts" / "evaluate_solution.py"
    source_reference = SOURCE_ROOT / "evals" / task_name / "scripts" / "solve_reference.py"
    for step_dir in destination_steps.iterdir():
        if not step_dir.is_dir():
            continue
        tests_dir = step_dir / "tests"
        tests_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_eval, tests_dir / "evaluate_solution.py")
        make_harbor_portable_python_script(tests_dir / "evaluate_solution.py")
        solution_dir = step_dir / "solution"
        solution_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_eval, solution_dir / "evaluate_solution.py")
        make_harbor_portable_python_script(solution_dir / "evaluate_solution.py")
        if source_reference.exists():
            shutil.copy2(source_reference, solution_dir / "solve_reference.py")

        for script_path in step_dir.rglob("*.sh"):
            script_path.chmod(script_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def export_task(task_name: str, output_dir: Path, args: argparse.Namespace) -> None:
    task_dir = output_dir / task_name
    if task_dir.exists():
        shutil.rmtree(task_dir)
    task_dir.mkdir(parents=True)
    copy_public_env(task_name, task_dir)
    write_dockerfile(task_dir, args)
    config = multi_step_config(task_name)
    if config:
        write_multi_step_task_toml(task_name, task_dir, args, config)
        copy_multi_step_assets(task_name, task_dir)
    else:
        write_instruction(task_name, task_dir)
        write_task_toml(task_name, task_dir, args)
        write_tests(task_name, task_dir)
        write_solution(task_name, task_dir)


def write_dataset_readme(output_dir: Path, tasks: list[str]) -> None:
    lines = [
        "# ORAgentBench Harbor Tasks",
        "",
        "This directory is generated by `bash scripts/export_harbor_tasks.sh`.",
        "",
        "Run a single task:",
        "",
        "```bash",
        "harbor run -p harbor_tasks/IndustryOR_12 -a claude-code -m \"<model>\"",
        "```",
        "",
        "Run the local dataset directory:",
        "",
        "```bash",
        "harbor run -p harbor_tasks -a claude-code -m \"<model>\"",
        "```",
        "",
        "Generated tasks:",
        "",
    ]
    lines.extend(f"- `{task}`" for task in tasks)
    output_dir.joinpath("README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export ORAgentBench tasks into Harbor task directories.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--tasks", nargs="*", default=None)
    parser.add_argument("--base-image", default=DEFAULT_BASE_IMAGE)
    parser.add_argument("--agent-timeout-seconds", type=int, default=DEFAULT_AGENT_TIMEOUT_SECONDS)
    parser.add_argument("--verifier-timeout-seconds", type=int, default=DEFAULT_VERIFIER_TIMEOUT_SECONDS)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = args.output_dir if args.output_dir.is_absolute() else BENCH_ROOT / args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    tasks = discover_tasks(args.tasks)
    for task_name in tasks:
        export_task(task_name, output_dir, args)
        print(f"exported {task_name} -> {output_dir / task_name}")
    write_dataset_readme(output_dir, tasks)
    print(f"wrote {output_dir / 'README.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
