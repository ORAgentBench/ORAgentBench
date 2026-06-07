#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BENCH_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON_BIN="${ORCLAW_PYTHON:-${PYTHON:-python}}"

exec "${PYTHON_BIN}" "${BENCH_ROOT}/source/scripts/generate_reference_metrics.py" "$@"
