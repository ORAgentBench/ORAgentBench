#!/usr/bin/env bash
set -euo pipefail

# Passes through --resume and --cleanup-before-resume for existing jobs_dir/job_name Harbor jobs.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BENCH_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON_BIN="${ORCLAW_PYTHON:-${PYTHON:-python}}"

exec "${PYTHON_BIN}" "${BENCH_ROOT}/source/scripts/run_harbor_prebuild.py" "$@"
