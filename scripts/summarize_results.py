#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import contextlib
import json
import math
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


DEFAULT_TRAJECTORIES_DIR = "ORAgentBench/ORAgentBench-trajectories/jobs/oragentbench-run-all-claude-code"
DEFAULT_SUMMARY_PATH = "ORAgentBench/analysis"
DIFFICULTY_BANDS = ("easy", "medium", "hard", "all")
QUALITY_LOW_CUTOFF = 0.7
QUALITY_HIGH_CUTOFF = 1.0
PASS_QUALITY_NORMALIZED_CUTOFF = 0.4
USAGE_TOKEN_FIELDS = ("n_input_tokens", "n_cache_tokens", "n_output_tokens")
USAGE_FIELDS = USAGE_TOKEN_FIELDS + ("cost_usd",)


@dataclass
class AgentUsageRecord:
    agent_key: str
    agent_label: str
    band: str
    result_path: Path
    call_name: str
    n_input_tokens: int
    n_cache_tokens: int
    n_output_tokens: int
    cost_usd: float
    exec_seconds: float | None
    nonzero_usage: bool


@dataclass
class TrialScore:
    agent_key: str
    agent_label: str
    task: str
    trial_name: str
    result_path: Path
    band: str
    feasibility: float
    quality_raw: float
    total_normalized: float
    timed_out: bool
    reward_count: int
    inferred_from_scalar: bool
    is_multi_step: bool
    expected_step_count: int
    missing_step_reward_count: int
    usage_records: list[AgentUsageRecord]


@dataclass
class AgentTaskScore:
    agent_key: str
    agent_label: str
    task: str
    trial_names: list[str]
    result_paths: list[Path]
    feasibility_values: list[float]
    quality_raw_values: list[float]
    total_normalized_values: list[float]
    timed_out_values: list[bool]
    band: str
    feasibility: float
    quality_raw: float
    total_normalized: float
    timed_out: bool
    n_attempts: int
    n_success_attempts: int
    pass_at_attempts: bool
    pass_all_attempts: bool
    reward_count: int
    inferred_from_scalar: bool
    multi_step_attempts: int
    missing_step_reward_count: int


