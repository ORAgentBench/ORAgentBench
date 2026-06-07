#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path


SCALAR_REWARD_DENOMINATOR = 3.0


def numeric(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def main() -> int:
    parser = argparse.ArgumentParser(description="Aggregate ORAgentBench multi-reward dimensions.")
    parser.add_argument("-i", required=True, help="Input JSONL file of reward.json payloads.")
    parser.add_argument("-o", required=True, help="Output JSON metrics file.")
    args = parser.parse_args()

    totals = defaultdict(float)
    counts = defaultdict(int)
    minima = {}
    maxima = {}
    total_trials = 0

    with Path(args.i).open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            reward = json.loads(line)
            if not isinstance(reward, dict):
                continue
            total_trials += 1
            for key, value in reward.items():
                number = numeric(value)
                if number is None:
                    continue
                totals[key] += number
                counts[key] += 1
                minima[key] = number if key not in minima else min(minima[key], number)
                maxima[key] = number if key not in maxima else max(maxima[key], number)

    metrics = {"count": total_trials}
    for key in sorted(totals):
        mean = totals[key] / counts[key]
        metrics[key] = mean
        metrics[f"{key}_count"] = counts[key]
        metrics[f"{key}_min"] = minima[key]
        metrics[f"{key}_max"] = maxima[key]
    if "feasibility" in metrics and "quality" in metrics:
        metrics["multi_reward_total"] = metrics["feasibility"] + metrics["quality"]
        metrics["multi_reward_mean"] = metrics["multi_reward_total"] / SCALAR_REWARD_DENOMINATOR

    Path(args.o).write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
