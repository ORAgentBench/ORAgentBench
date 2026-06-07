#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ENV_NAME = "home_healthcare_routing"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-7


@dataclass(frozen=True)
class Event:
    caregiver_id: str
    seq: int
    patient: str
    service: str
    start: float
    end: float

    @property
    def is_lunch(self) -> bool:
        return self.service == "lunch_break"

    @property
    def is_restock(self) -> bool:
        return self.service.startswith("kit_restock:")

    @property
    def restock_kit(self) -> str:
        return self.service.split(":", 1)[1].strip() if ":" in self.service else ""


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def to_bool(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "instance.json").open() as f:
        instance = json.load(f)

    caregivers = {row["id"]: row for row in instance["caregivers"]}
    patients = {row["id"]: row for row in instance["patients"]}
    terminal_points = {row["id"]: row for row in instance["terminal_points"]}
    services = {row["id"]: row for row in instance["services"]}
    caregiver_profiles = {row["caregiver_id"]: row for row in read_csv(data_dir / "caregiver_profiles.csv")}
    patient_attributes = {row["patient_id"]: row for row in read_csv(data_dir / "patient_attributes.csv")}
    service_requirements = {row["service_id"]: row for row in read_csv(data_dir / "service_requirements.csv")}
    equipment_kits = {row["kit_id"]: row for row in read_csv(data_dir / "equipment_kits.csv")}
    handoff_rules = read_csv(data_dir / "handoff_rules.csv")
    kit_restock_rules = {row["kit_id"]: row for row in read_csv(data_dir / "kit_restock_rules.csv")}
    caregiver_history = {row["caregiver_id"]: row for row in read_csv(data_dir / "caregiver_history.csv")}

    for patient in patients.values():
        patient["_required_by_service"] = {
            row["service"]: row for row in patient["required_services"]
        }

    return {
        "instance": instance,
        "caregivers": caregivers,
        "patients": patients,
        "terminal_points": terminal_points,
        "services": services,
        "caregiver_profiles": caregiver_profiles,
        "patient_attributes": patient_attributes,
        "service_requirements": service_requirements,
        "equipment_kits": equipment_kits,
        "handoff_rules": handoff_rules,
        "kit_restock_rules": kit_restock_rules,
        "caregiver_history": caregiver_history,
        "distances": instance["distances"],
    }


def numeric_event_value(row: dict[str, Any], names: tuple[str, ...]) -> float | None:
    for name in names:
        if name in row and row[name] not in (None, ""):
            try:
                value = float(row[name])
            except (TypeError, ValueError):
                return None
            return value if math.isfinite(value) else None
    return None


def parse_solution(solution_path: Path, data: dict[str, Any]) -> tuple[list[Event], list[str]]:
    errors: list[str] = []
    try:
        with solution_path.open() as f:
            payload = json.load(f)
    except Exception as exc:  # pragma: no cover - error reporting path
        return [], [f"Could not read solution JSON: {exc}"]

    if not isinstance(payload, dict):
        return [], ["Solution JSON must be a top-level object."]

    routes = payload.get("routes")
    if not isinstance(routes, list):
        return [], ["Solution JSON must contain a top-level list field named 'routes'."]

    known_caregivers = set(data["caregivers"])
    seen_caregivers: set[str] = set()
    events: list[Event] = []

    for route_idx, route in enumerate(routes):
        if not isinstance(route, dict):
            errors.append(f"Route {route_idx}: route entry must be an object.")
            continue
        caregiver = str(route.get("caregiver_id", "")).strip()
        if caregiver not in known_caregivers:
            errors.append(f"Route {route_idx}: unknown caregiver_id {caregiver!r}.")
            continue
        if caregiver in seen_caregivers:
            errors.append(f"Caregiver {caregiver} appears in more than one route.")
        seen_caregivers.add(caregiver)

        locations = route.get("locations", [])
        if locations is None:
            continue
        if not isinstance(locations, list):
            errors.append(f"Route {caregiver}: locations must be a list.")
            continue

        previous_start = -math.inf
        for seq, row in enumerate(locations):
            if not isinstance(row, dict):
                errors.append(f"Route {caregiver} event {seq}: location entry must be an object.")
                continue
            patient = str(row.get("patient", "")).strip()
            service = str(row.get("service", "")).strip()
            start = numeric_event_value(row, ("arrival_time", "start_time", "start_service_time"))
            end = numeric_event_value(row, ("departure_time", "end_time", "end_service_time"))
            if not patient or not service or start is None or end is None:
                errors.append(f"Route {caregiver} event {seq}: patient, service, arrival_time, and departure_time are required.")
                continue
            if start < -EPS or end < -EPS:
                errors.append(f"Route {caregiver} event {seq}: times must be nonnegative.")
            if end <= start + EPS:
                errors.append(f"Route {caregiver} event {seq}: departure_time must be greater than arrival_time.")
            if start + EPS < previous_start:
                errors.append(f"Route {caregiver} event {seq}: route events are not in chronological order.")
            previous_start = start
            events.append(Event(caregiver, seq, patient, service, start, end))

    return events, errors


