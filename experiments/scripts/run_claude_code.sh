#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BENCH_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
REPO_ROOT="$(cd "${BENCH_ROOT}/.." && pwd)"

DEFAULT_CONFIG="${BENCH_ROOT}/experiments/config/run_claude_code.yaml"
CONFIG="${ORAGENTBENCH_EXPERIMENT_CONFIG:-${DEFAULT_CONFIG}}"
WRAPPER="${BENCH_ROOT}/scripts/run_harbor_prebuild.sh"

usage() {
  cat <<EOF
usage: $(basename "$0") [--config PATH] [--dry-run] [--skip-build] [extra harbor args...]

Run the ORAgentBench Claude Code Harbor experiment.

Defaults:
  config: ${DEFAULT_CONFIG}

Environment:
  ORAGENTBENCH_EXPERIMENT_CONFIG  Override the default config path.
  DEEPSEEK_API_KEY               Required for non-dry-run DeepSeek Claude runs.
  ORCLAW_PYTHON or PYTHON        Optional Python executable for the wrapper.

Examples:
  bash ${BENCH_ROOT}/experiments/scripts/run_claude_code.sh --dry-run
  bash ${BENCH_ROOT}/experiments/scripts/run_claude_code.sh --skip-build
  bash ${BENCH_ROOT}/experiments/scripts/run_claude_code.sh --config ${BENCH_ROOT}/experiments/config/run_claude_code.yaml
EOF
}

args=()
dry_run=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    -c|--config)
      if [[ $# -lt 2 ]]; then
        echo "error: $1 requires a path" >&2
        exit 2
      fi
      CONFIG="$2"
      shift 2
      ;;
    --config=*)
      CONFIG="${1#*=}"
      shift
      ;;
    --dry-run)
      dry_run=true
      args+=("$1")
      shift
      ;;
    *)
      args+=("$1")
      shift
      ;;
  esac
done

if [[ "${CONFIG}" != /* ]]; then
  CONFIG="$(cd "$(dirname "${CONFIG}")" && pwd)/$(basename "${CONFIG}")"
fi

if [[ ! -f "${CONFIG}" ]]; then
  echo "error: config not found: ${CONFIG}" >&2
  exit 1
fi

if [[ ! -x "${WRAPPER}" ]]; then
  echo "error: wrapper not executable: ${WRAPPER}" >&2
  exit 1
fi

if [[ "${dry_run}" != true && -z "${DEEPSEEK_API_KEY:-}" ]]; then
  echo "error: DEEPSEEK_API_KEY is required for this Claude Code experiment" >&2
  exit 1
fi

cd "${REPO_ROOT}"

if [[ ${#args[@]} -gt 0 ]]; then
  exec bash "${WRAPPER}" -c "${CONFIG}" "${args[@]}"
else
  exec bash "${WRAPPER}" -c "${CONFIG}"
fi
