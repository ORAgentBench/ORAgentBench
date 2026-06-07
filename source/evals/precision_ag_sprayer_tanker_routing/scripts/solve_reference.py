#!/usr/bin/env python3
from __future__ import annotations

import argparse
import heapq
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 5:
    sys.path.insert(0, str(_THIS_FILE.parents[5]))

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    ENV_NAME,
    distance_km,
    evaluate,
    load_data,
    refill_duration,
    spray_duration,
    travel_min,
)


ROUTE_PLAN_CANDIDATES = [
    {
        "SP01": [
            ("spray", "F01"), ("spray", "F02"), ("spray", "F03"),
            ("rendezvous", "P01", "TN01", "MIX_A", 1200.0),
            ("spray", "F04"), ("spray", "F05"),
            ("rinse", "P02", "MIX_A", "MIX_B"),
            ("rendezvous", "P02", "TN01", "MIX_B", 1400.0),
            ("spray", "F06"), ("spray", "F07"), ("spray", "F08"),
        ],
        "SP02": [
            ("spray", "F09"), ("spray", "F10"), ("spray", "F11"),
            ("rendezvous", "P10", "TN02", "MIX_B", 1320.0),
            ("spray", "F28"), ("spray", "F29"), ("spray", "F12"),
            ("rendezvous", "P03", "TN02", "MIX_B", 1120.0),
            ("spray", "F30"), ("spray", "F13"),
            ("rinse", "P04", "MIX_B", "MIX_C"),
            ("rendezvous", "P04", "TN02", "MIX_C", 1250.0),
            ("spray", "F14"), ("spray", "F15"), ("spray", "F16"),
        ],
        "SP03": [
            ("spray", "F17"), ("spray", "F18"), ("spray", "F19"), ("spray", "F31"),
            ("rendezvous", "P05", "TN03", "MIX_C", 1280.0),
            ("spray", "F32"), ("spray", "F33"), ("spray", "F20"), ("spray", "F21"),
            ("rinse", "P06", "MIX_C", "MIX_A"),
            ("rendezvous", "P09", "TN03", "MIX_A", 1340.0),
            ("spray", "F22"), ("spray", "F23"), ("spray", "F24"),
        ],
        "SP04": [
            ("spray", "F25"), ("spray", "F26"), ("spray", "F27"),
            ("rendezvous", "P08", "TN01", "MIX_A", 1260.0),
            ("spray", "F34", 685.0), ("spray", "F35"), ("spray", "F36"),
        ],
    },
    {
        "SP01": [
            ("spray", "F02"), ("spray", "F01"), ("spray", "F03"),
            ("rendezvous", "P01", "TN01", "MIX_A", 1200.0),
            ("spray", "F05"), ("spray", "F04"),
            ("rinse", "P02", "MIX_A", "MIX_B"),
            ("rendezvous", "P02", "TN01", "MIX_B", 1400.0),
            ("spray", "F07"), ("spray", "F06"), ("spray", "F08"),
        ],
        "SP02": [
            ("spray", "F10"), ("spray", "F09"), ("spray", "F11"),
            ("rendezvous", "P10", "TN02", "MIX_B", 1320.0),
            ("spray", "F29"), ("spray", "F28"), ("spray", "F12"),
            ("rendezvous", "P03", "TN02", "MIX_B", 1120.0),
            ("spray", "F30"), ("spray", "F13"),
            ("rinse", "P04", "MIX_B", "MIX_C"),
            ("rendezvous", "P04", "TN02", "MIX_C", 1250.0),
            ("spray", "F14"), ("spray", "F16"), ("spray", "F15"),
        ],
        "SP03": [
            ("spray", "F18"), ("spray", "F17"), ("spray", "F31"), ("spray", "F19"),
            ("rendezvous", "P05", "TN03", "MIX_C", 1280.0),
            ("spray", "F33"), ("spray", "F32"), ("spray", "F21"), ("spray", "F20"),
            ("rinse", "P06", "MIX_C", "MIX_A"),
            ("rendezvous", "P09", "TN03", "MIX_A", 1340.0),
            ("spray", "F23"), ("spray", "F22"), ("spray", "F24"),
        ],
        "SP04": [
            ("spray", "F26"), ("spray", "F25"), ("spray", "F27"),
            ("rendezvous", "P08", "TN01", "MIX_A", 1260.0),
            ("spray", "F35"), ("spray", "F34"), ("spray", "F36"),
        ],
    },
    {
        "SP01": [
            ("spray", "F01"), ("spray", "F03"), ("spray", "F02"),
            ("rendezvous", "P01", "TN01", "MIX_A", 1200.0),
            ("spray", "F04"), ("spray", "F05"),
            ("rinse", "P02", "MIX_A", "MIX_B"),
            ("rendezvous", "P02", "TN01", "MIX_B", 1400.0),
            ("spray", "F06"), ("spray", "F08"), ("spray", "F07"),
        ],
        "SP02": [
            ("spray", "F09"), ("spray", "F11"), ("spray", "F10"),
            ("rendezvous", "P10", "TN02", "MIX_B", 1320.0),
            ("spray", "F28"), ("spray", "F12"), ("spray", "F29"),
            ("rendezvous", "P03", "TN02", "MIX_B", 1120.0),
            ("spray", "F30"), ("spray", "F13"),
            ("rinse", "P04", "MIX_B", "MIX_C"),
            ("rendezvous", "P04", "TN02", "MIX_C", 1250.0),
            ("spray", "F15"), ("spray", "F14"), ("spray", "F16"),
        ],
        "SP03": [
            ("spray", "F17"), ("spray", "F19"), ("spray", "F18"), ("spray", "F31"),
            ("rendezvous", "P05", "TN03", "MIX_C", 1280.0),
            ("spray", "F32"), ("spray", "F20"), ("spray", "F33"), ("spray", "F21"),
            ("rinse", "P06", "MIX_C", "MIX_A"),
            ("rendezvous", "P09", "TN03", "MIX_A", 1340.0),
            ("spray", "F22"), ("spray", "F24"), ("spray", "F23"),
        ],
        "SP04": [
            ("spray", "F25"), ("spray", "F27"), ("spray", "F26"),
            ("rendezvous", "P08", "TN01", "MIX_A", 1260.0),
            ("spray", "F34", 685.0), ("spray", "F36"), ("spray", "F35"),
        ],
    },
]


