#!/usr/bin/env bash
set -euo pipefail
mkdir -p /app/submissions
python /solution/solve_reference.py --stage wave2 --env-dir /app --output /app/submissions/step2_replan.csv --metadata-output /app/submissions/reference_wave2.json --quiet
