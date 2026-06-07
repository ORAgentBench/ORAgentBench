#!/usr/bin/env bash
            set -euo pipefail
            python /solution/solve_reference.py --stage initial --env-dir /app --time-limit "${ORCLAW_SOLVE_TIME_LIMIT_SECONDS:-300}" --mip-gap "${ORCLAW_SCIP_GAP:-0.0005}" --quiet