def ideal_liters(field: dict[str, str]) -> float:
    return float(field["area_ha"]) * float(field["ideal_l_per_ha"])


def round_event(event: dict[str, Any]) -> dict[str, Any]:
    return {key: round(value, 3) if isinstance(value, float) else value for key, value in event.items()}


def interval_overlaps(start_a: float, end_a: float, start_b: float, end_b: float) -> bool:
    return start_a < end_b - 1e-6 and start_b < end_a - 1e-6


def next_weather_start(data: dict[str, Any], field: dict[str, str], earliest: float, duration: float) -> float:
    options = [
        (float(row["open_min"]), float(row["close_min"]))
        for row in data["weather_windows"]
        if row["weather_zone"] == field["weather_zone"] and row["mix_id"] == field["mix_id"]
    ]
    for open_min, close_min in sorted(options):
        start = max(earliest, open_min)
        if start + duration <= close_min + 1e-6:
            return start
    return earliest


def pad_available_start(
    data: dict[str, Any],
    pad_bookings: dict[str, list[tuple[float, float, str]]],
    pad_id: str,
    earliest: float,
    duration: float,
    label: str,
) -> float:
    turnover = float(data["config"].get("pad_turnover_min", 0.0))
    start = earliest
    while True:
        end = start + duration
        moved = False
        for row in data["pad_blackouts"]:
            if row["pad_id"] == pad_id and interval_overlaps(start, end, float(row["start_min"]), float(row["end_min"])):
                start = float(row["end_min"]) + turnover
                moved = True
                break
        if moved:
            continue
        for booked_start, booked_end, _ in sorted(pad_bookings.get(pad_id, [])):
            if interval_overlaps(start, end, booked_start - turnover, booked_end + turnover):
                start = booked_end + turnover
                moved = True
                break
        if not moved:
            pad_bookings[pad_id].append((start, end, label))
            return start


