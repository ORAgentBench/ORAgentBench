#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BENCH_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
IMAGE_TAG="${1:-oragentbench-base:py311-scip}"

docker build \
  -f "${BENCH_ROOT}/docker/base/Dockerfile" \
  -t "${IMAGE_TAG}" \
  "${BENCH_ROOT}"

echo "Built ${IMAGE_TAG}"
