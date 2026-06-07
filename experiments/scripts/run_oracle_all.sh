#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BENCH_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
REPO_ROOT="$(cd "${BENCH_ROOT}/.." && pwd)"

DEFAULT_CONFIG="${BENCH_ROOT}/experiments/config/run_oracle_all.yaml"
CONFIG="${ORAGENTBENCH_ORACLE_CONFIG:-${DEFAULT_CONFIG}}"
BASE_IMAGE="${ORAGENTBENCH_BASE_IMAGE:-oragentbench-base:py311-scip}"
BUILD_BASE="${BENCH_ROOT}/scripts/build_base_image.sh"

usage() {
  cat <<EOF
usage: $(basename "$0") [--config PATH] [--dry-run] [--skip-build] [extra harbor args...]

Run the ORAgentBench bundled Harbor oracle across all generated Harbor tasks.
The script pre-builds the shared ORAgentBench base image before launching Harbor.

Defaults:
  config: ${DEFAULT_CONFIG}
  base image: ${BASE_IMAGE}

Environment:
  ORAGENTBENCH_ORACLE_CONFIG  Override the default config path.
  ORAGENTBENCH_BASE_IMAGE     Override the pre-built base image tag.

Examples:
  bash ${BENCH_ROOT}/experiments/scripts/run_oracle_all.sh --dry-run
  bash ${BENCH_ROOT}/experiments/scripts/run_oracle_all.sh -y
  bash ${BENCH_ROOT}/experiments/scripts/run_oracle_all.sh --skip-build -y
  bash ${BENCH_ROOT}/experiments/scripts/run_oracle_all.sh --config ${BENCH_ROOT}/experiments/config/run_oracle_all.yaml --include-task-name IndustryOR_12
EOF
}

args=()
dry_run=false
skip_build=false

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
      shift
      ;;
    --skip-build)
      skip_build=true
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

if ! command -v harbor >/dev/null 2>&1; then
  echo "error: harbor not found on PATH" >&2
  exit 1
fi

if [[ "${skip_build}" != true && ! -x "${BUILD_BASE}" ]]; then
  echo "error: base-image build script not executable: ${BUILD_BASE}" >&2
  exit 1
fi

cd "${REPO_ROOT}"

if [[ "${skip_build}" != true ]]; then
  build_command=(bash "${BUILD_BASE}" "${BASE_IMAGE}")
  printf '+'
  printf ' %q' "${build_command[@]}"
  printf '\n'
  if [[ "${dry_run}" != true ]]; then
    "${build_command[@]}"
  fi
fi

command=(harbor run -c "${CONFIG}" "${args[@]}")
printf '+'
printf ' %q' "${command[@]}"
printf '\n'

if [[ "${dry_run}" != true ]]; then
  exec "${command[@]}"
fi