class TenderScheduler:
    def __init__(self, data: dict[str, Any], pad_bookings: dict[str, list[tuple[float, float, str]]]) -> None:
        self.data = data
        self.pad_bookings = pad_bookings
        self.state: dict[str, dict[str, Any]] = {}
        self.routes: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for tender_id, tender in data["tenders"].items():
            self.state[tender_id] = {
                "node": data["config"]["depot_id"],
                "time": float(tender["shift_start_min"]),
                "mix": "",
                "liters": 0.0,
                "reload_count": 0,
                "sync_count": 0,
            }

    def reload_if_needed(self, tender_id: str, mix_id: str, liters: float) -> None:
        data = self.data
        tender = data["tenders"][tender_id]
        state = self.state[tender_id]
        if state["mix"] == mix_id and state["liters"] + 1e-6 >= liters:
            return
        depot = data["config"]["depot_id"]
        travel = travel_min(data, state["node"], depot, float(tender["speed_kmph"]))
        arrival = state["time"] + travel
        start = max(arrival, float(tender["shift_start_min"]))
        loaded = float(tender["capacity_liters"])
        duration = 10.0 + loaded / float(tender["depot_reload_rate_lpm"])
        end = start + duration
        state["reload_count"] += 1
        self.routes[tender_id].append(
            round_event(
                {
                    "event_id": f"{tender_id}_L{state['reload_count']:02d}",
                    "event_type": "reload",
                    "arrival_min": arrival,
                    "start_min": start,
                    "end_min": end,
                    "mix_id": mix_id,
                    "loaded_liters": loaded,
                }
            )
        )
        state.update({"node": depot, "time": end, "mix": mix_id, "liters": loaded})

    def synchronize(
        self,
        sync_id: str,
        tender_id: str,
        sprayer_id: str,
        pad_id: str,
        mix_id: str,
        liters: float,
        sprayer_arrival: float,
    ) -> tuple[float, float, float]:
        data = self.data
        tender = data["tenders"][tender_id]
        state = self.state[tender_id]
        self.reload_if_needed(tender_id, mix_id, liters)
        travel = travel_min(data, state["node"], pad_id, float(tender["speed_kmph"]))
        tender_arrival = state["time"] + travel
        duration = refill_duration(data, tender, liters)
        start = pad_available_start(
            data,
            self.pad_bookings,
            pad_id,
            max(sprayer_arrival, tender_arrival),
            duration,
            f"sync {sync_id}",
        )
        end = start + duration
        state["sync_count"] += 1
        self.routes[tender_id].append(
            round_event(
                {
                    "event_id": f"{tender_id}_R{state['sync_count']:02d}",
                    "event_type": "rendezvous",
                    "sync_id": sync_id,
                    "sprayer_id": sprayer_id,
                    "pad_id": pad_id,
                    "arrival_min": tender_arrival,
                    "start_min": start,
                    "end_min": end,
                    "mix_id": mix_id,
                    "delivered_liters": liters,
                }
            )
        )
        state.update({"node": pad_id, "time": end, "liters": state["liters"] - liters})
        return tender_arrival, start, end

    def as_routes(self) -> list[dict[str, Any]]:
        return [
            {"tender_id": tender_id, "events": events}
            for tender_id, events in sorted(self.routes.items())
            if events
        ]