def point_index(point_id: str, data: dict[str, Any]) -> int:
    if point_id in data["patients"]:
        return int(data["patients"][point_id]["distance_matrix_index"])
    return int(data["terminal_points"][point_id]["distance_matrix_index"])


def travel_time(from_id: str, to_id: str, data: dict[str, Any]) -> float:
    return float(data["distances"][point_index(from_id, data)][point_index(to_id, data)])


def required_duration(event: Event, data: dict[str, Any]) -> float:
    patient = data["patients"][event.patient]
    return float(patient["_required_by_service"][event.service]["duration"])


def choose_time_window(event: Event, patient: dict[str, Any], mode: str) -> tuple[float, str | None]:
    windows = patient.get("time_windows", [])
    if not windows:
        return 0.0, None

    opened = [tw for tw in windows if event.start + EPS >= float(tw["start"])]
    if not opened:
        first = min(windows, key=lambda tw: float(tw["start"]))
        return 0.0, f"starts before the first available time window ({event.start} < {first['start']})"

    best_tardiness = math.inf
    for tw in opened:
        if mode == "at_service_end":
            tardiness = max(0.0, event.end - float(tw["end"]))
        else:
            tardiness = max(0.0, event.start - float(tw["end"]))
        best_tardiness = min(best_tardiness, tardiness)
    return best_tardiness, None


