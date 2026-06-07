#!/usr/bin/env bash
set -euo pipefail
mkdir -p /app/submissions
python /solution/solve_reference.py --stage wave3 --env-dir /app --output /app/submissions/step3_replan.csv --metadata-output /app/submissions/reference_wave3.json --quiet
