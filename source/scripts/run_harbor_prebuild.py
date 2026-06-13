#!/usr/bin/env python3
"""Run a Harbor job config with optional ORAgentBench agent pre-build support."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import shlex
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

try:
    import yaml
except ModuleNotFoundError:
    harbor_bin = shutil.which("harbor")
    if harbor_bin:
        first_line = Path(harbor_bin).read_text(encoding="utf-8").splitlines()[0]
        if first_line.startswith("#!"):
            harbor_python = first_line[2:].strip()
            if harbor_python and Path(harbor_python) != Path(sys.executable):
                os.execv(harbor_python, [harbor_python, __file__, *sys.argv[1:]])
    raise


BENCH_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASE_IMAGE = "oragentbench-base:py311-scip"
DEFAULT_SKILLS_DIR_VALUE = "/skills"
PREBUILT_AGENT_IMPORTS = {
    "claude-code": "ORAgentBench.harbor_agents.prebuilt_agents:PrebuiltClaudeCode",
    "codex": "ORAgentBench.harbor_agents.prebuilt_agents:PrebuiltCodex",
    "mini-swe-agent": "ORAgentBench.harbor_agents.prebuilt_agents:PrebuiltMiniSweAgent",
}
PREBUILT_TARGETS = {
    "claude-code": "prebuilt-claude-code",
    "codex": "prebuilt-codex",
    "mini-swe-agent": "prebuilt-mini-swe-agent",
}
VERSION_BUILD_ARGS = {
    "claude-code": "CLAUDE_CODE_VERSION",
    "codex": "CODEX_VERSION",
    "mini-swe-agent": "MINI_SWE_AGENT_VERSION",
}
CLAUDE_CODE_ATTRIBUTION_HEADER_ENV = "CLAUDE_CODE_ATTRIBUTION_HEADER"
PROXY_ENV_KEYS = ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy")
HARBOR_CONTAINER_RE = re.compile(r"__[A-Za-z0-9]+-main-1$")
HARBOR_NETWORK_RE = re.compile(r"__[A-Za-z0-9]+_default$")
PRESERVED_FAILED_TRIAL_EXCEPTION_TYPES = {"AgentTimeoutError", "VerifierTimeoutError"}
DEFAULT_FAILED_TRIAL_REWARDS = {"quality": 0.0, "feasibility": 0.0, "reward": 0.0}


def parse_args() -> tuple[argparse.Namespace, list[str]]:
    parser = argparse.ArgumentParser(
        description="Pre-build a Harbor agent into the ORAgentBench base image, then run harbor."
    )
    parser.add_argument("-c", "--config", required=True, type=Path, help="Harbor job YAML config.")
    parser.add_argument("--dry-run", action="store_true", help="Print the transformed config and commands only.")
    parser.add_argument(
        "--skip-build",
        action="store_true",
        help="Reuse an existing prebuilt image, pull a configured remote image if needed, or build as a fallback.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume the existing Harbor job at jobs_dir/job_name instead of starting a new job.",
    )
    parser.add_argument(
        "--cleanup-before-resume",
        action="store_true",
        help=(
            "Before --resume, clean orphan Harbor containers/networks, fix job directory ownership, "
            "and remove incomplete trial directories. Refuses to run if another Harbor process is active."
        ),
    )
    return parser.parse_known_args()


def normalize_agent_name(name: str | None) -> str:
    if not name:
        raise ValueError("pre_build requires an agent name in pre_build.agent or agents[0].name")
    normalized = name.strip().lower().replace("_", "-")
    aliases = {
        "claude": "claude-code",
        "claude-code": "claude-code",
        "claude-code-cli": "claude-code",
        "claude_code": "claude-code",
        "codex": "codex",
        "codex-cli": "codex",
        "mini-swe": "mini-swe-agent",
        "mini-swe-agent": "mini-swe-agent",
        "mini_swe_agent": "mini-swe-agent",
    }
    agent = aliases.get(normalized, normalized)
    if agent not in PREBUILT_AGENT_IMPORTS:
        supported = ", ".join(sorted(PREBUILT_AGENT_IMPORTS))
        raise ValueError(f"pre_build currently supports only: {supported}. Got: {name!r}")
    return agent


def load_config(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a YAML mapping")
    return data


def parse_pre_build(raw: Any) -> dict[str, Any]:
    if raw in (None, False):
        return {"enabled": False}
    if raw is True:
        return {"enabled": True}
    if isinstance(raw, dict):
        config = dict(raw)
        config.setdefault("enabled", True)
        return config
    raise ValueError("pre_build must be either a boolean or a mapping")


def default_skill_dirs() -> list[Path]:
    grouped_base = BENCH_ROOT / "skills" / "base-Skills"
    if grouped_base.is_dir():
        return [grouped_base]
    return [BENCH_ROOT / "skills"]


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on"}
    return bool(value)


def parse_skills_config(raw: Any) -> dict[str, Any]:
    if raw is False:
        return {"mode": "empty", "enabled": False}
    if raw in (None, True):
        return {
            "mode": "load",
            "enabled": True,
            "dirs": default_skill_dirs(),
            "environment_skills_dir": DEFAULT_SKILLS_DIR_VALUE,
        }
    if isinstance(raw, (str, os.PathLike)):
        return {
            "mode": "load",
            "enabled": True,
            "dirs": [Path(os.path.expandvars(str(raw))).expanduser()],
            "environment_skills_dir": DEFAULT_SKILLS_DIR_VALUE,
        }
    if isinstance(raw, list):
        return {
            "mode": "load",
            "enabled": True,
            "dirs": [Path(os.path.expandvars(str(item))).expanduser() for item in raw],
            "environment_skills_dir": DEFAULT_SKILLS_DIR_VALUE,
        }
    if isinstance(raw, dict):
        config = dict(raw)
        config.setdefault("enabled", True)
        if not parse_bool(config["enabled"]):
            return {"mode": "empty", "enabled": False}
        dirs = (
            config.get("dirs")
            or config.get("skill_dirs")
            or config.get("source_dirs")
            or config.get("paths")
            or config.get("folders")
        )
        if dirs is None:
            dirs = default_skill_dirs()
        elif isinstance(dirs, (str, os.PathLike)):
            dirs = [Path(os.path.expandvars(str(dirs))).expanduser()]
        elif isinstance(dirs, list):
            dirs = [Path(os.path.expandvars(str(item))).expanduser() for item in dirs]
        else:
            raise ValueError("skills.dirs must be a path or a list of paths")
        return {
            "mode": "load",
            "enabled": True,
            "dirs": dirs,
            "environment_skills_dir": config.get("environment_skills_dir")
            or config.get("container_dir")
            or DEFAULT_SKILLS_DIR_VALUE,
        }
    raise ValueError("skills must be a boolean, path, list of paths, or mapping")


def resolve_repo_path(path: Path) -> Path:
    path = path.expanduser()
    if path.is_absolute():
        return path
    return (BENCH_ROOT.parent / path).resolve()


def has_skill_manifest(path: Path) -> bool:
    return path.is_dir() and (path / "SKILL.md").is_file()


def discover_skill_dirs(source_dirs: list[Path]) -> list[Path]:
    skills_by_name: dict[str, Path] = {}
    for raw_source_dir in source_dirs:
        source_dir = resolve_repo_path(raw_source_dir)
        if not source_dir.exists():
            raise ValueError(f"Skills directory does not exist: {source_dir}")
        if has_skill_manifest(source_dir):
            skill_dirs = [source_dir]
        else:
            skill_dirs = [
                child
                for child in sorted(source_dir.iterdir())
                if has_skill_manifest(child) and not child.name.startswith(".")
            ]
        for skill_dir in skill_dirs:
            skills_by_name[skill_dir.name] = skill_dir
    if not skills_by_name:
        sources = ", ".join(str(resolve_repo_path(path)) for path in source_dirs)
        raise ValueError(f"No skill directories with SKILL.md found under configured sources: {sources}")
    return list(skills_by_name.values())


def copy_skill_dirs(skill_dirs: list[Path], destination: Path) -> None:
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for skill_dir in skill_dirs:
        shutil.copytree(
            skill_dir,
            destination / skill_dir.name,
            symlinks=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
        )


def quote_toml_string(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def set_environment_skills_dir(task_toml: Path, skills_dir_value: str) -> None:
    original = task_toml.read_text(encoding="utf-8")
    lines = original.splitlines()
    target_line = f"skills_dir = {quote_toml_string(skills_dir_value)}"

    env_start = None
    env_end = len(lines)
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped == "[environment]":
            env_start = index
            continue
        if env_start is not None and index > env_start and stripped.startswith("[") and stripped.endswith("]"):
            env_end = index
            break

    if env_start is None:
        lines.extend(["", "[environment]", target_line])
    else:
        for index in range(env_start + 1, env_end):
            if lines[index].strip().startswith("skills_dir"):
                lines[index] = target_line
                break
        else:
            lines.insert(env_start + 1, target_line)

    updated = "\n".join(lines) + "\n"
    if updated != original:
        task_toml.write_text(updated, encoding="utf-8")


def remove_environment_skills_dir(task_toml: Path) -> None:
    original = task_toml.read_text(encoding="utf-8")
    lines = original.splitlines()
    updated_lines: list[str] = []
    in_environment = False
    for line in lines:
        stripped = line.strip()
        if stripped == "[environment]":
            in_environment = True
            updated_lines.append(line)
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            in_environment = False
        if in_environment and stripped.startswith("skills_dir"):
            continue
        updated_lines.append(line)
    updated = "\n".join(updated_lines) + "\n"
    if updated != original:
        task_toml.write_text(updated, encoding="utf-8")


def copy_task_with_skills(task_dir: Path, output_dir: Path, skill_dirs: list[Path], skills_dir_value: str) -> Path:
    output_task = output_dir / task_dir.name
    if output_task.exists():
        shutil.rmtree(output_task)
    shutil.copytree(
        task_dir,
        output_task,
        symlinks=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
    )
    destination = output_task / "environment" / skills_dir_value.lstrip("/")
    copy_skill_dirs(skill_dirs, destination)
    set_environment_skills_dir(output_task / "task.toml", skills_dir_value)
    return output_task


def copy_task_with_empty_skills(task_dir: Path, output_dir: Path) -> Path:
    output_task = output_dir / task_dir.name
    if output_task.exists():
        shutil.rmtree(output_task)
    shutil.copytree(
        task_dir,
        output_task,
        symlinks=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
    )
    destination = output_task / "environment" / "skills"
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True, exist_ok=True)
    remove_environment_skills_dir(output_task / "task.toml")
    return output_task


def selected_dataset_tasks(dataset: dict[str, Any], dataset_path: Path) -> list[Path]:
    tasks_by_name = {
        child.name: child
        for child in sorted(dataset_path.iterdir())
        if child.is_dir() and (child / "task.toml").is_file() and (child / "environment").is_dir()
    }
    requested = dataset.get("task_names")
    excluded = set(dataset.get("exclude_task_names") or [])
    if requested:
        missing = sorted(set(requested) - set(tasks_by_name))
        if missing:
            raise ValueError(f"Unknown dataset task(s) for dynamic skills: {', '.join(missing)}")
        names = [name for name in requested if name not in excluded]
    else:
        names = [name for name in sorted(tasks_by_name) if name not in excluded]
    return [tasks_by_name[name] for name in names]


def apply_dynamic_skills(config: dict[str, Any], skills_config: dict[str, Any]) -> None:
    mode = skills_config.get("mode")
    if mode == "preserve":
        return
    empty_skills = mode == "empty"

    skill_dirs: list[Path] = []
    skills_dir_value = DEFAULT_SKILLS_DIR_VALUE
    if empty_skills:
        print("# dynamic skills: disabled; using temporary task copies with empty skills", flush=True)
    else:
        skill_dirs = discover_skill_dirs(skills_config["dirs"])
        skills_dir_value = str(skills_config["environment_skills_dir"])
    temp_root = Path(tempfile.mkdtemp(prefix="oragentbench-skills-"))
    if not empty_skills:
        print(
            "# dynamic skills: "
            + ", ".join(skill.name for skill in skill_dirs)
            + f" -> temporary task copy {temp_root}",
            flush=True,
        )

    for dataset in config.get("datasets") or []:
        if not isinstance(dataset, dict) or not dataset.get("path"):
            continue
        dataset_path = resolve_repo_path(Path(os.path.expandvars(str(dataset["path"]))).expanduser())
        if not dataset_path.is_dir():
            continue
        selected_tasks = selected_dataset_tasks(dataset, dataset_path)
        if not selected_tasks:
            continue
        output_dataset = temp_root / dataset_path.name
        output_dataset.mkdir(parents=True, exist_ok=True)
        for task_dir in selected_tasks:
            if empty_skills:
                copy_task_with_empty_skills(task_dir, output_dataset)
            else:
                copy_task_with_skills(task_dir, output_dataset, skill_dirs, skills_dir_value)
        dataset["path"] = str(output_dataset)
        dataset["task_names"] = [task.name for task in selected_tasks]
        dataset["exclude_task_names"] = None

    for task in config.get("tasks") or []:
        if not isinstance(task, dict) or not task.get("path"):
            continue
        task_path = resolve_repo_path(Path(os.path.expandvars(str(task["path"]))).expanduser())
        if not task_path.is_dir() or not (task_path / "task.toml").is_file():
            continue
        output_tasks = temp_root / "tasks"
        output_tasks.mkdir(parents=True, exist_ok=True)
        if empty_skills:
            task["path"] = str(copy_task_with_empty_skills(task_path, output_tasks))
        else:
            task["path"] = str(copy_task_with_skills(task_path, output_tasks, skill_dirs, skills_dir_value))


def default_plain_tag(image: str) -> str:
    slash = image.rfind("/")
    colon = image.rfind(":")
    if colon > slash:
        return f"{image[:colon]}:{image[colon + 1:]}-plain"
    return f"{image}:plain"


def default_prebuilt_tag(agent_name: str) -> str:
    return f"harbor-oragentbench-{agent_name}"


def config_string(value: Any, default: str | None = None) -> str | None:
    if value is None:
        return default
    return os.path.expandvars(str(value))


def configured_pull_image(pre_build: dict[str, Any], agent_name: str) -> str | None:
    pull_image = config_string(pre_build.get("pull_image") or pre_build.get("remote_image"))
    if pull_image:
        return pull_image
    prefix = config_string(pre_build.get("pull_prefix")) or os.environ.get("ORAGENTBENCH_PREBUILT_IMAGE_PREFIX")
    if not prefix:
        return None
    return f"{prefix.rstrip('/')}/{default_prebuilt_tag(agent_name)}:latest"


def build_arg_flags(extra_args: dict[str, Any] | None = None) -> list[str]:
    flags: list[str] = []
    for key in PROXY_ENV_KEYS:
        value = os.environ.get(key)
        if value:
            flags.extend(["--build-arg", f"{key}={value}"])
    if extra_args:
        for key, value in extra_args.items():
            if value is None:
                continue
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(key)):
                raise ValueError(f"Invalid docker build arg name: {key!r}")
            flags.extend(["--build-arg", f"{key}={value}"])
    return flags


def run_command(command: list[str], *, dry_run: bool) -> None:
    print("+ " + shlex.join(command), flush=True)
    if dry_run:
        return
    subprocess.run(command, check=True, cwd=BENCH_ROOT.parent)


def run_command_optional(command: list[str], *, dry_run: bool) -> None:
    print("+ " + shlex.join(command), flush=True)
    if dry_run:
        return
    subprocess.run(command, cwd=BENCH_ROOT.parent, check=False)


def docker_image_exists(image: str) -> bool:
    try:
        result = subprocess.run(
            ["docker", "image", "inspect", image],
            cwd=BENCH_ROOT.parent,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except FileNotFoundError as exc:
        raise SystemExit("Could not find `docker` on PATH") from exc
    return result.returncode == 0


def docker_pull_image(image: str, *, attempts: int = 3, retry_delay_sec: float = 5.0) -> bool:
    if attempts < 1:
        raise ValueError("pre_build.pull_attempts must be at least 1")
    if retry_delay_sec < 0:
        raise ValueError("pre_build.pull_retry_delay_sec cannot be negative")

    for attempt in range(1, attempts + 1):
        print("+ " + shlex.join(["docker", "pull", image]), flush=True)
        try:
            result = subprocess.run(
                ["docker", "pull", image],
                cwd=BENCH_ROOT.parent,
                check=False,
            )
        except FileNotFoundError as exc:
            raise SystemExit("Could not find `docker` on PATH") from exc
        if result.returncode == 0:
            return True
        if attempt < attempts:
            print(
                f"docker pull failed (attempt {attempt}/{attempts}); "
                f"retrying in {retry_delay_sec:g} seconds.",
                flush=True,
            )
            time.sleep(retry_delay_sec)
    return False


def ensure_prebuilt_aliases(source_image: str, image_tag: str, base_alias: str | None, *, dry_run: bool) -> None:
    if source_image != image_tag:
        run_command(["docker", "tag", source_image, image_tag], dry_run=dry_run)
    if base_alias and str(base_alias) != image_tag:
        run_command(["docker", "tag", image_tag, str(base_alias)], dry_run=dry_run)


def build_prebuilt_image(
    pre_build: dict[str, Any],
    agent_name: str,
    agent_config: dict[str, Any],
    *,
    dry_run: bool,
    skip_build: bool,
) -> None:
    base_image = config_string(pre_build.get("base_image"), DEFAULT_BASE_IMAGE)
    assert base_image is not None
    image_tag = config_string(pre_build.get("image_tag"), default_prebuilt_tag(agent_name))
    assert image_tag is not None
    base_alias = config_string(pre_build.get("base_alias"), base_image)
    plain_base_image = config_string(pre_build.get("plain_base_image"), default_plain_tag(base_image))
    assert plain_base_image is not None
    pull_image = configured_pull_image(pre_build, agent_name)
    if pull_image is None and "/" in image_tag:
        pull_image = image_tag
    rebuild_base = bool(pre_build.get("rebuild_base", True))
    build_args = dict(pre_build.get("build_args") or {})
    pull_attempts = int(pre_build.get("pull_attempts", 3))
    pull_retry_delay_sec = float(pre_build.get("pull_retry_delay_sec", 5.0))
    build_on_pull_failure = pre_build.get("build_on_pull_failure", True)
    if not isinstance(build_on_pull_failure, bool):
        raise ValueError("pre_build.build_on_pull_failure must be true or false")

    if skip_build:
        if dry_run:
            fallback = "build as a fallback" if build_on_pull_failure else "stop if the pull still fails"
            print(
                f"# --skip-build set: would reuse {image_tag}, try pulling "
                f"{pull_image or '<none configured>'} up to {pull_attempts} time(s), then {fallback}.",
                flush=True,
            )
            return
        if docker_image_exists(image_tag):
            print(f"Found prebuilt image {image_tag}; skipping docker build.", flush=True)
            ensure_prebuilt_aliases(image_tag, image_tag, base_alias, dry_run=dry_run)
            return
        if pull_image:
            print(f"Prebuilt image {image_tag} was not found locally; trying to pull {pull_image}.", flush=True)
            if docker_pull_image(
                pull_image,
                attempts=pull_attempts,
                retry_delay_sec=pull_retry_delay_sec,
            ):
                ensure_prebuilt_aliases(pull_image, image_tag, base_alias, dry_run=dry_run)
                return
            if not build_on_pull_failure:
                raise SystemExit(
                    f"Could not pull {pull_image} after {pull_attempts} attempt(s); "
                    "refusing to build locally because pre_build.build_on_pull_failure is false."
                )
            print(f"Could not pull {pull_image}; building {image_tag} locally.", flush=True)
        else:
            if not build_on_pull_failure:
                raise SystemExit(
                    f"Prebuilt image {image_tag} was not found locally, no pull image is configured, "
                    "and pre_build.build_on_pull_failure is false."
                )
            print(f"Prebuilt image {image_tag} was not found locally and no pull image is configured.", flush=True)

    version = (agent_config.get("kwargs") or {}).get("version")
    if version:
        build_args[VERSION_BUILD_ARGS[agent_name]] = version

    if rebuild_base:
        run_command(
            [
                "docker",
                "build",
                "-f",
                str(BENCH_ROOT / "docker" / "base" / "Dockerfile"),
                "-t",
                plain_base_image,
                str(BENCH_ROOT),
            ],
            dry_run=dry_run,
        )
        from_image = plain_base_image
    else:
        from_image = config_string(pre_build.get("from_image"), base_image)
        assert from_image is not None

    command = [
        "docker",
        "build",
        "-f",
        str(BENCH_ROOT / "docker" / "prebuilt_agents" / "Dockerfile"),
        "--target",
        PREBUILT_TARGETS[agent_name],
        "--build-arg",
        f"BASE_IMAGE={from_image}",
        *build_arg_flags(build_args),
        "-t",
        image_tag,
        str(BENCH_ROOT),
    ]
    run_command(command, dry_run=dry_run)
    if base_alias and str(base_alias) != image_tag:
        run_command(["docker", "tag", image_tag, str(base_alias)], dry_run=dry_run)


def ensure_claude_code_env(agent: dict[str, Any]) -> None:
    env = agent.setdefault("env", {})
    if env is None:
        env = {}
        agent["env"] = env
    if not isinstance(env, dict):
        raise ValueError("Claude Code agent env must be a mapping")
    env[CLAUDE_CODE_ATTRIBUTION_HEADER_ENV] = "0"


def rewrite_agents_for_prebuild(config: dict[str, Any], pre_build: dict[str, Any]) -> str:
    agents = config.get("agents")
    if not isinstance(agents, list) or not agents:
        raise ValueError("pre_build requires a non-empty agents list in the Harbor config")

    configured_agent = pre_build.get("agent")
    agent_name = normalize_agent_name(configured_agent or agents[0].get("name"))

    for agent in agents:
        if not isinstance(agent, dict):
            raise ValueError("Each agents entry must be a mapping")
        current = normalize_agent_name(agent.get("name") or configured_agent)
        if current != agent_name:
            raise ValueError(
                "A pre-built job can currently contain only one supported agent type. "
                f"Found both {agent_name!r} and {current!r}."
            )
        if current == "claude-code":
            ensure_claude_code_env(agent)
        agent["name"] = None
        agent["import_path"] = PREBUILT_AGENT_IMPORTS[agent_name]

    return agent_name


def write_temp_config(config: dict[str, Any], source_path: Path) -> Path:
    temp_dir = Path(tempfile.mkdtemp(prefix="oragentbench-prebuild-"))
    temp_path = temp_dir / source_path.name
    temp_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return temp_path


def resolve_job_path(config: dict[str, Any]) -> Path:
    job_name = config_string(config.get("job_name"))
    if not job_name:
        raise ValueError("--resume requires job_name in the Harbor config so the existing job directory can be found")
    jobs_dir = config_string(config.get("jobs_dir"), "jobs")
    assert jobs_dir is not None
    jobs_path = Path(jobs_dir).expanduser()
    if not jobs_path.is_absolute():
        jobs_path = BENCH_ROOT.parent / jobs_path
    return (jobs_path / job_name).resolve()


def list_command_lines() -> list[tuple[int, str]]:
    result = subprocess.run(
        ["ps", "-eo", "pid=,args="],
        cwd=BENCH_ROOT.parent,
        check=True,
        capture_output=True,
        text=True,
    )
    processes: list[tuple[int, str]] = []
    for raw_line in result.stdout.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        pid_text, _, command = line.partition(" ")
        try:
            pid = int(pid_text)
        except ValueError:
            continue
        processes.append((pid, command))
    return processes


def active_harbor_processes() -> list[str]:
    current_pid = os.getpid()
    current_parent_pid = os.getppid()
    markers = (
        "harbor job resume",
        "harbor run",
        "run_harbor_prebuild.py",
        "docker compose --project-name",
        "docker-compose --project-name",
    )
    active: list[str] = []
    for pid, command in list_command_lines():
        if pid in {current_pid, current_parent_pid}:
            continue
        if any(marker in command for marker in markers):
            active.append(f"{pid} {command}")
    return active


def docker_names(command: list[str], pattern: re.Pattern[str]) -> list[str]:
    try:
        result = subprocess.run(
            command,
            cwd=BENCH_ROOT.parent,
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise SystemExit("Could not find `docker` on PATH") from exc
    return sorted(name for name in result.stdout.splitlines() if pattern.search(name))


def count_planned_trials(job_config: dict[str, Any], job_result: dict[str, Any] | None) -> int:
    n_attempts = int(job_config.get("n_attempts") or 1)
    n_agents = len(job_config.get("agents") or [])
    n_tasks = len(job_config.get("tasks") or [])

    for dataset in job_config.get("datasets") or []:
        dataset_path = dataset.get("path") if isinstance(dataset, dict) else None
        if not dataset_path:
            continue
        path = Path(os.path.expandvars(str(dataset_path))).expanduser()
        if not path.is_absolute():
            path = BENCH_ROOT.parent / path
        if path.is_dir():
            n_tasks += sum(1 for child in path.iterdir() if child.is_dir() and (child / "task.toml").is_file())

    if n_agents and n_tasks:
        return n_attempts * n_agents * n_tasks
    if job_result and isinstance(job_result.get("n_total_trials"), int):
        return int(job_result["n_total_trials"])
    return 0


def evals_key_for_trial(trial_result: dict[str, Any]) -> str:
    agent_info = trial_result.get("agent_info") or {}
    agent_name = agent_info.get("name") or "unknown-agent"
    model_info = agent_info.get("model_info") or {}
    model_name = model_info.get("name")
    dataset_name = trial_result.get("source") or "adhoc"
    if model_name:
        return f"{agent_name}__{model_name}__{dataset_name}"
    return f"{agent_name}__{dataset_name}"


def aggregate_reward_metrics(rewards_list: list[dict[str, Any]]) -> dict[str, Any]:
    totals: dict[str, float] = defaultdict(float)
    counts: dict[str, int] = defaultdict(int)
    minima: dict[str, float] = {}
    maxima: dict[str, float] = {}
    for rewards in rewards_list:
        for key, value in rewards.items():
            if not isinstance(value, (int, float)):
                continue
            number = float(value)
            totals[key] += number
            counts[key] += 1
            minima[key] = number if key not in minima else min(minima[key], number)
            maxima[key] = number if key not in maxima else max(maxima[key], number)

    metrics: dict[str, Any] = {"count": len(rewards_list)}
    for key in sorted(totals):
        metrics[key] = totals[key] / counts[key]
        metrics[f"{key}_count"] = counts[key]
        metrics[f"{key}_min"] = minima[key]
        metrics[f"{key}_max"] = maxima[key]
    if "feasibility" in metrics and "quality" in metrics:
        metrics["multi_reward_total"] = metrics["feasibility"] + metrics["quality"]
        metrics["multi_reward_mean"] = metrics["multi_reward_total"] / 3.0
    return metrics


def trial_exception_infos(trial_result: dict[str, Any]) -> list[dict[str, Any]]:
    infos: list[dict[str, Any]] = []
    exception_info = trial_result.get("exception_info")
    if isinstance(exception_info, dict):
        infos.append(exception_info)

    step_results = trial_result.get("step_results")
    if isinstance(step_results, list):
        for step in step_results:
            if not isinstance(step, dict):
                continue
            step_exception_info = step.get("exception_info")
            if isinstance(step_exception_info, dict):
                infos.append(step_exception_info)
    return infos


def is_preserved_failed_trial_exception(exception_info: dict[str, Any]) -> bool:
    return exception_info.get("exception_type") in PRESERVED_FAILED_TRIAL_EXCEPTION_TYPES


def should_remove_failed_trial(trial_result: dict[str, Any]) -> bool:
    infos = trial_exception_infos(trial_result)
    if not infos:
        return False
    return any(not is_preserved_failed_trial_exception(info) for info in infos)


def preserved_failed_trials_from_summary(job_result: dict[str, Any]) -> dict[str, str]:
    preserved: dict[str, str] = {}
    stats = job_result.get("stats")
    if not isinstance(stats, dict):
        return preserved
    evals = stats.get("evals")
    if not isinstance(evals, dict):
        return preserved

    for eval_stats in evals.values():
        if not isinstance(eval_stats, dict):
            continue
        exception_stats = eval_stats.get("exception_stats")
        if not isinstance(exception_stats, dict):
            continue
        for exception_type, trial_names in exception_stats.items():
            if exception_type not in PRESERVED_FAILED_TRIAL_EXCEPTION_TYPES:
                continue
            if not isinstance(trial_names, list):
                continue
            for trial_name in trial_names:
                if isinstance(trial_name, str):
                    preserved.setdefault(trial_name, exception_type)
    return preserved


def task_id_from_trial_config(trial_config: dict[str, Any]) -> dict[str, Any]:
    task = trial_config.get("task")
    if not isinstance(task, dict):
        return {}
    if task.get("git_url"):
        return {
            "git_url": task.get("git_url"),
            "git_commit_id": task.get("git_commit_id"),
            "path": task.get("path"),
        }
    if task.get("name"):
        task_id: dict[str, Any] = {"name": task.get("name")}
        if task.get("ref"):
            task_id["ref"] = task.get("ref")
        return task_id
    if task.get("path"):
        return {"path": task.get("path")}
    return {}


def task_name_from_trial_config(trial_config: dict[str, Any]) -> str:
    task = trial_config.get("task")
    if not isinstance(task, dict):
        return "unknown-task"
    if task.get("name"):
        return str(task["name"])
    if task.get("path"):
        return f"oragentbench/{Path(str(task['path'])).name}"
    return "unknown-task"


def agent_info_from_trial_config(trial_config: dict[str, Any]) -> dict[str, Any]:
    agent = trial_config.get("agent")
    if not isinstance(agent, dict):
        return {"name": "unknown-agent", "version": "unknown", "model_info": None}
    agent_name = agent.get("name")
    import_path = str(agent.get("import_path") or "")
    if not agent_name and "PrebuiltClaudeCode" in import_path:
        agent_name = "claude-code"
    elif not agent_name and "PrebuiltCodex" in import_path:
        agent_name = "codex"
    elif not agent_name and "PrebuiltMiniSweAgent" in import_path:
        agent_name = "mini-swe-agent"
    model_name = agent.get("model_name")
    return {
        "name": agent_name or "unknown-agent",
        "version": "unknown",
        "model_info": {"name": model_name, "provider": None} if model_name else None,
    }


def synthetic_preserved_failed_trial_result(
    trial_dir: Path,
    trial_config: dict[str, Any],
    exception_type: str,
) -> dict[str, Any]:
    now = datetime.now().isoformat()
    task = trial_config.get("task")
    source = task.get("source") if isinstance(task, dict) else None
    exception_info = {
        "exception_type": exception_type,
        "exception_message": (
            f"{exception_type} preserved from the previous top-level job summary "
            "during cleanup-before-resume."
        ),
        "exception_traceback": "",
        "occurred_at": now,
    }
    return {
        "id": str(uuid4()),
        "task_name": task_name_from_trial_config(trial_config),
        "trial_name": trial_config.get("trial_name") or trial_dir.name,
        "trial_uri": trial_dir.resolve().as_uri(),
        "task_id": task_id_from_trial_config(trial_config),
        "source": source or "adhoc",
        "task_checksum": "",
        "config": trial_config,
        "agent_info": agent_info_from_trial_config(trial_config),
        "agent_result": None,
        "verifier_result": {"rewards": dict(DEFAULT_FAILED_TRIAL_REWARDS)},
        "exception_info": exception_info,
        "started_at": now,
        "finished_at": now,
        "environment_setup": None,
        "agent_setup": None,
        "agent_execution": None,
        "verifier": None,
        "step_results": [],
    }


def ensure_preserved_failed_trial_result(
    trial_dir: Path,
    exception_type: str,
    *,
    dry_run: bool,
    overwrite_bad_result: bool = False,
) -> bool:
    result_path = trial_dir / "result.json"
    config_path = trial_dir / "config.json"
    if result_path.is_file() and not overwrite_bad_result:
        return True
    if not config_path.is_file():
        print(
            "# Cannot preserve "
            + shlex.quote(str(trial_dir))
            + " as "
            + exception_type
            + ": missing config.json and result.json.",
            flush=True,
        )
        return False

    print(
        "+ synthesize preserved "
        + exception_type
        + " result.json for "
        + shlex.quote(str(trial_dir)),
        flush=True,
    )
    if dry_run:
        return True

    trial_config = json.loads(config_path.read_text(encoding="utf-8"))
    if result_path.exists():
        backup_path = result_path.with_name(
            f"result.json.bak-invalid-before-cleanup-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        )
        shutil.copy2(result_path, backup_path)
    trial_result = synthetic_preserved_failed_trial_result(
        trial_dir,
        trial_config,
        exception_type,
    )
    result_path.write_text(
        json.dumps(trial_result, indent=4, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    return True


def sync_job_result_summary(job_path: Path, *, dry_run: bool) -> None:
    result_path = job_path / "result.json"
    config_path = job_path / "config.json"
    if not result_path.is_file() or not config_path.is_file():
        return

    job_result = json.loads(result_path.read_text(encoding="utf-8"))
    job_config = json.loads(config_path.read_text(encoding="utf-8"))
    trial_results: list[dict[str, Any]] = []
    for child in sorted(job_path.iterdir()):
        trial_result_path = child / "result.json"
        if not child.is_dir() or not trial_result_path.is_file():
            continue
        trial_results.append(json.loads(trial_result_path.read_text(encoding="utf-8")))

    n_total_trials = count_planned_trials(job_config, job_result)
    n_completed_trials = len(trial_results)
    n_errored_trials = 0
    n_cancelled_trials = 0
    evals: dict[str, dict[str, Any]] = {}
    rewards_by_eval: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for trial_result in trial_results:
        key = evals_key_for_trial(trial_result)
        eval_stats = evals.setdefault(
            key,
            {
                "n_trials": 0,
                "n_errors": 0,
                "metrics": [],
                "pass_at_k": {},
                "reward_stats": {},
                "exception_stats": {},
            },
        )

        verifier_result = trial_result.get("verifier_result") or {}
        rewards = verifier_result.get("rewards")
        if isinstance(rewards, dict):
            eval_stats["n_trials"] += 1
            rewards_by_eval[key].append(rewards)
            for reward_name, reward_value in rewards.items():
                reward_stats = eval_stats["reward_stats"].setdefault(reward_name, {})
                reward_stats.setdefault(str(reward_value), []).append(trial_result.get("trial_name") or trial_result.get("id"))

        exception_infos = trial_exception_infos(trial_result)
        if exception_infos:
            eval_stats["n_errors"] += 1
            n_errored_trials += 1
            if any(info.get("exception_type") == "CancelledError" for info in exception_infos):
                n_cancelled_trials += 1

        for exception_info in exception_infos:
            exception_type = exception_info.get("exception_type") or "Exception"
            eval_stats["exception_stats"].setdefault(exception_type, []).append(
                trial_result.get("trial_name") or trial_result.get("id")
            )

    for key, rewards_list in rewards_by_eval.items():
        evals[key]["metrics"] = [aggregate_reward_metrics(rewards_list)]

    stats = {
        "n_completed_trials": n_completed_trials,
        "n_errored_trials": n_errored_trials,
        "n_running_trials": 0,
        "n_pending_trials": max(n_total_trials - n_completed_trials, 0),
        "n_cancelled_trials": n_cancelled_trials,
        "n_retries": (job_result.get("stats") or {}).get("n_retries", 0),
        "evals": evals,
        "n_input_tokens": None,
        "n_cache_tokens": None,
        "n_output_tokens": None,
        "cost_usd": None,
    }
    synced = {
        "id": job_result["id"],
        "started_at": job_result.get("started_at") or datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
        "finished_at": None,
        "n_total_trials": n_total_trials,
        "stats": stats,
    }

    backup_path = result_path.with_name(f"result.json.bak-before-cleanup-{datetime.now().strftime('%Y%m%d%H%M%S')}")
    print("+ sync " + shlex.quote(str(result_path)) + " from existing trial result.json files", flush=True)
    print("+ cp " + shlex.quote(str(result_path)) + " " + shlex.quote(str(backup_path)), flush=True)
    if dry_run:
        return
    shutil.copy2(result_path, backup_path)
    result_path.write_text(json.dumps(synced, indent=4, sort_keys=False) + "\n", encoding="utf-8")


def cleanup_resume_state(job_path: Path, *, dry_run: bool) -> None:
    if not job_path.exists():
        raise SystemExit(f"Could not find existing Harbor job directory: {job_path}")
    if not (job_path / "config.json").is_file():
        raise SystemExit(f"Could not find existing Harbor job config: {job_path / 'config.json'}")

    job_result_path = job_path / "result.json"
    preserved_summary_failures: dict[str, str] = {}
    if job_result_path.is_file():
        try:
            preserved_summary_failures = preserved_failed_trials_from_summary(
                json.loads(job_result_path.read_text(encoding="utf-8"))
            )
        except json.JSONDecodeError:
            preserved_summary_failures = {}

    active = active_harbor_processes()
    if active:
        details = "\n".join(f"  {line}" for line in active[:12])
        raise SystemExit(
            "--cleanup-before-resume refuses to run while Harbor or docker compose processes are active:\n"
            f"{details}\nStop the running job first, then retry cleanup."
        )

    containers = docker_names(["docker", "ps", "-a", "--format", "{{.Names}}"], HARBOR_CONTAINER_RE)
    if containers:
        run_command(["docker", "rm", "-f", *containers], dry_run=dry_run)
    else:
        print("# No orphan Harbor trial containers found.", flush=True)

    networks = docker_names(["docker", "network", "ls", "--format", "{{.Name}}"], HARBOR_NETWORK_RE)
    if networks:
        run_command_optional(["docker", "network", "rm", *networks], dry_run=dry_run)
    else:
        print("# No orphan Harbor trial networks found.", flush=True)

    run_command(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{job_path}:/job",
            DEFAULT_BASE_IMAGE,
            "chown",
            "-R",
            f"{os.getuid()}:{os.getgid()}",
            "/job",
        ],
        dry_run=dry_run,
    )

    lock_path = job_path / "lock.json"
    if lock_path.exists():
        print("+ rm -f " + shlex.quote(str(lock_path)), flush=True)
        if not dry_run:
            lock_path.unlink()
    else:
        print("# No stale lock.json found.", flush=True)

    stale_trial_dirs: list[Path] = []
    for child in sorted(job_path.iterdir()):
        if not child.is_dir():
            continue
        result_path = child / "result.json"
        exception_path = child / "exception.txt"
        preserved_exception_type = preserved_summary_failures.get(child.name)
        if not result_path.is_file():
            if preserved_exception_type and ensure_preserved_failed_trial_result(
                child,
                preserved_exception_type,
                dry_run=dry_run,
            ):
                continue
            stale_trial_dirs.append(child)
            continue
        try:
            trial_result = json.loads(result_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            if preserved_exception_type and ensure_preserved_failed_trial_result(
                child,
                preserved_exception_type,
                dry_run=dry_run,
                overwrite_bad_result=True,
            ):
                continue
            stale_trial_dirs.append(child)
            continue
        if should_remove_failed_trial(trial_result):
            stale_trial_dirs.append(child)
            continue
        if exception_path.is_file() and not trial_exception_infos(trial_result):
            stale_trial_dirs.append(child)

    for trial_dir in stale_trial_dirs:
        print("+ rm -rf " + shlex.quote(str(trial_dir)), flush=True)
        if not dry_run:
            shutil.rmtree(trial_dir)
    if not stale_trial_dirs:
        print("# No failed or incomplete trial directories found.", flush=True)

    sync_job_result_summary(job_path, dry_run=dry_run)


def main() -> int:
    args, harbor_args = parse_args()
    config_path = args.config.expanduser().resolve()
    config = load_config(config_path)
    pre_build = parse_pre_build(config.pop("pre_build", False))
    skills_config = parse_skills_config(config.pop("skills", None))

    if args.cleanup_before_resume:
        if not args.resume:
            raise SystemExit("--cleanup-before-resume can only be used together with --resume")
        cleanup_resume_state(resolve_job_path(config), dry_run=args.dry_run)

    if pre_build["enabled"]:
        agent_name = rewrite_agents_for_prebuild(config, pre_build)
        build_prebuilt_image(
            pre_build,
            agent_name,
            config["agents"][0],
            dry_run=args.dry_run,
            skip_build=args.skip_build,
        )

    if not args.resume:
        apply_dynamic_skills(config, skills_config)
    elif skills_config["enabled"]:
        print("# --resume uses the existing Harbor job config; dynamic skills are not reapplied.", flush=True)

    temp_config = write_temp_config(config, config_path)
    if args.dry_run:
        print(f"\n# Transformed Harbor config: {temp_config}")
        print(temp_config.read_text(encoding="utf-8"))

    harbor = shutil.which("harbor")
    if harbor is None:
        if args.dry_run:
            harbor = "harbor"
        else:
            raise SystemExit("Could not find `harbor` on PATH")

    if args.resume:
        job_path = resolve_job_path(config)
        if not args.dry_run and not (job_path / "config.json").is_file():
            raise SystemExit(f"Could not find existing Harbor job config: {job_path / 'config.json'}")
        command = [harbor, "job", "resume", "--job-path", str(job_path), *harbor_args]
    else:
        command = [harbor, "run", "-c", str(temp_config), *harbor_args]
    print("+ " + shlex.join(command), flush=True)
    if args.dry_run:
        return 0
    return subprocess.run(command, cwd=BENCH_ROOT.parent).returncode


if __name__ == "__main__":
    raise SystemExit(main())
