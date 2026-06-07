#!/usr/bin/env bash
set -euo pipefail

mkdir -p /app/submissions /app/state
python /solution/solve_reference.py --stage initial --env-dir /app --output /app/submissions/initial_plan.csv --time-limit "${ORCLAW_SOLVE_TIME_LIMIT_SECONDS:-300}" --mip-gap "${ORCLAW_SCIP_GAP:-0.0005}" --quiet
