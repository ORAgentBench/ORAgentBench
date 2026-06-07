#!/usr/bin/env bash
set -euo pipefail
mkdir -p /app/submissions
python /solution/solve_reference.py --stage initial --env-dir /app --output /app/submissions/initial_plan.csv --metadata-output /app/submissions/reference_initial.json --quiet
