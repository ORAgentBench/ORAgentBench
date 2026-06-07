#!/usr/bin/env python3
from __future__ import annotations

import argparse
import fnmatch
import shutil
import tempfile
from pathlib import Path


BENCH_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_HARBOR_DIR = BENCH_ROOT / "harbor_tasks"
SOURCE_ROOT = BENCH_ROOT / "source"


def discover_harbor_tasks(harbor_dir: Path, requested: list[str] | None) -> list[str]:
    tasks = [
        path.name
        for path in sorted(harbor_dir.iterdir() if harbor_dir.exists() else [])
        if path.is_dir() and (path / "task.toml").exists() and (path / "environment" / "app").is_dir()
    ]
    if not requested:
        return tasks

    available = set(tasks)
    missing = sorted(set(requested) - available)
    if missing:
        raise SystemExit(
            f"Unknown Harbor task(s): {', '.join(missing)}\n"
            f"Available tasks: {', '.join(tasks)}"
        )
    return [name for name in requested if name in available]


def ignore_common(src: str, names: list[str]) -> set[str]:
    return {
        name
        for name in names
        if name in {"__pycache__", ".DS_Store", "result"}
        or fnmatch.fnmatch(name, "*.pyc")
    }


def ignore_public_app(src: str, names: list[str]) -> set[str]:
    ignored = ignore_common(src, names)
    source_path = Path(src)
    if source_path.name == "submissions":
        ignored.update(name for name in names if not name.startswith("solution_template."))
    return ignored


def replace_tree(src: Path, dst: Path, dry_run: bool, ignore=None) -> None:
    if dry_run:
        print(f"would replace {dst} from {src}")
        return
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, ignore=ignore)


def replace_public_app(src: Path, dst: Path, dry_run: bool) -> None:
    preserved_source = dst / "data" / "source"
    harbor_source = src / "data" / "source"
    should_preserve_source_notes = preserved_source.exists() and not harbor_source.exists()
    if dry_run:
        print(f"would replace {dst} from {src}")
        if should_preserve_source_notes:
            print(f"would preserve existing source-only notes at {preserved_source}")
        return

    with tempfile.TemporaryDirectory(prefix="orclaw_source_mirror_") as tmp_dir:
        backup = Path(tmp_dir) / "source"
        if should_preserve_source_notes:
            shutil.copytree(preserved_source, backup, ignore=ignore_common)
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, ignore=ignore_public_app)
        if backup.exists():
            target = dst / "data" / "source"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(backup, target)


def copy_file(src: Path, dst: Path, dry_run: bool) -> None:
    if not src.exists():
        return
    if dry_run:
        print(f"would copy {src} -> {dst}")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def copy_solution_python_files(solution_dir: Path, scripts_dir: Path, dry_run: bool) -> None:
    if not solution_dir.exists():
        return
    for src in sorted(solution_dir.glob("*.py")):
        if src.name in {"evaluate_solution.py", "solve_reference.py", "scip_compat.py"}:
            continue
        copy_file(src, scripts_dir / src.name, dry_run)


def sync_single_task(task_name: str, harbor_dir: Path, dry_run: bool) -> None:
    task_dir = harbor_dir / task_name
    app_dir = task_dir / "environment" / "app"
    tests_dir = task_dir / "tests"
    solution_dir = task_dir / "solution"
    source_agent_dir = SOURCE_ROOT / "agent_envs" / task_name
    source_eval_dir = SOURCE_ROOT / "evals" / task_name
    source_scripts_dir = source_eval_dir / "scripts"

    replace_public_app(app_dir, source_agent_dir, dry_run)
    if dry_run:
        print(f"would ensure {source_scripts_dir}")
    else:
        source_scripts_dir.mkdir(parents=True, exist_ok=True)

    copy_file(tests_dir / "evaluate_solution.py", source_scripts_dir / "evaluate_solution.py", dry_run)
    copy_file(solution_dir / "solve_reference.py", source_scripts_dir / "solve_reference.py", dry_run)
    copy_solution_python_files(solution_dir, source_scripts_dir, dry_run)
    copy_file(tests_dir / "reference_metrics.json", source_eval_dir / "reference_metrics.json", dry_run)
    copy_file(task_dir / "task.toml", source_eval_dir / "harbor_task.toml", dry_run)
    copy_file(task_dir / "instruction.md", source_eval_dir / "harbor_instruction.md", dry_run)

    steps_dir = task_dir / "steps"
    if steps_dir.exists():
        replace_tree(steps_dir, source_eval_dir / "steps", dry_run, ignore=ignore_common)

    action = "dry-run" if dry_run else "synced"
    print(f"{action} {task_name}: harbor_tasks/{task_name} -> source mirror")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Mirror runnable Harbor tasks back into source/ as archival source copies. "
            "The Harbor task remains the editable benchmark package."
        )
    )
    parser.add_argument("--harbor-dir", type=Path, default=DEFAULT_HARBOR_DIR)
    parser.add_argument("--tasks", nargs="*", default=None)
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    harbor_dir = args.harbor_dir if args.harbor_dir.is_absolute() else BENCH_ROOT / args.harbor_dir
    tasks = discover_harbor_tasks(harbor_dir, args.tasks)
    for task_name in tasks:
        sync_single_task(task_name, harbor_dir, args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