def weight_value(raw: Any) -> float:
    if raw is None:
        return 0.0
    if raw == "HARD":
        return 0.0
    return float(raw)


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    instance = data["instance"]
    caregivers = data["caregivers"]
    patients = data["patients"]
    terminal_points = data["terminal_points"]
    caregiver_profiles = data["caregiver_profiles"]
    patient_attributes = data["patient_attributes"]
    service_requirements = data["service_requirements"]
    equipment_kits = data["equipment_kits"]
    kit_restock_rules = data["kit_restock_rules"]
    caregiver_history = data["caregiver_history"]
    weights = instance["metadata"]["cost_components"]
    mode = instance["metadata"].get("time_window_met", "at_service_start")

    events, errors = parse_solution(solution_path, data)
    events_by_caregiver: dict[str, list[Event]] = defaultdict(list)
    service_events: list[Event] = []
    for event in events:
        events_by_caregiver[event.caregiver_id].append(event)
        if not event.is_lunch and not event.is_restock:
            service_events.append(event)

    cost_raw: dict[str, float] = defaultdict(float)
    preference_misses = 0
    visited_services: dict[tuple[str, str], list[Event]] = defaultdict(list)
    visited_patients: set[str] = set()

    for event in service_events:
        if event.patient not in patients:
            errors.append(f"{event.caregiver_id} event {event.seq}: unknown patient {event.patient}.")
            continue
        patient = patients[event.patient]
        attrs = patient_attributes.get(event.patient)
        visited_patients.add(event.patient)
        if event.service not in patient["_required_by_service"]:
            errors.append(f"{event.caregiver_id} event {event.seq}: patient {event.patient} does not require service {event.service}.")
            continue
        duration = required_duration(event, data)
        if abs((event.end - event.start) - duration) > EPS:
            errors.append(
                f"{event.caregiver_id} event {event.seq}: service {event.service} for {event.patient} has duration "
                f"{event.end - event.start}, expected {duration}."
            )
        if event.service not in set(caregivers[event.caregiver_id].get("abilities", [])):
            errors.append(f"{event.caregiver_id} is not qualified for service {event.service} at {event.patient}.")
        history = caregiver_history.get(event.caregiver_id)
        if history and attrs and history.get("applies_to") == "high_or_contact":
            restricted = attrs["acuity"] == "high" or attrs["infection_status"] == "contact_precaution"
            ready = float(history["recovery_ready_minute"])
            if restricted and event.start + EPS < ready:
                errors.append(
                    f"{event.caregiver_id} is not recovery-ready for {event.patient}/{event.service} "
                    f"before minute {ready}."
                )

        tardiness, early_error = choose_time_window(event, patient, mode)
        if early_error:
            errors.append(f"{event.patient}/{event.service}: {early_error}.")
        if tardiness > EPS and weights.get("total_tardiness") == "HARD":
            errors.append(f"{event.patient}/{event.service}: tardiness is not allowed.")
        cost_raw["total_tardiness"] += tardiness
        cost_raw["highest_tardiness"] = max(cost_raw["highest_tardiness"], tardiness)

        preferred = patient.get("preferred_caregivers")
        if preferred and event.caregiver_id not in set(preferred):
            preference_misses += 1
        visited_services[(event.patient, event.service)].append(event)

    for patient_id, patient in patients.items():
        required_services = [row["service"] for row in patient["required_services"]]
        optional = bool(patient.get("optional", False))
        served = patient_id in visited_patients
        if not optional and not served:
            errors.append(f"Required patient {patient_id} is not served.")
        if optional and not served:
            cost_raw["optional_patients"] += 1
            continue
        if served:
            for service in required_services:
                hits = visited_services.get((patient_id, service), [])
                if len(hits) != 1:
                    errors.append(f"Patient {patient_id} service {service} is provided {len(hits)} times.")

    cost_raw["caregiver_preferences"] = preference_misses

    # Source synchronization rules.
    for patient_id, patient in patients.items():
        sync = patient.get("synchronization")
        if not sync or patient_id not in visited_patients:
            continue
        required = [row["service"] for row in patient["required_services"]]
        if len(required) != 2:
            continue
        first_events = visited_services.get((patient_id, required[0]), [])
        second_events = visited_services.get((patient_id, required[1]), [])
        if len(first_events) != 1 or len(second_events) != 1:
            continue
        first, second = first_events[0], second_events[0]
        if sync["type"] == "simultaneous":
            if abs(first.start - second.start) > EPS:
                errors.append(f"Patient {patient_id} simultaneous services do not start together.")
        elif sync["type"] == "sequential":
            gap = second.start - first.end
            dist = sync.get("distance", {})
            if gap + EPS < float(dist.get("min", 0)) or gap - EPS > float(dist.get("max", math.inf)):
                errors.append(f"Patient {patient_id} sequential services have invalid spacing ({gap}).")

    # Local handoff rules.
    for row in data["handoff_rules"]:
        patient_id = row["patient_id"]
        if patient_id not in visited_patients:
            continue
        first_hits = visited_services.get((patient_id, row["first_service_id"]), [])
        second_hits = visited_services.get((patient_id, row["second_service_id"]), [])
        if len(first_hits) != 1 or len(second_hits) != 1:
            continue
        first, second = first_hits[0], second_hits[0]
        gap = second.start - first.end
        if gap + EPS < float(row["min_gap_minutes"]) or gap - EPS > float(row["max_gap_minutes"]):
            errors.append(f"Handoff rule for {patient_id} has invalid spacing ({gap}).")
        if row["caregiver_relation"] == "different" and first.caregiver_id == second.caregiver_id:
            errors.append(f"Handoff rule for {patient_id} requires different caregivers.")
        if row["caregiver_relation"] == "same" and first.caregiver_id != second.caregiver_id:
            errors.append(f"Handoff rule for {patient_id} requires the same caregiver.")

    # Route timing, travel, lunch, territory, acuity, infection cleanup, and kit restock state.
    lunch_spec = instance.get("lunch_breaks", {})
    lunch_by_caregiver: dict[str, list[Event]] = defaultdict(list)
    active_patients_by_caregiver: dict[str, set[str]] = defaultdict(set)
    high_acuity_by_caregiver: dict[str, set[str]] = defaultdict(set)
    out_territory_by_caregiver: dict[str, set[str]] = defaultdict(set)
    idle_by_caregiver: dict[str, float] = {}

    for caregiver_id, caregiver in caregivers.items():
        route = sorted(events_by_caregiver.get(caregiver_id, []), key=lambda e: (e.start, e.seq))
        route_service_events = [event for event in route if not event.is_lunch and not event.is_restock and event.patient in patients]
        route_service_patients = {event.patient for event in route_service_events}
        shift = caregiver.get("working_shift") or {"start": 0, "end": instance["metadata"].get("horizon", 600)}
        shift_start = float(shift["start"])
        shift_end = float(shift["end"])
        current_time = shift_start
        current_location = caregiver["departing_point"]
        route_travel = 0.0
        route_service = 0.0
        route_lunch = 0.0
        prev_service: Event | None = None
        contaminated_kits: set[str] = set()

        for event in route:
            if event.is_restock:
                kit = event.restock_kit
                rule = kit_restock_rules.get(kit)
                if not kit or rule is None:
                    errors.append(f"{caregiver_id} restock event {event.seq} uses unknown restock service {event.service}.")
                    continue
                if event.patient != rule["restock_location"]:
                    errors.append(
                        f"{caregiver_id} restock event {event.seq} for {kit} must occur at {rule['restock_location']}."
                    )
                if event.patient not in terminal_points:
                    errors.append(f"{caregiver_id} restock event {event.seq} uses unknown terminal {event.patient}.")
                    continue
                expected = float(rule["restock_minutes"])
                if abs((event.end - event.start) - expected) > EPS:
                    errors.append(
                        f"{caregiver_id} restock event {event.seq} for {kit} has duration "
                        f"{event.end - event.start}, expected {expected}."
                    )
                travel = travel_time(current_location, event.patient, data)
                if event.start + EPS < current_time + travel:
                    errors.append(f"{caregiver_id} restock event {event.seq} violates travel timing.")
                route_travel += travel
                route_service += event.end - event.start
                current_time = event.end
                current_location = event.patient
                contaminated_kits.discard(kit)
                continue

            if event.is_lunch:
                lunch_by_caregiver[caregiver_id].append(event)
                if not caregiver.get("lunch_break", False):
                    errors.append(f"{caregiver_id} submitted a lunch break but has no lunch expectation.")
                if event.patient not in patients and event.patient not in terminal_points:
                    errors.append(f"{caregiver_id} lunch event uses unknown location {event.patient}.")
                    continue
                if event.patient in patients:
                    if event.patient not in route_service_patients:
                        errors.append(f"{caregiver_id} lunch event {event.seq} is at patient {event.patient}, who is not on that route.")
                    same_patient_services = [svc for svc in route_service_events if svc.patient == event.patient]
                    lunch_allowed = any(
                        to_bool(service_requirements[svc.service]["require_same_location_lunch_allowed"])
                        for svc in same_patient_services
                    )
                    if not lunch_allowed:
                        errors.append(f"{caregiver_id} lunch event {event.seq} is not allowed at patient {event.patient}.")
                travel = travel_time(current_location, event.patient, data)
                if event.start + EPS < current_time + travel:
                    errors.append(f"{caregiver_id} lunch event {event.seq} violates travel timing.")
                route_travel += travel
                if event.start + EPS < float(lunch_spec.get("start", 0)) or event.end - EPS > float(lunch_spec.get("end", math.inf)):
                    errors.append(f"{caregiver_id} lunch event {event.seq} is outside the lunch window.")
                if event.end - event.start + EPS < float(lunch_spec.get("min_duration", 0)):
                    errors.append(f"{caregiver_id} lunch event {event.seq} is shorter than the minimum lunch length.")
                current_time = event.end
                current_location = event.patient
                route_lunch += event.end - event.start
                continue

            if event.patient not in patients:
                continue
            attrs = patient_attributes[event.patient]
            req = service_requirements.get(event.service, {})
            kit = req.get("kit_id", "").strip()
            if kit and kit in contaminated_kits:
                errors.append(
                    f"{caregiver_id} uses {kit} at {event.patient}/{event.service} after contact-precaution use "
                    "without a prior terminal restock event."
                )
            travel = travel_time(current_location, event.patient, data)
            physical_arrival = current_time + travel
            if event.start + EPS < physical_arrival:
                errors.append(
                    f"{caregiver_id} event {event.seq} violates route timing: starts at {event.start}, "
                    f"earliest arrival is {physical_arrival}."
                )

            if prev_service is not None:
                prev_attr = patient_attributes[prev_service.patient]
                curr_attr = patient_attributes[event.patient]
                if prev_attr["infection_status"] == "contact_precaution" and curr_attr["infection_status"] == "standard":
                    cleanup = float(service_requirements[prev_service.service]["cleanup_after_contact"])
                    direct_travel = travel_time(prev_service.patient, event.patient, data)
                    cleanup_ready = prev_service.end + direct_travel + cleanup
                    if event.start + EPS < cleanup_ready:
                        errors.append(
                            f"{caregiver_id} needs cleanup after {prev_service.patient}/{prev_service.service} "
                            f"before visiting {event.patient}."
                        )

            if current_location not in terminal_points:
                cost_raw["total_waiting_time"] += max(0.0, event.start - physical_arrival)
            route_travel += travel
            route_service += event.end - event.start
            current_time = event.end
            current_location = event.patient
            prev_service = event
            if kit in kit_restock_rules:
                rule = kit_restock_rules[kit]
                if attrs["infection_status"] == rule["trigger_infection_status"]:
                    contaminated_kits.add(kit)

            active_patients_by_caregiver[caregiver_id].add(event.patient)
            if attrs["acuity"] == "high":
                high_acuity_by_caregiver[caregiver_id].add(event.patient)
            profile = caregiver_profiles[caregiver_id]
            if attrs["territory"] != profile["territory"]:
                out_territory_by_caregiver[caregiver_id].add(event.patient)

        return_travel = travel_time(current_location, caregiver["arrival_point"], data) if route else 0.0
        route_travel += return_travel
        return_time = current_time + return_travel if route else shift_start
        extra = max(0.0, return_time - shift_end)
        if extra > EPS and weights.get("total_extra_time") == "HARD":
            errors.append(f"{caregiver_id} works overtime, which is not allowed.")
        cost_raw["travel_time"] += route_travel
        cost_raw["total_extra_time"] += extra
        paid_span = max(shift_end, return_time) - shift_start
        idle_by_caregiver[caregiver_id] = max(0.0, paid_span - route_travel - route_service - route_lunch)

    cost_raw["max_idle_time"] = max(idle_by_caregiver.values()) if idle_by_caregiver else 0.0

    for caregiver_id, caregiver in caregivers.items():
        if caregiver.get("lunch_break", False):
            lunches = lunch_by_caregiver.get(caregiver_id, [])
            if len(lunches) == 0:
                cost_raw["missed_lunch_break"] += 1
            elif len(lunches) > 1:
                errors.append(f"{caregiver_id} has more than one lunch event.")

    for caregiver_id, profile in caregiver_profiles.items():
        out_count = len(out_territory_by_caregiver.get(caregiver_id, set()))
        high_count = len(high_acuity_by_caregiver.get(caregiver_id, set()))
        if out_count > int(profile["max_out_of_territory_patients"]):
            errors.append(f"{caregiver_id} exceeds the out-of-territory allowance ({out_count}).")
        if high_count > int(profile["max_high_acuity_patients"]):
            errors.append(f"{caregiver_id} exceeds the high-acuity allowance ({high_count}).")

    # Shared equipment checks.
    events_by_kit: dict[str, list[Event]] = defaultdict(list)
    for event in service_events:
        req = service_requirements.get(event.service)
        if not req:
            continue
        kit = req.get("kit_id", "").strip()
        if kit:
            events_by_kit[kit].append(event)
    for event in events:
        if not event.is_restock:
            continue
        kit = event.restock_kit
        if kit in equipment_kits:
            events_by_kit[kit].append(event)

    for kit, kit_events in events_by_kit.items():
        meta = equipment_kits[kit]
        units = int(meta["available_units"])
        ordered = sorted(kit_events, key=lambda e: (e.start, e.end))
        if units == 1:
            for idx, event in enumerate(ordered):
                for other in ordered[idx + 1:]:
                    if other.start < event.end - EPS:
                        errors.append(f"Equipment kit {kit} is used by overlapping visits.")
                    elif event.caregiver_id != other.caregiver_id:
                        handoff = float(meta["handoff_minutes"])
                        if other.start + EPS < event.end + handoff:
                            errors.append(f"Equipment kit {kit} changes caregivers without the required handoff time.")
                        break
        else:
            for event in ordered:
                simultaneous = sum(1 for other in ordered if other.start < event.end - EPS and event.start < other.end - EPS)
                if simultaneous > units:
                    errors.append(f"Equipment kit {kit} is used by {simultaneous} visits at once, but only {units} unit(s) exist.")
                    break

    score = 0.0
    weighted: dict[str, float] = {}
    for name, raw in cost_raw.items():
        weighted[name] = weight_value(weights.get(name)) * raw
        score += weighted[name]

    result = {
        "feasible": len(errors) == 0,
        "score": score,
        "cost_raw": dict(sorted(cost_raw.items())),
        "cost_weighted": dict(sorted(weighted.items())),
        "errors": errors,
        "served_patients": sorted(visited_patients),
        "served_service_count": len(service_events),
    }
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate a home healthcare routing solution.")
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON only.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = evaluate(args.solution, args.env_dir)
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(json.dumps(result, indent=2, sort_keys=True))
    if not result["feasible"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
