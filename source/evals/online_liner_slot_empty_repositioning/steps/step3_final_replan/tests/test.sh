#!/usr/bin/env bash
set -uo pipefail

mkdir -p /logs/verifier
solution="/app/submissions/step3_replan.csv"
if [[ ! -f "${solution}" ]]; then
  printf '%s
' '{"feasible": false, "errors": ["Missing /app/submissions/step3_replan.csv"], "error_count": 1}' > /logs/verifier/evaluation.json
  printf '0
' > /logs/verifier/reward.txt
  printf '%s
' '{"feasibility": 0.0, "quality": 0.0}' > /logs/verifier/reward.json
  printf '%s
' '{"feasibility": 0.0, "quality": 0.0, "quality_status": "missing_solution"}' > /logs/verifier/reward_details.json
  exit 0
fi

python /tests/evaluate_solution.py --stage step3 --solution "${solution}" --env-dir /app > /logs/verifier/evaluation.json 2> /logs/verifier/test-stderr.txt
python - <<'PY2'
import json
import math
import re
from pathlib import Path
evaluation_path = Path('/logs/verifier/evaluation.json')
payload = json.loads(evaluation_path.read_text())

NUMERIC_TOLERANCE = 1e-5
NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?(?![A-Za-z0-9_])")

def tolerance_numbers(text):
    values = []
    for match in NUMBER_RE.finditer(text):
        try:
            number = float(match.group(0))
        except ValueError:
            continue
        if math.isfinite(number):
            values.append(number)
    return values

def tolerance_delta(error):
    low = error.lower()
    values = tolerance_numbers(error)
    if len(values) >= 2:
        comparison_phrases = (
            "does not match",
            "mismatch",
            "must equal",
            "balance failed",
            "balance fails",
            "failed",
            "below reserve",
            "below target",
            "below required",
            "below minimum",
            "below min",
            "below safety",
            "above reserve",
            "above target",
            "above maximum",
            "above max",
            "exceeds",
            "exceeded",
            "earlier than",
            "less than",
            "greater than",
            "violated",
        )
        if any(phrase in low for phrase in comparison_phrases) or "<" in error or ">" in error:
            return abs(values[-1] - values[-2])
    if len(values) == 1 and " by " in f" {low} ":
        return abs(values[0])
    return None

def apply_numeric_tolerance(payload):
    errors = payload.get("errors")
    if not isinstance(errors, list):
        return payload
    kept = []
    filtered = []
    max_delta = 0.0
    for error in errors:
        if not isinstance(error, str):
            kept.append(error)
            continue
        delta = tolerance_delta(error)
        if delta is not None and delta <= NUMERIC_TOLERANCE:
            filtered.append(error)
            max_delta = max(max_delta, delta)
        else:
            kept.append(error)
    if not filtered:
        return payload
    payload = dict(payload)
    previous_errors = list(errors)
    payload["errors"] = kept
    payload["error_count"] = len(kept)
    payload["feasible"] = len(kept) == 0
    payload["errors_before_tolerance_filter"] = previous_errors
    payload["tolerance_filtered_errors"] = filtered
    payload["tolerance_filter"] = {
        "applied": True,
        "tolerance": NUMERIC_TOLERANCE,
        "max_delta": max_delta,
    }
    return payload

payload = apply_numeric_tolerance(payload)
evaluation_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")

feasibility = 1.0 if payload.get('feasible') else 0.0
reference = json.loads(Path('/tests/reference_metrics.json').read_text())
step_ref = reference['steps']['step3_final_replan']
objective = payload.get('objective')
quality = 0.0
quality_status = 'infeasible'
if feasibility:
    try:
        objective = float(objective)
        reference_objective = float(step_ref['reference_objective'])
        poor_objective = float(step_ref['poor_objective'])
        width = max(reference_objective - poor_objective, 1e-9)
        quality = max(0.0, min(2.0, 2.0 * (objective - poor_objective) / width))
        quality_status = 'scored'
    except Exception as exc:
        quality_status = f'missing_or_invalid_objective: {exc}'
scalar_reward = (feasibility + quality) / 3.0
Path('/logs/verifier/reward.json').write_text(json.dumps({'feasibility': feasibility, 'quality': quality, 'reward': scalar_reward}, indent=2) + '\n')
Path('/logs/verifier/reward.txt').write_text(f'{scalar_reward}\n')
Path('/logs/verifier/reward_details.json').write_text(json.dumps({
    'feasibility': feasibility,
    'quality': quality,
    'scalar_reward': scalar_reward,
    'scalar_reward_formula': '(feasibility + quality) / 3',
    'quality_status': quality_status,
    'objective': objective,
    'reference_metrics': step_ref,
    'evaluation_error_count': payload.get('error_count'),
}, indent=2, sort_keys=True) + '\n')
PY2
exit 0