def numeric(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def scalar_reward(feasibility: float, quality_raw: float) -> float:
    if feasibility <= 0.0:
        return 0.0
    return (feasibility + quality_raw) / 3.0


def is_pass(feasibility: float, quality_raw: float) -> bool:
    return feasibility > 0.0 and (quality_raw / 2.0) > PASS_QUALITY_NORMALIZED_CUTOFF


def read_json(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def script_bench_root() -> Path:
    return Path(__file__).resolve().parents[1]


def resolve_path(path_text: str | None, fallback_under_bench: str | None = None) -> Path:
    if path_text:
        path = Path(path_text).expanduser()
        if path.is_absolute() or path.exists():
            return path.resolve()
        cwd_candidate = (Path.cwd() / path).resolve()
        if cwd_candidate.exists():
            return cwd_candidate
    if fallback_under_bench:
        return (script_bench_root() / fallback_under_bench).resolve()
    return (Path.cwd() / (path_text or "")).resolve()


def load_difficulty_map(difficulty_json: Path) -> dict[str, str]:
    bands: dict[str, str] = {}
    payload = read_json(difficulty_json)
    if isinstance(payload, dict):
        tasks = payload.get("tasks")
        if isinstance(tasks, dict):
            for task, info in tasks.items():
                if isinstance(info, dict):
                    band = str(info.get("band", "")).lower()
                    if band in {"easy", "medium", "hard"}:
                        bands[task] = band

    evals_dir = difficulty_json.parent / "source" / "evals"
    if evals_dir.exists():
        for yaml_path in evals_dir.glob("*/difficulty.yaml"):
            task = yaml_path.parent.name
            band = None
            try:
                for line in yaml_path.read_text(encoding="utf-8").splitlines():
                    task_match = re.match(r"^task:\s*['\"]?([^'\"]+)['\"]?\s*$", line)
                    if task_match:
                        task = task_match.group(1).strip()
                    band_match = re.match(r"^\s+band:\s*['\"]?([^'\"]+)['\"]?\s*$", line)
                    if band_match:
                        band = band_match.group(1).strip().lower()
            except OSError:
                continue
            if band in {"easy", "medium", "hard"}:
                bands.setdefault(task, band)
    return bands


def load_task_step_names(bench_root: Path) -> dict[str, list[str]]:
    task_steps: dict[str, list[str]] = {}
    harbor_dir = bench_root / "harbor_tasks"
    if not harbor_dir.exists():
        return task_steps

    for task_toml in harbor_dir.glob("*/task.toml"):
        steps: list[str] = []
        in_step_block = False
        try:
            lines = task_toml.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            stripped = line.strip()
            if stripped == "[[steps]]":
                in_step_block = True
                continue
            if stripped.startswith("[[") and stripped != "[[steps]]":
                in_step_block = False
            if in_step_block:
                match = re.match(r"^name\s*=\s*['\"]([^'\"]+)['\"]", stripped)
                if match:
                    steps.append(match.group(1))
        if steps:
            task_steps[task_toml.parent.name] = steps
    return task_steps


def task_slug(result: dict[str, Any]) -> str | None:
    task_name = result.get("task_name")
    if isinstance(task_name, str) and task_name:
        return task_name.rsplit("/", 1)[-1]
    task_id = result.get("task_id")
    if isinstance(task_id, dict):
        path = task_id.get("path")
        if isinstance(path, str) and path:
            return Path(path).name
    config = result.get("config")
    if isinstance(config, dict):
        task = config.get("task")
        if isinstance(task, dict):
            path = task.get("path")
            if isinstance(path, str) and path:
                return Path(path).name
    return None


def clean_text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value or None


def last_import_component(value: str | None) -> str | None:
    if not value:
        return None
    tail = value.rsplit(":", 1)[-1].rsplit(".", 1)[-1]
    return tail or value


def agent_identity(result: dict[str, Any]) -> tuple[str, str]:
    config = result.get("config") if isinstance(result.get("config"), dict) else {}
    config_agent = config.get("agent") if isinstance(config.get("agent"), dict) else {}
    agent_info = result.get("agent_info") if isinstance(result.get("agent_info"), dict) else {}
    model_info = agent_info.get("model_info") if isinstance(agent_info.get("model_info"), dict) else {}
    env = config_agent.get("env") if isinstance(config_agent.get("env"), dict) else {}

    name = (
        clean_text(agent_info.get("name"))
        or clean_text(config_agent.get("name"))
        or last_import_component(clean_text(config_agent.get("import_path")))
        or "unknown-agent"
    )
    model = (
        clean_text(config_agent.get("model_name"))
        or clean_text(model_info.get("model_name"))
        or clean_text(model_info.get("model"))
        or clean_text(env.get("ANTHROPIC_MODEL"))
    )
    import_path = clean_text(config_agent.get("import_path"))

    key_payload = {"name": name, "model": model, "import_path": import_path}
    key = json.dumps(key_payload, sort_keys=True, separators=(",", ":"))
    label = f"{name} / {model}" if model else name
    return key, label


def parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def elapsed_seconds(period: Any) -> float | None:
    if not isinstance(period, dict):
        return None
    started = parse_timestamp(period.get("started_at"))
    finished = parse_timestamp(period.get("finished_at"))
    if started is None or finished is None:
        return None
    return max(0.0, (finished - started).total_seconds())


def usage_float(payload: dict[str, Any], key: str) -> float:
    value = numeric(payload.get(key))
    return value if value is not None else 0.0


def make_usage_record(
    result_path: Path,
    agent_key: str,
    agent_label: str,
    band: str,
    call_name: str,
    agent_result: Any,
    agent_execution: Any,
) -> AgentUsageRecord:
    payload = agent_result if isinstance(agent_result, dict) else {}
    values = {key: usage_float(payload, key) for key in USAGE_FIELDS}
    return AgentUsageRecord(
        agent_key=agent_key,
        agent_label=agent_label,
        band=band,
        result_path=result_path,
        call_name=call_name,
        n_input_tokens=int(round(values["n_input_tokens"])),
        n_cache_tokens=int(round(values["n_cache_tokens"])),
        n_output_tokens=int(round(values["n_output_tokens"])),
        cost_usd=values["cost_usd"],
        exec_seconds=elapsed_seconds(agent_execution),
        nonzero_usage=any(values[key] != 0.0 for key in USAGE_FIELDS),
    )


def agent_usage_records(
    result_path: Path,
    result: dict[str, Any],
    agent_key: str,
    agent_label: str,
    band: str,
) -> list[AgentUsageRecord]:
    step_results = result.get("step_results")
    records: list[AgentUsageRecord] = []
    if isinstance(step_results, list) and step_results:
        for index, step in enumerate(step_results, start=1):
            if not isinstance(step, dict):
                continue
            step_name = clean_text(step.get("step_name")) or f"step{index}"
            records.append(
                make_usage_record(
                    result_path,
                    agent_key,
                    agent_label,
                    band,
                    step_name,
                    step.get("agent_result"),
                    step.get("agent_execution"),
                )
            )
        return records

    records.append(
        make_usage_record(
            result_path,
            agent_key,
            agent_label,
            band,
            "agent",
            result.get("agent_result"),
            result.get("agent_execution"),
        )
    )
    return records


def direct_reward_file_for_trial(trial_dir: Path) -> Path | None:
    direct = trial_dir / "verifier" / "reward.json"
    return direct if direct.exists() else None


def step_reward_files_for_trial(trial_dir: Path) -> list[tuple[str, Path]]:
    return sorted(
        (
            (path.parent.parent.name, path)
            for path in (trial_dir / "steps").glob("*/verifier/reward.json")
        ),
        key=lambda item: (item[0], str(item[1])),
    )


def direct_rewards_from_result(result: dict[str, Any]) -> list[dict[str, Any]]:
    verifier_result = result.get("verifier_result")
    if isinstance(verifier_result, dict) and isinstance(verifier_result.get("rewards"), dict):
        return [verifier_result["rewards"]]
    return []


def step_rewards_from_result(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rewards: dict[str, dict[str, Any]] = {}
    for step in result.get("step_results") or []:
        if not isinstance(step, dict):
            continue
        step_name = step.get("step_name")
        step_verifier = step.get("verifier_result")
        if (
            isinstance(step_name, str)
            and isinstance(step_verifier, dict)
            and isinstance(step_verifier.get("rewards"), dict)
        ):
            rewards[step_name] = step_verifier["rewards"]
    return rewards


def extract_reward_dimensions(reward: dict[str, Any]) -> tuple[float | None, float | None, bool]:
    feasibility = numeric(reward.get("feasibility"))
    quality = numeric(reward.get("quality"))
    if feasibility is not None and quality is not None:
        return feasibility, quality, False

    scalar = numeric(reward.get("reward"))
    if scalar is None:
        return feasibility, quality, False

    # Fallback for result.json records that only preserve scalar reward. For the
    # Legacy scalar fallback assumes scalar = (feasibility + raw_quality) / 3 for feasible trials.
    if feasibility is None:
        feasibility = 1.0 if scalar > (1.0 / 3.0) else 0.0
    if quality is None:
        quality = clamp(3.0 * scalar - feasibility, 0.0, 2.0)
    return feasibility, quality, True


def exception_fields(result: dict[str, Any]) -> list[dict[str, str]]:
    fields: list[dict[str, str]] = []
    containers: list[Any] = [result.get("exception_info")]
    containers.extend(step.get("exception_info") for step in result.get("step_results") or [] if isinstance(step, dict))
    for info in containers:
        if not isinstance(info, dict):
            continue
        row: dict[str, str] = {}
        for key in ("exception_type", "exception_message", "exception_traceback"):
            value = info.get(key)
            if isinstance(value, str):
                row[key] = value
        if row:
            fields.append(row)
    return fields


def is_timeout(result: dict[str, Any]) -> bool:
    type_or_message_patterns = (
        "timeout",
        "timed out",
        "time limit",
        "deadlineexceeded",
        "deadline exceeded",
        "exceeded max",
    )
    traceback_patterns = (
        "timeouterror",
        "timed out",
        "time limit exceeded",
        "deadlineexceeded",
        "deadline exceeded",
    )
    for fields in exception_fields(result):
        type_and_message = "\n".join(
            fields.get(key, "") for key in ("exception_type", "exception_message")
        ).lower()
        if any(pattern in type_and_message for pattern in type_or_message_patterns):
            return True
        traceback = fields.get("exception_traceback", "").lower()
        if any(pattern in traceback for pattern in traceback_patterns):
            return True
    return False


def is_trial_result(payload: Any) -> bool:
    return isinstance(payload, dict) and (
        "trial_name" in payload or "task_name" in payload or "task_id" in payload
    )


def summarize_trial(
    result_path: Path,
    result: dict[str, Any],
    difficulty_bands: dict[str, str],
    task_step_names: dict[str, list[str]],
) -> TrialScore | None:
    task = task_slug(result)
    if not task:
        return None

    expected_steps = task_step_names.get(task, [])
    is_multi_step = bool(expected_steps)
    inferred = False
    missing_step_reward_count = 0

    if is_multi_step:
        step_rewards: dict[str, dict[str, Any]] = {}
        for step_name, path in step_reward_files_for_trial(result_path.parent):
            payload = read_json(path)
            if isinstance(payload, dict):
                step_rewards[step_name] = payload
        if not step_rewards:
            step_rewards = step_rewards_from_result(result)

        step_feasibilities: list[float] = []
        step_qualities: list[float] = []
        for step_name in expected_steps:
            reward = step_rewards.get(step_name) or {}
            if not reward:
                missing_step_reward_count += 1
            feasibility, quality, was_inferred = extract_reward_dimensions(reward)
            step_feasibilities.append(1.0 if feasibility is not None and feasibility > 0.0 else 0.0)
            step_qualities.append(quality if quality is not None else 0.0)
            inferred = inferred or was_inferred

        feasibility_mean = 1.0 if step_feasibilities and all(value > 0.0 for value in step_feasibilities) else 0.0
        quality_mean = sum(step_qualities) / len(step_qualities) if step_qualities else 0.0
        reward_count = len(expected_steps) - missing_step_reward_count
    else:
        reward_payloads: list[dict[str, Any]] = []
        direct_path = direct_reward_file_for_trial(result_path.parent)
        if direct_path is not None:
            payload = read_json(direct_path)
            if isinstance(payload, dict):
                reward_payloads.append(payload)
        if not reward_payloads:
            reward_payloads = direct_rewards_from_result(result)

        feasibilities: list[float] = []
        qualities: list[float] = []
        for reward in reward_payloads:
            feasibility, quality, was_inferred = extract_reward_dimensions(reward)
            if feasibility is not None:
                feasibilities.append(feasibility)
            if quality is not None:
                qualities.append(quality)
            inferred = inferred or was_inferred

        feasibility_mean = sum(feasibilities) / len(feasibilities) if feasibilities else 0.0
        quality_mean = sum(qualities) / len(qualities) if qualities else 0.0
        reward_count = len(reward_payloads)

    agent_key, agent_label = agent_identity(result)
    band = difficulty_bands.get(task, "unknown")
    usage_records = agent_usage_records(result_path, result, agent_key, agent_label, band)
    return TrialScore(
        agent_key=agent_key,
        agent_label=agent_label,
        task=task,
        trial_name=str(result.get("trial_name") or result_path.parent.name),
        result_path=result_path,
        band=band,
        feasibility=feasibility_mean,
        quality_raw=quality_mean,
        total_normalized=scalar_reward(feasibility_mean, quality_mean),
        timed_out=is_timeout(result),
        reward_count=reward_count,
        inferred_from_scalar=inferred,
        is_multi_step=is_multi_step,
        expected_step_count=len(expected_steps),
        missing_step_reward_count=missing_step_reward_count,
        usage_records=usage_records,
    )


def collect_trials(
    trajectories_dir: Path,
    difficulty_bands: dict[str, str],
    task_step_names: dict[str, list[str]],
) -> list[TrialScore]:
    trials: list[TrialScore] = []
    for result_path in sorted(trajectories_dir.rglob("result.json")):
        payload = read_json(result_path)
        if not is_trial_result(payload):
            continue
        trial = summarize_trial(result_path, payload, difficulty_bands, task_step_names)
        if trial is not None:
            trials.append(trial)
    return trials


def aggregate_attempts(trials: list[TrialScore]) -> list[AgentTaskScore]:
    grouped: dict[tuple[str, str], list[TrialScore]] = {}
    for trial in trials:
        grouped.setdefault((trial.agent_key, trial.task), []).append(trial)

    task_scores: list[AgentTaskScore] = []
    for (_agent_key, _task), attempts in sorted(
        grouped.items(), key=lambda item: (item[1][0].agent_label, item[1][0].task)
    ):
        attempts = sorted(attempts, key=lambda trial: trial.trial_name)
        feasibility_mean = mean([trial.feasibility for trial in attempts]) or 0.0
        quality_mean = mean([trial.quality_raw for trial in attempts]) or 0.0
        total_values = [trial.total_normalized for trial in attempts]
        total_mean = mean(total_values) or 0.0
        attempt_successes = [is_pass(trial.feasibility, trial.quality_raw) for trial in attempts]
        n_success_attempts = sum(1 for success in attempt_successes if success)
        task_scores.append(
            AgentTaskScore(
                agent_key=attempts[0].agent_key,
                agent_label=attempts[0].agent_label,
                task=attempts[0].task,
                trial_names=[trial.trial_name for trial in attempts],
                result_paths=[trial.result_path for trial in attempts],
                feasibility_values=[trial.feasibility for trial in attempts],
                quality_raw_values=[trial.quality_raw for trial in attempts],
                total_normalized_values=total_values,
                timed_out_values=[trial.timed_out for trial in attempts],
                band=attempts[0].band,
                feasibility=feasibility_mean,
                quality_raw=quality_mean,
                total_normalized=total_mean,
                timed_out=any(trial.timed_out for trial in attempts),
                n_attempts=len(attempts),
                n_success_attempts=n_success_attempts,
                pass_at_attempts=n_success_attempts > 0,
                pass_all_attempts=n_success_attempts == len(attempts),
                reward_count=sum(trial.reward_count for trial in attempts),
                inferred_from_scalar=any(trial.inferred_from_scalar for trial in attempts),
                multi_step_attempts=sum(1 for trial in attempts if trial.is_multi_step),
                missing_step_reward_count=sum(trial.missing_step_reward_count for trial in attempts),
            )
        )
    return task_scores


def mean(values: list[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def std(values: list[float]) -> float | None:
    if not values:
        return None
    if len(values) == 1:
        return 0.0
    value_mean = sum(values) / len(values)
    variance = sum((value - value_mean) ** 2 for value in values) / (len(values) - 1)
    return math.sqrt(variance)


def attempt_range(items: list[AgentTaskScore]) -> str:
    if not items:
        return "NA"
    counts = [score.n_attempts for score in items]
    low = min(counts)
    high = max(counts)
    return str(low) if low == high else f"{low}-{high}"


def fmt(value: float | None) -> str:
    return "NA" if value is None else f"{value:.4f}"


def by_agent(task_scores: list[AgentTaskScore]) -> dict[str, list[AgentTaskScore]]:
    groups: dict[str, list[AgentTaskScore]] = {}
    for score in task_scores:
        groups.setdefault(score.agent_label, []).append(score)
    return dict(sorted(groups.items()))


def by_band(task_scores: list[AgentTaskScore]) -> dict[str, list[AgentTaskScore]]:
    groups = {band: [] for band in DIFFICULTY_BANDS}
    for score in task_scores:
        if score.band in {"easy", "medium", "hard"}:
            groups[score.band].append(score)
            groups["all"].append(score)
        elif score.band == "all":
            groups["all"].append(score)
    return groups


def score_rows(groups: dict[str, list[AgentTaskScore]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for band in DIFFICULTY_BANDS:
        items = groups[band]
        feasibility_values = [
            value for score in items for value in score.feasibility_values
        ]
        quality_normalized_values = [
            value / 2.0 for score in items for value in score.quality_raw_values
        ]
        total_values = [
            value for score in items for value in score.total_normalized_values
        ]
        rows.append(
            {
                "difficulty": band,
                "n_tasks": len(items),
                "n_attempts": len(total_values),
                "attempts_per_task": attempt_range(items),
                "avg_feasibility": mean(feasibility_values),
                "std_feasibility": std(feasibility_values),
                "avg_quality_normalized": mean(quality_normalized_values),
                "std_quality_normalized": std(quality_normalized_values),
                "avg_total_normalized": mean(total_values),
                "std_total_normalized": std(total_values),
            }
        )
    return rows


def pass_rows(groups: dict[str, list[AgentTaskScore]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for band in DIFFICULTY_BANDS:
        items = groups[band]
        pass_at_count = sum(1 for score in items if score.pass_at_attempts)
        pass_all_count = sum(1 for score in items if score.pass_all_attempts)
        n_tasks = len(items)
        rows.append(
            {
                "difficulty": band,
                "n_tasks": n_tasks,
                "n_attempts": sum(score.n_attempts for score in items),
                "pass_at_attempts": pass_at_count,
                "pass_at_attempts_rate": pass_at_count / n_tasks if n_tasks else None,
                "pass_all_attempts": pass_all_count,
                "pass_all_attempts_rate": pass_all_count / n_tasks if n_tasks else None,
            }
        )
    return rows


def count_rows(groups: dict[str, list[AgentTaskScore]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for band in DIFFICULTY_BANDS:
        items = groups[band]
        timeout_no_feasible = 0
        low_quality = 0
        medium_quality = 0
        high_quality = 0
        other_no_feasible = 0
        n_attempts = 0
        for score in items:
            for feasibility, quality_raw, timed_out in zip(
                score.feasibility_values, score.quality_raw_values, score.timed_out_values
            ):
                n_attempts += 1
                feasible = feasibility > 0.0
                if not feasible:
                    if timed_out:
                        timeout_no_feasible += 1
                    else:
                        other_no_feasible += 1
                elif quality_raw < QUALITY_LOW_CUTOFF:
                    low_quality += 1
                elif quality_raw <= QUALITY_HIGH_CUTOFF:
                    medium_quality += 1
                else:
                    high_quality += 1
        rows.append(
            {
                "difficulty": band,
                "n_attempts": n_attempts,
                "timeout_no_feasible": timeout_no_feasible,
                "feasible_quality_raw_lt_0.7": low_quality,
                "feasible_quality_raw_0.7_to_1": medium_quality,
                "feasible_quality_raw_gt_1": high_quality,
                "other_no_feasible": other_no_feasible,
            }
        )
    return rows


def print_score_table(rows: list[dict[str, Any]]) -> None:
    print("Attempt-level score mean/std by difficulty")
    print("| difficulty | tasks | attempts | attempts/task | avg feasible | feasible std | avg quality / 2 | quality / 2 std | avg scalar reward (legacy) | reward std |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in rows:
        print(
            f"| {row['difficulty']} | {row['n_tasks']} | {row['n_attempts']} | "
            f"{row['attempts_per_task']} | {fmt(row['avg_feasibility'])} | "
            f"{fmt(row['std_feasibility'])} | {fmt(row['avg_quality_normalized'])} | "
            f"{fmt(row['std_quality_normalized'])} | {fmt(row['avg_total_normalized'])} | "
            f"{fmt(row['std_total_normalized'])} |"
        )


def print_pass_table(rows: list[dict[str, Any]]) -> None:
    print()
    print(
        f"Pass rates by difficulty (success: feasible and quality / 2 > {PASS_QUALITY_NORMALIZED_CUTOFF:g}; "
        "multi-step uses all-step feasibility and mean step quality)"
    )
    print("| difficulty | tasks | attempts | pass@n_attempts | pass@n rate | pass^n_attempts | pass^n rate |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for row in rows:
        print(
            f"| {row['difficulty']} | {row['n_tasks']} | {row['n_attempts']} | "
            f"{row['pass_at_attempts']} | {fmt(row['pass_at_attempts_rate'])} | "
            f"{row['pass_all_attempts']} | {fmt(row['pass_all_attempts_rate'])} |"
        )


def print_count_table(rows: list[dict[str, Any]]) -> None:
    print()
    print("Attempt-level outcome counts by difficulty")
    print("| difficulty | attempts | timeout no feasible | feasible q<0.7 | feasible 0.7<=q<=1 | feasible q>1 | other no feasible |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for row in rows:
        print(
            f"| {row['difficulty']} | {row['n_attempts']} | {row['timeout_no_feasible']} | "
            f"{row['feasible_quality_raw_lt_0.7']} | {row['feasible_quality_raw_0.7_to_1']} | "
            f"{row['feasible_quality_raw_gt_1']} | {row['other_no_feasible']} |"
        )


def usage_rows(records: list[AgentUsageRecord]) -> list[dict[str, Any]]:
    groups: dict[str, list[AgentUsageRecord]] = {band: [] for band in DIFFICULTY_BANDS}
    for record in records:
        if record.band in {"easy", "medium", "hard"}:
            groups[record.band].append(record)
            groups["all"].append(record)
        elif record.band == "all":
            groups["all"].append(record)

    rows: list[dict[str, Any]] = []
    for band in DIFFICULTY_BANDS:
        items = groups[band]
        exec_seconds = [record.exec_seconds for record in items if record.exec_seconds is not None]
        nonzero_exec_seconds = [
            record.exec_seconds
            for record in items
            if record.nonzero_usage and record.exec_seconds is not None
        ]
        rows.append(
            {
                "difficulty": band,
                "calls": len(items),
                "nonzero_calls": sum(1 for record in items if record.nonzero_usage),
                "n_input_tokens": sum(record.n_input_tokens for record in items),
                "n_cache_tokens": sum(record.n_cache_tokens for record in items),
                "n_output_tokens": sum(record.n_output_tokens for record in items),
                "cost_usd": sum(record.cost_usd for record in items),
                "avg_exec_minutes": (mean(exec_seconds) / 60.0) if exec_seconds else None,
                "avg_exec_nonzero_minutes": (mean(nonzero_exec_seconds) / 60.0) if nonzero_exec_seconds else None,
            }
        )
    return rows


def usage_by_agent(trials: list[TrialScore]) -> dict[str, list[AgentUsageRecord]]:
    groups: dict[str, list[AgentUsageRecord]] = {}
    for trial in trials:
        for record in trial.usage_records:
            groups.setdefault(record.agent_label, []).append(record)
    return dict(sorted(groups.items()))


def print_usage_table(rows: list[dict[str, Any]]) -> None:
    print()
    print("Agent usage by difficulty")
    print("| difficulty | calls | nonzero calls | input | cache | output | cost usd | avg exec min | avg exec nonzero min |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in rows:
        print(
            f"| {row['difficulty']} | {row['calls']} | {row['nonzero_calls']} | "
            f"{row['n_input_tokens']} | {row['n_cache_tokens']} | {row['n_output_tokens']} | "
            f"{row['cost_usd']:.6f} | {fmt(row['avg_exec_minutes'])} | "
            f"{fmt(row['avg_exec_nonzero_minutes'])} |"
        )


def build_agent_summaries(
    task_scores: list[AgentTaskScore],
    trials: list[TrialScore],
) -> dict[str, dict[str, Any]]:
    summaries: dict[str, dict[str, Any]] = {}
    usage_groups = usage_by_agent(trials)
    for agent_label, items in by_agent(task_scores).items():
        groups = by_band(items)
        score_summary = score_rows(groups)
        pass_summary = pass_rows(groups)
        count_summary = count_rows(groups)
        usage_summary = usage_rows(usage_groups.get(agent_label, []))
        summaries[agent_label] = {
            "agent": agent_label,
            "n_agent_task_scores": len(items),
            "n_raw_trials": sum(score.n_attempts for score in items),
            "score_summary": score_summary,
            "pass_summary": pass_summary,
            "count_summary": count_summary,
            "usage_summary": usage_summary,
        }
    return summaries


def print_agent_summaries(agent_summaries: dict[str, dict[str, Any]]) -> None:
    for index, (agent_label, summary) in enumerate(agent_summaries.items(), start=1):
        if index > 1:
            print()
        all_row = next(
            row for row in summary["score_summary"] if row["difficulty"] == "all"
        )
        print(f"Agent: {agent_label}")
        print(
            f"Retained {summary['n_raw_trials']} raw attempt(s) across "
            f"{summary['n_agent_task_scores']} task(s); "
            f"attempts/task: {all_row['attempts_per_task']}."
        )
        print_score_table(summary["score_summary"])
        print_pass_table(summary["pass_summary"])
        print_count_table(summary["count_summary"])
        print_usage_table(summary["usage_summary"])


def write_details_csv(path: Path, task_scores: list[AgentTaskScore]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "agent",
                "task",
                "difficulty",
                "n_attempts",
                "n_success_attempts",
                "pass_at_attempts",
                "pass_all_attempts",
                "feasibility_mean",
                "feasibility_std",
                "quality_raw_mean",
                "quality_raw_std",
                "quality_normalized_mean",
                "quality_normalized_std",
                "total_normalized_mean",
                "total_normalized_std",
                "attempt_total_normalized_values",
                "timed_out_any_attempt",
                "reward_count",
                "inferred_from_scalar",
                "multi_step_attempts",
                "missing_step_reward_count",
                "trial_names",
                "result_paths",
            ],
        )
        writer.writeheader()
        for score in sorted(task_scores, key=lambda item: (item.agent_label, item.task)):
            writer.writerow(
                {
                    "agent": score.agent_label,
                    "task": score.task,
                    "difficulty": score.band,
                    "n_attempts": score.n_attempts,
                    "n_success_attempts": score.n_success_attempts,
                    "pass_at_attempts": int(score.pass_at_attempts),
                    "pass_all_attempts": int(score.pass_all_attempts),
                    "feasibility_mean": f"{score.feasibility:.10g}",
                    "feasibility_std": f"{std(score.feasibility_values):.10g}",
                    "quality_raw_mean": f"{score.quality_raw:.10g}",
                    "quality_raw_std": f"{std(score.quality_raw_values):.10g}",
                    "quality_normalized_mean": f"{score.quality_raw / 2.0:.10g}",
                    "quality_normalized_std": f"{std([value / 2.0 for value in score.quality_raw_values]):.10g}",
                    "total_normalized_mean": f"{score.total_normalized:.10g}",
                    "total_normalized_std": f"{std(score.total_normalized_values):.10g}",
                    "attempt_total_normalized_values": ";".join(f"{value:.10g}" for value in score.total_normalized_values),
                    "timed_out_any_attempt": int(score.timed_out),
                    "reward_count": score.reward_count,
                    "inferred_from_scalar": int(score.inferred_from_scalar),
                    "multi_step_attempts": score.multi_step_attempts,
                    "missing_step_reward_count": score.missing_step_reward_count,
                    "trial_names": ";".join(score.trial_names),
                    "result_paths": ";".join(str(path) for path in score.result_paths),
                }
            )


def write_usage_csv(path: Path, agent_summaries: dict[str, dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "agent",
                "difficulty",
                "calls",
                "nonzero_calls",
                "n_input_tokens",
                "n_cache_tokens",
                "n_output_tokens",
                "cost_usd",
                "avg_exec_minutes",
                "avg_exec_nonzero_minutes",
            ],
        )
        writer.writeheader()
        for agent_label, summary in agent_summaries.items():
            for row in summary["usage_summary"]:
                writer.writerow(
                    {
                        "agent": agent_label,
                        "difficulty": row["difficulty"],
                        "calls": row["calls"],
                        "nonzero_calls": row["nonzero_calls"],
                        "n_input_tokens": row["n_input_tokens"],
                        "n_cache_tokens": row["n_cache_tokens"],
                        "n_output_tokens": row["n_output_tokens"],
                        "cost_usd": f"{row['cost_usd']:.10g}",
                        "avg_exec_minutes": "" if row["avg_exec_minutes"] is None else f"{row['avg_exec_minutes']:.10g}",
                        "avg_exec_nonzero_minutes": "" if row["avg_exec_nonzero_minutes"] is None else f"{row['avg_exec_nonzero_minutes']:.10g}",
                    }
                )


def write_summary_json(path: Path, agent_summaries: dict[str, dict[str, Any]], trials: list[TrialScore], task_scores: list[AgentTaskScore]) -> None:
    payload = {
        "agents": agent_summaries,
        "n_agents": len(agent_summaries),
        "n_raw_trials": len(trials),
        "n_agent_task_scores": len(task_scores),
        "n_unknown_difficulty_raw_trials": sum(1 for trial in trials if trial.band == "unknown"),
        "n_unknown_difficulty_task_scores": sum(1 for score in task_scores if score.band == "unknown"),
        "n_multi_step_raw_trials": sum(1 for trial in trials if trial.is_multi_step),
        "n_missing_step_rewards": sum(trial.missing_step_reward_count for trial in trials),
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def default_summary_json_path(trajectories_dir: Path) -> Path:
    job_name = trajectories_dir.name
    summary_dir = resolve_path(DEFAULT_SUMMARY_PATH, "analysis") / job_name
    return summary_dir / f"{job_name}.json"


def default_summary_md_path(summary_json_path: Path) -> Path:
    return summary_json_path.with_suffix(".md")


class TeeWriter:
    def __init__(self, *streams: Any) -> None:
        self.streams = streams

    def write(self, text: str) -> int:
        for stream in self.streams:
            stream.write(text)
        return len(text)

    def flush(self) -> None:
        for stream in self.streams:
            stream.flush()


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Summarize ORAgentBench Harbor trajectory results by agent and difficulty. "
            "Score summaries keep raw attempts and report mean/std for error bars. "
            "For multi-step tasks, feasibility is 1 only when every configured step is feasible, "
            "and quality is the mean quality over all configured steps; the legacy scalar reward is 0 when feasibility is 0. "
            "Pass@n_attempts means any attempt for a task is feasible and has normalized quality > 0.4; "
            "pass^n_attempts means every attempt succeeds. "
            "Quality is reported both raw for categories and normalized by /2 for averages."
        )
    )
    parser.add_argument(
        "trajectories_dir",
        nargs="?",
        default=DEFAULT_TRAJECTORIES_DIR,
        help=f"Directory containing Harbor job/trial trajectories. Default: {DEFAULT_TRAJECTORIES_DIR}",
    )
    parser.add_argument(
        "--difficulty-json",
        default=None,
        help="Path to ORAgentBench/difficulty.json. Default: auto-detect from this script.",
    )
    parser.add_argument("--details-csv", help="Optional path for per-agent-task CSV details.")
    parser.add_argument("--usage-csv", help="Optional path for per-agent usage/time CSV details.")
    parser.add_argument("--summary-json", help="Path for machine-readable aggregate JSON. Default: DEFAULT_SUMMARY_PATH/<job-dir-name>/<job-dir-name>.json.")
    parser.add_argument("--summary-md", help="Path for markdown console-output summary. Default: same basename as summary JSON with .md.")
    parser.add_argument(
        "--include-unknown-difficulty",
        action="store_true",
        help="Include trials whose task is missing from difficulty metadata in the all bucket.",
    )
    args = parser.parse_args()

    trajectories_dir = resolve_path(args.trajectories_dir, "ORAgentBench-trajectories/jobs")
    difficulty_json = resolve_path(args.difficulty_json, "difficulty.json")
    if not trajectories_dir.exists():
        print(f"error: trajectories directory does not exist: {trajectories_dir}", file=sys.stderr)
        return 2
    if not difficulty_json.exists():
        print(f"error: difficulty metadata does not exist: {difficulty_json}", file=sys.stderr)
        return 2

    summary_path = (
        Path(args.summary_json).expanduser().resolve()
        if args.summary_json
        else default_summary_json_path(trajectories_dir).resolve()
    )
    summary_md_path = (
        Path(args.summary_md).expanduser().resolve()
        if args.summary_md
        else default_summary_md_path(summary_path).resolve()
    )
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_md_path.parent.mkdir(parents=True, exist_ok=True)

    with summary_md_path.open("w", encoding="utf-8") as markdown_handle:
        tee_stdout = TeeWriter(sys.stdout, markdown_handle)
        with contextlib.redirect_stdout(tee_stdout):
            difficulty_bands = load_difficulty_map(difficulty_json)
            task_step_names = load_task_step_names(difficulty_json.parent)
            trials = collect_trials(trajectories_dir, difficulty_bands, task_step_names)
            if args.include_unknown_difficulty:
                for trial in trials:
                    if trial.band == "unknown":
                        trial.band = "all"

            task_scores = aggregate_attempts(trials)
            known_task_scores = [score for score in task_scores if score.band in {"easy", "medium", "hard", "all"}]
            known_raw_trials = [trial for trial in trials if trial.band in {"easy", "medium", "hard", "all"}]
            unknown_count = len(trials) - len(known_raw_trials)
            agent_summaries = build_agent_summaries(known_task_scores, known_raw_trials)

            print(f"Read {len(trials)} raw trial result(s) from {trajectories_dir}")
            print(
                f"Grouped them into {len(task_scores)} agent/task score(s) "
                f"across {len(by_agent(task_scores))} agent(s)."
            )
            if unknown_count:
                print(f"Skipped {unknown_count} raw trial(s) with unknown difficulty metadata.")
            multi_step_count = sum(1 for trial in known_raw_trials if trial.is_multi_step)
            missing_step_reward_count = sum(trial.missing_step_reward_count for trial in known_raw_trials)
            if multi_step_count:
                print(
                    f"Recomputed {multi_step_count} multi-step raw trial(s) with all-step feasibility "
                    "and mean step quality."
                )
            if missing_step_reward_count:
                print(
                    f"Counted {missing_step_reward_count} missing multi-step reward(s) as "
                    "infeasible with zero quality."
                )
            scalar_fallback_count = sum(1 for trial in known_raw_trials if trial.inferred_from_scalar)
            if scalar_fallback_count:
                print(f"Used scalar-reward fallback for {scalar_fallback_count} raw trial(s) without feasibility/quality fields.")
            print()
            print_agent_summaries(agent_summaries)

            if args.details_csv:
                details_path = Path(args.details_csv).expanduser().resolve()
                write_details_csv(details_path, known_task_scores)
                print(f"\nWrote per-agent-task details: {details_path}")
            if args.usage_csv:
                usage_path = Path(args.usage_csv).expanduser().resolve()
                write_usage_csv(usage_path, agent_summaries)
                print(f"Wrote per-agent usage details: {usage_path}")
            write_summary_json(summary_path, agent_summaries, known_raw_trials, known_task_scores)
            print(f"Wrote aggregate JSON: {summary_path}")
            print(f"Wrote markdown summary: {summary_md_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