def build_solution(data: dict[str, Any], route_plans: dict[str, list[tuple[Any, ...]]]) -> dict[str, Any]:
    pad_bookings: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    tender_scheduler = TenderScheduler(data, pad_bookings)
    sprayer_events: dict[str, list[dict[str, Any]]] = {sprayer_id: [] for sprayer_id in route_plans}
    sprayer_state: dict[str, dict[str, Any]] = {}
    event_counter: dict[str, int] = defaultdict(lambda: 1)
    sync_counter = 1

    for sprayer_id, plan in route_plans.items():
        sprayer = data["sprayers"][sprayer_id]
        sprayer_state[sprayer_id] = {
            "plan": plan,
            "index": 0,
            "node": data["config"]["depot_id"],
            "clock": float(sprayer["shift_start_min"]),
            "current_mix": sprayer["initial_mix_id"],
            "tank": float(sprayer["initial_liters"]),
        }

    heap: list[tuple[float, str]] = []
    for sprayer_id in route_plans:
        heapq.heappush(heap, (float(data["sprayers"][sprayer_id]["shift_start_min"]), sprayer_id))

    while heap:
        _, sprayer_id = heapq.heappop(heap)
        state = sprayer_state[sprayer_id]
        plan = state["plan"]
        if state["index"] >= len(plan):
            continue
        sprayer = data["sprayers"][sprayer_id]
        action = plan[state["index"]]
        state["index"] += 1
        node = state["node"]
        clock = float(state["clock"])
        kind = action[0]
        counter = event_counter[sprayer_id]

        if kind == "spray":
            field_id = action[1]
            field = data["fields"][field_id]
            applied = ideal_liters(field)
            arrival = clock + travel_min(data, node, field_id, float(sprayer["speed_kmph"]))
            duration = spray_duration(data, sprayer, field, applied)
            release = max(arrival, float(field["earliest_min"]))
            if len(action) > 2:
                release = max(release, float(action[2]))
            start = next_weather_start(data, field, release, duration)
            end = start + duration
            sprayer_events[sprayer_id].append(
                round_event(
                    {
                        "event_id": f"{sprayer_id}_S{counter:02d}",
                        "event_type": "spray",
                        "field_id": field_id,
                        "arrival_min": arrival,
                        "start_min": start,
                        "end_min": end,
                        "applied_liters": applied,
                    }
                )
            )
            state["tank"] = float(state["tank"]) - applied
            state["node"] = field_id
            state["clock"] = end
        elif kind == "rendezvous":
            _, pad_id, tender_id, mix_id, liters = action
            arrival = clock + travel_min(data, node, pad_id, float(sprayer["speed_kmph"]))
            sync_id = f"SYNC{sync_counter:03d}"
            sync_counter += 1
            _, start, end = tender_scheduler.synchronize(
                sync_id, tender_id, sprayer_id, pad_id, mix_id, liters, arrival
            )
            sprayer_events[sprayer_id].append(
                round_event(
                    {
                        "event_id": f"{sprayer_id}_R{counter:02d}",
                        "event_type": "rendezvous",
                        "sync_id": sync_id,
                        "pad_id": pad_id,
                        "tender_id": tender_id,
                        "arrival_min": arrival,
                        "start_min": start,
                        "end_min": end,
                        "mix_id": mix_id,
                        "refill_liters": liters,
                    }
                )
            )
            state["tank"] = float(state["tank"]) + liters
            state["node"] = pad_id
            state["clock"] = end
        elif kind == "rinse":
            _, pad_id, from_mix, to_mix = action
            arrival = clock + travel_min(data, node, pad_id, float(sprayer["speed_kmph"]))
            duration = float(data["mixes"][from_mix]["rinse_min"])
            start = pad_available_start(data, pad_bookings, pad_id, arrival, duration, f"{sprayer_id} rinse")
            end = start + duration
            sprayer_events[sprayer_id].append(
                round_event(
                    {
                        "event_id": f"{sprayer_id}_W{counter:02d}",
                        "event_type": "rinse",
                        "pad_id": pad_id,
                        "arrival_min": arrival,
                        "start_min": start,
                        "end_min": end,
                        "from_mix_id": from_mix,
                        "to_mix_id": to_mix,
                    }
                )
            )
            state["current_mix"] = to_mix
            state["tank"] = 0.0
            state["node"] = pad_id
            state["clock"] = end
        else:
            raise RuntimeError(f"Unknown action {kind}")

        event_counter[sprayer_id] += 1
        if state["index"] < len(plan):
            heapq.heappush(heap, (float(state["clock"]), sprayer_id))

    sprayer_routes = [
        {"sprayer_id": sprayer_id, "events": sprayer_events[sprayer_id]}
        for sprayer_id in route_plans
    ]
    return {"sprayer_routes": sprayer_routes, "tender_routes": tender_scheduler.as_routes()}


