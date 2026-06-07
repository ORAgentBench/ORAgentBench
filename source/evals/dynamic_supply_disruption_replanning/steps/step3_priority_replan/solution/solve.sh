#!/usr/bin/env bash
set -euo pipefail

mkdir -p /app/submissions /app/state
python /solution/solve_reference.py --stage week4 --env-dir /app --output /app/submissions/step3_replan.csv --time-limit "${ORCLAW_SOLVE_TIME_LIMIT_SECONDS:-300}" --mip-gap "${ORCLAW_SCIP_GAP:-0.0005}" --quiet
