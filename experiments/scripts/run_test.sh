#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BENCH_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
REPO_ROOT="$(cd "${BENCH_ROOT}/.." && pwd)"

DEFAULT_CONFIG="${BENCH_ROOT}/experiments/config/run_dpsk_test.yaml"
CONFIG="${ORAGENTBENCH_EXPERIMENT_CONFIG:-${DEFAULT_CONFIG}}"
WRAPPER="${BENCH_ROOT}/scripts/run_harbor_prebuild.sh"

usage() {
  cat <<EOF
usage: $(basename "$0") [--config PATH] [--dry-run] [--skip-build] [extra harbor args...]

Run the ORAgentBench mini-swe-agent DeepSeek smoke test.

Defaults:
  config: ${DEFAULT_CONFIG}

Environment:
  DEEPSEEK_API_KEY               Required unless MSWEA_API_KEY is set, except with --dry-run.
  MSWEA_API_KEY                  Optional mini-swe-agent API key override.
  ORAGENTBENCH_EXPERIMENT_CONFIG  Override the default config path.
  ORCLAW_PYTHON or PYTHON        Optional Python executable for the wrapper.

Examples:
  bash ${BENCH_ROOT}/experiments/scripts/run_test.sh --dry-run
  bash ${BENCH_ROOT}/experiments/scripts/run_test.sh --skip-build
  bash ${BENCH_ROOT}/experiments/scripts/run_test.sh --config ${DEFAULT_CONFIG}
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

if [[ "${dry_run}" != true && -z "${DEEPSEEK_API_KEY:-}" && -z "${MSWEA_API_KEY:-}" ]]; then
  echo "error: DEEPSEEK_API_KEY or MSWEA_API_KEY is required for this mini-swe-agent test" >&2
  exit 1
fi

if [[ -n "${DEEPSEEK_API_KEY:-}" ]]; then
  export MSWEA_API_KEY="${MSWEA_API_KEY:-${DEEPSEEK_API_KEY}}"
fi

echo "[run_test] config: ${CONFIG}" >&2
echo "[run_test] agent: mini-swe-agent" >&2
echo "[run_test] model: deepseek/deepseek-v4-pro" >&2
if [[ "${dry_run}" == true ]]; then
  echo "[run_test] dry_run: true" >&2
fi
echo "[run_test] launching Harbor wrapper..." >&2

cd "${REPO_ROOT}"

if [[ ${#args[@]} -gt 0 ]]; then
  exec bash "${WRAPPER}" -c "${CONFIG}" "${args[@]}"
else
  exec bash "${WRAPPER}" -c "${CONFIG}"
fi