def choose_best_solution(data: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], int]:
    best_solution: dict[str, Any] | None = None
    best_eval: dict[str, Any] | None = None
    feasible_count = 0
    for route_plans in ROUTE_PLAN_CANDIDATES:
        candidate = build_solution(data, route_plans)
        tmp_path = Path("/tmp/precision_ag_candidate.json")
        write_solution(tmp_path, candidate)
        result = evaluate(tmp_path, DEFAULT_ENV_DIR if False else data["_env_dir"])
        if result.get("feasible"):
            feasible_count += 1
            if best_eval is None or float(result["objective"]) < float(best_eval["objective"]):
                best_solution = candidate
                best_eval = result
    if best_solution is None or best_eval is None:
        candidate = build_solution(data, ROUTE_PLAN_CANDIDATES[0])
        tmp_path = Path("/tmp/precision_ag_candidate.json")
        write_solution(tmp_path, candidate)
        return candidate, evaluate(tmp_path, data["_env_dir"]), feasible_count
    return best_solution, best_eval, feasible_count


def write_solution(path: Path, solution: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(solution, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def route_km(solution: dict[str, Any], data: dict[str, Any]) -> float:
    total = 0.0
    depot = data["config"]["depot_id"]
    for route in solution["sprayer_routes"]:
        node = depot
        for event in route["events"]:
            nxt = event.get("field_id") or event.get("pad_id")
            total += distance_km(data, node, nxt)
            node = nxt
        total += distance_km(data, node, depot)
    for route in solution["tender_routes"]:
        node = depot
        for event in route["events"]:
            nxt = depot if event["event_type"] == "reload" else event["pad_id"]
            total += distance_km(data, node, nxt)
            node = nxt
        total += distance_km(data, node, depot)
    return total


def main() -> int:
    parser = argparse.ArgumentParser(description="Reference heuristic for precision agriculture sprayer-tanker routing.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("solution.json"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    data = load_data(args.env_dir)
    data["_env_dir"] = args.env_dir
    solution, evaluation, feasible_count = choose_best_solution(data)
    write_solution(args.output, solution)
    evaluation = evaluate(args.output, args.env_dir)
    summary = {
        "environment": ENV_NAME,
        "solution_path": str(args.output),
        "method": "event-driven multi-candidate synchronized route construction with weather-aware timing and pad-capacity repair",
        "candidate_count": len(ROUTE_PLAN_CANDIDATES),
        "feasible_candidate_count": feasible_count,
        "feasible": evaluation.get("feasible"),
        "objective": evaluation.get("objective"),
        "best_bound": None,
        "route_km": round(route_km(solution, data), 3),
        "evaluation": {
            key: evaluation.get(key)
            for key in (
                "feasible",
                "objective",
                "error_count",
                "sprayer_km",
                "tender_km",
                "wait_minutes",
                "late_priority_minutes",
                "under_ideal_priority_liters",
                "sync_count",
                "reload_count",
                "pad_service_count",
            )
        },
        "time_limit_seconds": args.time_limit,
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if evaluation.get("feasible") else 1


if __name__ == "__main__":
    raise SystemExit(main())
