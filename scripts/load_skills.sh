#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BENCH_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

tasks_dir="${BENCH_ROOT}/harbor_tasks"
environment_skills_dir="/skills"
dry_run=0
declare -a skills_dirs=()
declare -a requested_tasks=()

if [[ -d "${BENCH_ROOT}/skills/base-Skills" ]]; then
  skills_dirs+=("${BENCH_ROOT}/skills/base-Skills")
else
  skills_dirs+=("${BENCH_ROOT}/skills")
fi

usage() {
  cat <<'EOF'
Usage: load_skills.sh [options]

Options:
  --skills-dir PATH             Skill collection directory. May be repeated; later
                                directories override same-named skills.
  --tasks-dir PATH              Harbor tasks directory. Defaults to harbor_tasks.
  --tasks TASK [TASK ...]       Task names. Defaults to every Harbor task.
  --environment-skills-dir DIR  Container skills_dir value. Defaults to /skills.
  --dry-run                     Print actions without writing.
  -h, --help                    Show this help.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --skills-dir)
      [[ $# -ge 2 ]] || { echo "--skills-dir requires a path" >&2; exit 2; }
      if [[ ${#skills_dirs[@]} -eq 1 && "${skills_dirs[0]}" == "${BENCH_ROOT}/skills"* ]]; then
        skills_dirs=()
      fi
      skills_dirs+=("$2")
      shift 2
      ;;
    --tasks-dir)
      [[ $# -ge 2 ]] || { echo "--tasks-dir requires a path" >&2; exit 2; }
      tasks_dir="$2"
      shift 2
      ;;
    --tasks)
      shift
      while [[ $# -gt 0 && "$1" != --* ]]; do
        requested_tasks+=("$1")
        shift
      done
      ;;
    --environment-skills-dir)
      [[ $# -ge 2 ]] || { echo "--environment-skills-dir requires a value" >&2; exit 2; }
      environment_skills_dir="$2"
      shift 2
      ;;
    --dry-run)
      dry_run=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

quote_toml_string() {
  local value="$1"
  value="${value//\\/\\\\}"
  value="${value//\"/\\\"}"
  printf '"%s"' "$value"
}

set_environment_skills_dir() {
  local task_toml="$1"
  local value="$2"
  local quoted
  quoted="$(quote_toml_string "$value")"
  local tmp
  tmp="$(mktemp)"

  awk -v target="skills_dir = ${quoted}" '
    BEGIN { in_env = 0; saw_env = 0; wrote = 0 }
    /^\[environment\][[:space:]]*$/ {
      print
      print target
      in_env = 1
      saw_env = 1
      wrote = 1
      next
    }
    /^\[[^]]+\][[:space:]]*$/ {
      in_env = 0
    }
    in_env && /^[[:space:]]*skills_dir[[:space:]]*=/ {
      next
    }
    { print }
    END {
      if (!saw_env) {
        print ""
        print "[environment]"
        print target
      }
    }
  ' "$task_toml" > "$tmp"

  if [[ "${dry_run}" -eq 1 ]]; then
    rm -f "$tmp"
  else
    mv "$tmp" "$task_toml"
  fi
}

collect_skill_dirs() {
  local source_dir child
  for source_dir in "${skills_dirs[@]}"; do
    [[ -d "$source_dir" ]] || { echo "Skills directory does not exist: $source_dir" >&2; exit 1; }
    if [[ -f "${source_dir}/SKILL.md" ]]; then
      printf '%s\n' "$source_dir"
      continue
    fi
    for child in "${source_dir}"/*; do
      [[ -d "$child" && -f "${child}/SKILL.md" ]] || continue
      printf '%s\n' "$child"
    done
  done
}

replace_skills() {
  local task_dir="$1"
  local destination="${task_dir}/environment/${environment_skills_dir#/}"
  local skill_dir skill_name skill_list

  skill_list="$(mktemp)"
  collect_skill_dirs > "$skill_list"
  if [[ ! -s "$skill_list" ]]; then
    echo "No skill directories with SKILL.md found under configured sources: ${skills_dirs[*]}" >&2
    rm -f "$skill_list"
    exit 1
  fi

  if [[ "${dry_run}" -eq 1 ]]; then
    echo "would replace skills -> ${destination}"
  else
    rm -rf "$destination"
    mkdir -p "$destination"
  fi

  while IFS= read -r skill_dir; do
    skill_name="$(basename "$skill_dir")"
    if [[ "${dry_run}" -eq 1 ]]; then
      echo "would copy ${skill_dir} -> ${destination}/${skill_name}"
    else
      rm -rf "${destination}/${skill_name}"
      cp -a "$skill_dir" "${destination}/${skill_name}"
      find "${destination}/${skill_name}" \( -name __pycache__ -o -name '*.pyc' -o -name .DS_Store \) -prune -exec rm -rf {} +
    fi
  done < "$skill_list"
  rm -f "$skill_list"

  set_environment_skills_dir "${task_dir}/task.toml" "$environment_skills_dir"
}

[[ -d "$tasks_dir" ]] || { echo "Tasks directory does not exist: $tasks_dir" >&2; exit 1; }

declare -a tasks=()
if [[ ${#requested_tasks[@]} -gt 0 ]]; then
  for task in "${requested_tasks[@]}"; do
    [[ -f "${tasks_dir}/${task}/task.toml" && -d "${tasks_dir}/${task}/environment" ]] || {
      echo "Unknown task: $task" >&2
      exit 1
    }
    tasks+=("${tasks_dir}/${task}")
  done
else
  for task_dir in "${tasks_dir}"/*; do
    [[ -f "${task_dir}/task.toml" && -d "${task_dir}/environment" ]] || continue
    tasks+=("$task_dir")
  done
fi

[[ ${#tasks[@]} -gt 0 ]] || { echo "No Harbor task directories found under: $tasks_dir" >&2; exit 1; }

echo "source_skills=${skills_dirs[*]}"
echo "tasks_dir=${tasks_dir}"
echo "environment_skills_dir=${environment_skills_dir}"

for task_dir in "${tasks[@]}"; do
  replace_skills "$task_dir"
  if [[ "${dry_run}" -eq 1 ]]; then
    echo "would update $(basename "$task_dir")"
  else
    echo "updated $(basename "$task_dir")"
  fi
done
