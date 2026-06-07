#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import sys
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    sys.path.insert(0, str(_THIS_FILE.parents[3] / "scripts"))
import scip_compat as gp
from scip_compat import SCIP

from evaluate_solution import DEFAULT_ENV_DIR, EPS, evaluate, load_data, travel_time, weight_value


def build_jobs(data: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, list[str]]]:
    jobs: dict[str, dict[str, Any]] = {}
    jobs_by_patient: dict[str, list[str]] = {}
    for patient_id, patient in data["patients"].items():
        patient_jobs: list[str] = []
        for req in patient["required_services"]:
            service = req["service"]
            job_id = f"{patient_id}__{service}"
            jobs[job_id] = {
                "patient": patient_id,
                "service": service,
                "duration": float(req["duration"]),
                "optional": bool(patient.get("optional", False)),
                "time_windows": patient["time_windows"],
            }
            patient_jobs.append(job_id)
        jobs_by_patient[patient_id] = patient_jobs
    return jobs, jobs_by_patient


def first_time_window(job: dict[str, Any]) -> tuple[float, float]:
    windows = job["time_windows"]
    # This instance has one window per patient; keep the helper explicit so the
    # reference fails loudly if a future seed changes that.
    if len(windows) != 1:
        raise ValueError("Reference solver expects one time window per patient.")
    return float(windows[0]["start"]), float(windows[0]["end"])


def is_lunch_node(node: str) -> bool:
    return node.startswith("LUNCH__")


def is_restock_node(node: str) -> bool:
    return node.startswith("RESTOCK__")


def restock_node(caregiver_id: str, kit_id: str) -> str:
    return f"RESTOCK__{caregiver_id}__{kit_id}"


def restock_node_kit(node: str) -> str:
    return node.split("__", 2)[2]


def node_location(node: str, caregiver_id: str, jobs: dict[str, dict[str, Any]], data: dict[str, Any]) -> str:
    if is_lunch_node(node):
        return data["caregivers"][caregiver_id]["departing_point"]
    if is_restock_node(node):
        kit = restock_node_kit(node)
        return data["kit_restock_rules"][kit]["restock_location"]
    return jobs[node]["patient"]


def node_duration(node: str, jobs: dict[str, dict[str, Any]], data: dict[str, Any]) -> float:
    if is_lunch_node(node):
        return float(data["instance"]["lunch_breaks"]["min_duration"])
    if is_restock_node(node):
        kit = restock_node_kit(node)
        return float(data["kit_restock_rules"][kit]["restock_minutes"])
    return float(jobs[node]["duration"])


def cleanup_between(left: str, right: str, jobs: dict[str, dict[str, Any]], data: dict[str, Any]) -> float:
    if is_lunch_node(left) or is_lunch_node(right) or is_restock_node(left) or is_restock_node(right):
        return 0.0
    left_job = jobs[left]
    right_job = jobs[right]
    left_attr = data["patient_attributes"][left_job["patient"]]
    right_attr = data["patient_attributes"][right_job["patient"]]
    if left_attr["infection_status"] == "contact_precaution" and right_attr["infection_status"] == "standard":
        return float(data["service_requirements"][left_job["service"]]["cleanup_after_contact"])
    return 0.0


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[gp.Model, dict[str, Any]]:
    data = load_data(env_dir)
    jobs, jobs_by_patient = build_jobs(data)
    caregivers = data["caregivers"]
    patients = data["patients"]
    terminal_points = data["terminal_points"]
    weights = data["instance"]["metadata"]["cost_components"]
    service_requirements = data["service_requirements"]
    equipment_kits = data["equipment_kits"]
    caregiver_profiles = data["caregiver_profiles"]
    patient_attributes = data["patient_attributes"]
    handoff_rules = data["handoff_rules"]
    kit_restock_rules = data["kit_restock_rules"]
    caregiver_history = data["caregiver_history"]
    lunch_spec = data["instance"]["lunch_breaks"]
    horizon = float(data["instance"]["metadata"].get("horizon", 600))
    big_m = horizon + 1000.0

    model = gp.Model("home_healthcare_routing_reference")

    optional_patients = [p for p, row in patients.items() if bool(row.get("optional", False))]
    served = model.addVars(patients.keys(), vtype=SCIP.BINARY, name="served")
    for patient_id, row in patients.items():
        if not bool(row.get("optional", False)):
            model.addConstr(served[patient_id] == 1, name=f"mandatory[{patient_id}]")

    allowed: dict[tuple[str, str], bool] = {}
    assign_keys: list[tuple[str, str]] = []
    for job_id, job in jobs.items():
        service = job["service"]
        for caregiver_id, caregiver in caregivers.items():
            ok = service in set(caregiver.get("abilities", []))
            allowed[job_id, caregiver_id] = ok
            if ok:
                assign_keys.append((job_id, caregiver_id))

    x = model.addVars(assign_keys, vtype=SCIP.BINARY, name="assign")
    start = model.addVars(jobs.keys(), lb=0.0, ub=horizon + 500.0, name="start")
    tardiness = model.addVars(jobs.keys(), lb=0.0, name="tardiness")
    highest_tardiness = model.addVar(lb=0.0, name="highest_tardiness")
    patient_caregiver = model.addVars(patients.keys(), caregivers.keys(), vtype=SCIP.BINARY, name="patient_caregiver")

    for patient_id, patient_jobs in jobs_by_patient.items():
        for job_id in patient_jobs:
            model.addConstr(
                gp.quicksum(x[job_id, c] for c in caregivers if (job_id, c) in x) == served[patient_id],
                name=f"cover[{job_id}]",
            )
        for caregiver_id in caregivers:
            related = [job_id for job_id in patient_jobs if (job_id, caregiver_id) in x]
            if related:
                for job_id in related:
                    model.addConstr(patient_caregiver[patient_id, caregiver_id] >= x[job_id, caregiver_id])
                model.addConstr(
                    patient_caregiver[patient_id, caregiver_id] <= gp.quicksum(x[job_id, caregiver_id] for job_id in related),
                    name=f"patient_caregiver_link[{patient_id},{caregiver_id}]",
                )
            else:
                model.addConstr(patient_caregiver[patient_id, caregiver_id] == 0)

    for job_id, job in jobs.items():
        tw_start, tw_end = first_time_window(job)
        patient_id = job["patient"]
        duration = job["duration"]
        model.addConstr(start[job_id] >= tw_start - big_m * (1 - served[patient_id]), name=f"window_open[{job_id}]")
        model.addConstr(tardiness[job_id] >= start[job_id] + duration - tw_end - big_m * (1 - served[patient_id]), name=f"tardy[{job_id}]")
        model.addConstr(highest_tardiness >= tardiness[job_id], name=f"highest_tardy[{job_id}]")

    lunch_caregivers = [c for c, row in caregivers.items() if bool(row.get("lunch_break", False))]
    lunch = model.addVars(lunch_caregivers, vtype=SCIP.BINARY, name="lunch")
    lunch_start = model.addVars(lunch_caregivers, lb=0.0, ub=horizon + 500.0, name="lunch_start")
    for caregiver_id in lunch_caregivers:
        model.addConstr(lunch_start[caregiver_id] >= float(lunch_spec["start"]) - big_m * (1 - lunch[caregiver_id]))
        model.addConstr(
            lunch_start[caregiver_id] + float(lunch_spec["min_duration"])
            <= float(lunch_spec["end"]) + big_m * (1 - lunch[caregiver_id])
        )

    restock_keys: list[tuple[str, str]] = []
    for caregiver_id in caregivers:
        caregiver_kits = {
            service_requirements[jobs[job_id]["service"]].get("kit_id", "").strip()
            for job_id in jobs
            if (job_id, caregiver_id) in x
        }
        for kit in sorted(caregiver_kits & set(kit_restock_rules)):
            restock_keys.append((caregiver_id, kit))
    restock = model.addVars(restock_keys, vtype=SCIP.BINARY, name="restock")
    restock_start = model.addVars(restock_keys, lb=0.0, ub=horizon + 500.0, name="restock_start")

    use_route = model.addVars(caregivers.keys(), vtype=SCIP.BINARY, name="use_route")
    extra_time = model.addVars(caregivers.keys(), lb=0.0, name="extra_time")
    idle_time = model.addVars(caregivers.keys(), lb=0.0, name="idle_time")
    max_idle_time = model.addVar(lb=0.0, name="max_idle_time")

    nodes_by_caregiver: dict[str, list[str]] = {}
    active_expr: dict[tuple[str, str], gp.Var | gp.LinExpr] = {}
    time_expr: dict[tuple[str, str], gp.Var] = {}
    for caregiver_id in caregivers:
        nodes = [job_id for job_id in jobs if (job_id, caregiver_id) in x]
        if caregiver_id in lunch_caregivers:
            nodes.append(f"LUNCH__{caregiver_id}")
        for c, kit in restock_keys:
            if c == caregiver_id:
                nodes.append(restock_node(caregiver_id, kit))
        nodes_by_caregiver[caregiver_id] = nodes
        for node in nodes:
            if is_lunch_node(node):
                active_expr[caregiver_id, node] = lunch[caregiver_id]
                time_expr[caregiver_id, node] = lunch_start[caregiver_id]
            elif is_restock_node(node):
                kit = restock_node_kit(node)
                active_expr[caregiver_id, node] = restock[caregiver_id, kit]
                time_expr[caregiver_id, node] = restock_start[caregiver_id, kit]
            else:
                active_expr[caregiver_id, node] = x[node, caregiver_id]
                time_expr[caregiver_id, node] = start[node]

    arc_keys: list[tuple[str, str, str]] = []
    for caregiver_id, nodes in nodes_by_caregiver.items():
        for node in nodes:
            arc_keys.append((caregiver_id, "START", node))
            arc_keys.append((caregiver_id, node, "END"))
        for left in nodes:
            for right in nodes:
                if left != right:
                    arc_keys.append((caregiver_id, left, right))
    arc = model.addVars(arc_keys, vtype=SCIP.BINARY, name="arc")

    travel_expr_by_caregiver: dict[str, gp.LinExpr] = {}
    service_expr_by_caregiver: dict[str, gp.LinExpr] = {}
    lunch_expr_by_caregiver: dict[str, gp.LinExpr] = {}
    waiting_terms: list[gp.Var] = []

    for caregiver_id, caregiver in caregivers.items():
        nodes = nodes_by_caregiver[caregiver_id]
        if nodes:
            model.addConstr(gp.quicksum(arc[caregiver_id, "START", n] for n in nodes) == use_route[caregiver_id])
            model.addConstr(gp.quicksum(arc[caregiver_id, n, "END"] for n in nodes) == use_route[caregiver_id])
        active_total = gp.quicksum(active_expr[caregiver_id, n] for n in nodes)
        model.addConstr(active_total >= use_route[caregiver_id])
        for node in nodes:
            model.addConstr(active_expr[caregiver_id, node] <= use_route[caregiver_id])
            model.addConstr(
                gp.quicksum(arc[caregiver_id, left, node] for left in ["START", *nodes] if left != node)
                == active_expr[caregiver_id, node],
                name=f"inflow[{caregiver_id},{node}]",
            )
            model.addConstr(
                gp.quicksum(arc[caregiver_id, node, right] for right in [*nodes, "END"] if right != node)
                == active_expr[caregiver_id, node],
                name=f"outflow[{caregiver_id},{node}]",
            )

        shift = caregiver.get("working_shift") or {"start": 0, "end": horizon}
        shift_start = float(shift["start"])
        shift_end = float(shift["end"])
        start_loc = caregiver["departing_point"]
        end_loc = caregiver["arrival_point"]

        travel_terms: list[gp.LinExpr] = []
        service_terms: list[gp.LinExpr] = []
        lunch_terms: list[gp.LinExpr] = []

        for node in nodes:
            loc = node_location(node, caregiver_id, jobs, data)
            dur = node_duration(node, jobs, data)
            travel = travel_time(start_loc, loc, data)
            model.addConstr(
                time_expr[caregiver_id, node] >= shift_start + travel - big_m * (1 - arc[caregiver_id, "START", node]),
                name=f"time_start[{caregiver_id},{node}]",
            )
            travel_terms.append(travel * arc[caregiver_id, "START", node])

            travel_back = travel_time(loc, end_loc, data)
            model.addConstr(
                extra_time[caregiver_id] >= time_expr[caregiver_id, node] + dur + travel_back - shift_end
                - big_m * (1 - arc[caregiver_id, node, "END"]),
                name=f"return[{caregiver_id},{node}]",
            )
            travel_terms.append(travel_back * arc[caregiver_id, node, "END"])

            if is_lunch_node(node):
                lunch_terms.append(dur * active_expr[caregiver_id, node])
            else:
                service_terms.append(dur * active_expr[caregiver_id, node])

        for left in nodes:
            left_loc = node_location(left, caregiver_id, jobs, data)
            left_dur = node_duration(left, jobs, data)
            for right in nodes:
                if left == right:
                    continue
                right_loc = node_location(right, caregiver_id, jobs, data)
                travel = travel_time(left_loc, right_loc, data)
                buffer = cleanup_between(left, right, jobs, data)
                model.addConstr(
                    time_expr[caregiver_id, right] >= time_expr[caregiver_id, left] + left_dur + travel + buffer
                    - big_m * (1 - arc[caregiver_id, left, right]),
                    name=f"time_arc[{caregiver_id},{left},{right}]",
                )
                travel_terms.append(travel * arc[caregiver_id, left, right])
                if left_loc not in terminal_points and not is_lunch_node(right) and not is_restock_node(right):
                    wait = model.addVar(lb=0.0, name=f"wait[{caregiver_id},{left},{right}]")
                    model.addConstr(
                        wait
                        >= time_expr[caregiver_id, right] - (time_expr[caregiver_id, left] + left_dur + travel)
                        - big_m * (1 - arc[caregiver_id, left, right]),
                        name=f"wait_lb[{caregiver_id},{left},{right}]",
                    )
                    model.addConstr(wait <= big_m * arc[caregiver_id, left, right], name=f"wait_active[{caregiver_id},{left},{right}]")
                    waiting_terms.append(wait)

        travel_expr = gp.quicksum(travel_terms)
        service_expr = gp.quicksum(service_terms)
        lunch_expr = gp.quicksum(lunch_terms)
        travel_expr_by_caregiver[caregiver_id] = travel_expr
        service_expr_by_caregiver[caregiver_id] = service_expr
        lunch_expr_by_caregiver[caregiver_id] = lunch_expr
        model.addConstr(
            idle_time[caregiver_id] >= (shift_end - shift_start) + extra_time[caregiver_id]
            - travel_expr - service_expr - lunch_expr,
            name=f"idle[{caregiver_id}]",
        )
        model.addConstr(max_idle_time >= idle_time[caregiver_id])

    for row in handoff_rules:
        patient_id = row["patient_id"]
        first = f"{patient_id}__{row['first_service_id']}"
        second = f"{patient_id}__{row['second_service_id']}"
        if first not in jobs or second not in jobs:
            continue
        model.addConstr(start[second] - (start[first] + jobs[first]["duration"]) >= float(row["min_gap_minutes"]) - big_m * (1 - served[patient_id]))
        model.addConstr(start[second] - (start[first] + jobs[first]["duration"]) <= float(row["max_gap_minutes"]) + big_m * (1 - served[patient_id]))
        if row["caregiver_relation"] == "different":
            for caregiver_id in caregivers:
                if (first, caregiver_id) in x and (second, caregiver_id) in x:
                    model.addConstr(x[first, caregiver_id] + x[second, caregiver_id] <= 1)
        elif row["caregiver_relation"] == "same":
            for caregiver_id in caregivers:
                if (first, caregiver_id) in x and (second, caregiver_id) in x:
                    model.addConstr(x[first, caregiver_id] == x[second, caregiver_id])

    for patient_id, patient in patients.items():
        sync = patient.get("synchronization")
        if not sync or len(jobs_by_patient[patient_id]) != 2:
            continue
        first, second = jobs_by_patient[patient_id]
        if sync["type"] == "simultaneous":
            model.addConstr(start[first] == start[second])
        elif sync["type"] == "sequential":
            gap = start[second] - (start[first] + jobs[first]["duration"])
            model.addConstr(gap >= float(sync["distance"]["min"]) - big_m * (1 - served[patient_id]))
            model.addConstr(gap <= float(sync["distance"]["max"]) + big_m * (1 - served[patient_id]))

    for caregiver_id, profile in caregiver_profiles.items():
        out_terms = []
        high_terms = []
        for patient_id, attrs in patient_attributes.items():
            if attrs["territory"] != profile["territory"]:
                out_terms.append(patient_caregiver[patient_id, caregiver_id])
            if attrs["acuity"] == "high":
                high_terms.append(patient_caregiver[patient_id, caregiver_id])
        model.addConstr(gp.quicksum(out_terms) <= int(profile["max_out_of_territory_patients"]))
        model.addConstr(gp.quicksum(high_terms) <= int(profile["max_high_acuity_patients"]))

    for caregiver_id, history in caregiver_history.items():
        if caregiver_id not in caregivers or history.get("applies_to") != "high_or_contact":
            continue
        ready = float(history["recovery_ready_minute"])
        for job_id, job in jobs.items():
            if (job_id, caregiver_id) not in x:
                continue
            attrs = patient_attributes[job["patient"]]
            restricted = attrs["acuity"] == "high" or attrs["infection_status"] == "contact_precaution"
            if restricted:
                model.addConstr(
                    start[job_id] >= ready - big_m * (1 - x[job_id, caregiver_id]),
                    name=f"recovery_ready[{caregiver_id},{job_id}]",
                )

    kit_jobs: dict[str, list[str]] = {}
    for job_id, job in jobs.items():
        kit = service_requirements[job["service"]].get("kit_id", "").strip()
        if kit:
            kit_jobs.setdefault(kit, []).append(job_id)

    restock_need_terms: dict[tuple[str, str], list[gp.Var]] = {key: [] for key in restock_keys}
    for caregiver_id, kit in restock_keys:
        rule = kit_restock_rules[kit]
        restock_loc = rule["restock_location"]
        restock_minutes = float(rule["restock_minutes"])
        contact_jobs = [
            job_id
            for job_id in kit_jobs.get(kit, [])
            if (job_id, caregiver_id) in x
            and patient_attributes[jobs[job_id]["patient"]]["infection_status"] == rule["trigger_infection_status"]
        ]
        same_kit_jobs = [job_id for job_id in kit_jobs.get(kit, []) if (job_id, caregiver_id) in x]
        for contact in contact_jobs:
            for later in same_kit_jobs:
                if later == contact:
                    continue
                later_after_contact = model.addVar(
                    vtype=SCIP.BINARY,
                    name=f"later_after_contact[{caregiver_id},{kit},{contact},{later}]",
                )
                model.addConstr(
                    start[later] >= start[contact] + jobs[contact]["duration"]
                    - big_m * (1 - later_after_contact)
                    - big_m * (2 - x[contact, caregiver_id] - x[later, caregiver_id]),
                    name=f"contact_before_later[{caregiver_id},{contact},{later}]",
                )
                model.addConstr(
                    start[contact] >= start[later] + jobs[later]["duration"]
                    - big_m * later_after_contact
                    - big_m * (2 - x[contact, caregiver_id] - x[later, caregiver_id]),
                    name=f"later_before_contact[{caregiver_id},{contact},{later}]",
                )
                need = model.addVar(vtype=SCIP.BINARY, name=f"restock_needed[{caregiver_id},{kit},{contact},{later}]")
                model.addConstr(need <= x[contact, caregiver_id])
                model.addConstr(need <= x[later, caregiver_id])
                model.addConstr(need <= later_after_contact)
                model.addConstr(need >= x[contact, caregiver_id] + x[later, caregiver_id] + later_after_contact - 2)
                model.addConstr(restock[caregiver_id, kit] >= need)
                model.addConstr(
                    restock_start[caregiver_id, kit]
                    >= start[contact]
                    + jobs[contact]["duration"]
                    + travel_time(jobs[contact]["patient"], restock_loc, data)
                    - big_m * (1 - need),
                    name=f"restock_after_contact[{caregiver_id},{kit},{contact},{later}]",
                )
                model.addConstr(
                    start[later]
                    >= restock_start[caregiver_id, kit]
                    + restock_minutes
                    + travel_time(restock_loc, jobs[later]["patient"], data)
                    - big_m * (1 - need),
                    name=f"reuse_after_restock[{caregiver_id},{kit},{contact},{later}]",
                )
                restock_need_terms[caregiver_id, kit].append(need)

    for key, need_terms in restock_need_terms.items():
        if need_terms:
            model.addConstr(restock[key] <= gp.quicksum(need_terms), name=f"restock_only_if_needed[{key[0]},{key[1]}]")
        else:
            model.addConstr(restock[key] == 0, name=f"restock_not_needed[{key[0]},{key[1]}]")

    for kit, kit_job_ids in kit_jobs.items():
        if int(equipment_kits[kit]["available_units"]) != 1:
            continue
        handoff = float(equipment_kits[kit]["handoff_minutes"])
        for i, left in enumerate(kit_job_ids):
            for right in kit_job_ids[i + 1:]:
                order = model.addVar(vtype=SCIP.BINARY, name=f"kit_order[{kit},{left},{right}]")
                left_patient = jobs[left]["patient"]
                right_patient = jobs[right]["patient"]
                model.addConstr(
                    start[right] >= start[left] + jobs[left]["duration"]
                    - big_m * (1 - order) - big_m * (2 - served[left_patient] - served[right_patient])
                )
                model.addConstr(
                    start[left] >= start[right] + jobs[right]["duration"]
                    - big_m * order - big_m * (2 - served[left_patient] - served[right_patient])
                )
                for left_caregiver in caregivers:
                    if (left, left_caregiver) not in x:
                        continue
                    for right_caregiver in caregivers:
                        if left_caregiver == right_caregiver or (right, right_caregiver) not in x:
                            continue
                        model.addConstr(
                            start[right] >= start[left] + jobs[left]["duration"] + handoff
                            - big_m * (1 - order)
                            - big_m * (2 - x[left, left_caregiver] - x[right, right_caregiver]),
                            name=f"kit_handoff[{kit},{left},{left_caregiver},{right},{right_caregiver}]",
                        )
                        model.addConstr(
                            start[left] >= start[right] + jobs[right]["duration"] + handoff
                            - big_m * order
                            - big_m * (2 - x[left, left_caregiver] - x[right, right_caregiver]),
                            name=f"kit_handoff[{kit},{right},{right_caregiver},{left},{left_caregiver}]",
                        )

    kit_resource_uses: dict[str, list[dict[str, Any]]] = {kit: [] for kit in equipment_kits}
    for kit, kit_job_ids in kit_jobs.items():
        for job_id in kit_job_ids:
            for caregiver_id in caregivers:
                if (job_id, caregiver_id) not in x:
                    continue
                kit_resource_uses[kit].append(
                    {
                        "label": f"{job_id}@{caregiver_id}",
                        "caregiver": caregiver_id,
                        "time": start[job_id],
                        "duration": float(jobs[job_id]["duration"]),
                        "active": x[job_id, caregiver_id],
                        "is_restock": False,
                    }
                )
    for caregiver_id, kit in restock_keys:
        rule = kit_restock_rules[kit]
        kit_resource_uses[kit].append(
            {
                "label": restock_node(caregiver_id, kit),
                "caregiver": caregiver_id,
                "time": restock_start[caregiver_id, kit],
                "duration": float(rule["restock_minutes"]),
                "active": restock[caregiver_id, kit],
                "is_restock": True,
            }
        )
    for kit, uses in kit_resource_uses.items():
        if int(equipment_kits[kit]["available_units"]) != 1:
            continue
        handoff = float(equipment_kits[kit]["handoff_minutes"])
        for i, left_use in enumerate(uses):
            for right_use in uses[i + 1:]:
                if not left_use["is_restock"] and not right_use["is_restock"]:
                    continue
                buffer = handoff if left_use["caregiver"] != right_use["caregiver"] else 0.0
                order = model.addVar(vtype=SCIP.BINARY, name=f"kit_restock_order[{kit},{left_use['label']},{right_use['label']}]")
                model.addConstr(
                    right_use["time"] >= left_use["time"] + left_use["duration"] + buffer
                    - big_m * (1 - order) - big_m * (2 - left_use["active"] - right_use["active"]),
                    name=f"kit_restock_resource[{kit},{left_use['label']},{right_use['label']}]",
                )
                model.addConstr(
                    left_use["time"] >= right_use["time"] + right_use["duration"] + buffer
                    - big_m * order - big_m * (2 - left_use["active"] - right_use["active"]),
                    name=f"kit_restock_resource[{kit},{right_use['label']},{left_use['label']}]",
                )

    preference_cost = []
    for job_id, job in jobs.items():
        preferred = patients[job["patient"]].get("preferred_caregivers")
        if not preferred:
            continue
        preferred_set = set(preferred)
        for caregiver_id in caregivers:
            if (job_id, caregiver_id) in x and caregiver_id not in preferred_set:
                preference_cost.append(x[job_id, caregiver_id])

    total_travel = gp.quicksum(travel_expr_by_caregiver.values())
    total_waiting = gp.quicksum(waiting_terms)
    total_extra = gp.quicksum(extra_time.values())
    total_tardy = gp.quicksum(tardiness[j] for j in jobs)
    optional_skips = gp.quicksum(1 - served[p] for p in optional_patients)
    missed_lunch = gp.quicksum(1 - lunch[c] for c in lunch_caregivers)
    total_preference = gp.quicksum(preference_cost)

    model.setObjective(
        weight_value(weights.get("travel_time")) * total_travel
        + weight_value(weights.get("total_waiting_time")) * total_waiting
        + weight_value(weights.get("total_tardiness")) * total_tardy
        + weight_value(weights.get("highest_tardiness")) * highest_tardiness
        + weight_value(weights.get("total_extra_time")) * total_extra
        + weight_value(weights.get("max_idle_time")) * max_idle_time
        + weight_value(weights.get("caregiver_preferences")) * total_preference
        + weight_value(weights.get("optional_patients")) * optional_skips
        + weight_value(weights.get("missed_lunch_break")) * missed_lunch,
        SCIP.MINIMIZE,
    )

    payload = {
        "data": data,
        "jobs": jobs,
        "nodes_by_caregiver": nodes_by_caregiver,
        "arc": arc,
        "x": x,
        "start": start,
        "lunch": lunch,
        "lunch_start": lunch_start,
        "restock": restock,
        "restock_start": restock_start,
    }
    return model, payload


def write_solution(path: Path, payload: dict[str, Any]) -> None:
    data = payload["data"]
    jobs = payload["jobs"]
    nodes_by_caregiver = payload["nodes_by_caregiver"]
    arc = payload["arc"]
    start = payload["start"]
    lunch = payload["lunch"]
    lunch_start = payload["lunch_start"]
    restock = payload["restock"]
    restock_start = payload["restock_start"]
    lunch_duration = float(data["instance"]["lunch_breaks"]["min_duration"])

    def emit_time(value: float) -> float:
        return round(max(0.0, value + 1e-4), 6)

    routes = []
    for caregiver_id in sorted(data["caregivers"]):
        caregiver = data["caregivers"][caregiver_id]
        nodes = nodes_by_caregiver[caregiver_id]
        if not nodes:
            continue
        route_nodes = []
        current = "START"
        while True:
            next_node = None
            for node in nodes if current == "START" else [*nodes, "END"]:
                if current == node:
                    continue
                key = (caregiver_id, current, node)
                if key in arc and arc[key].X > 0.5:
                    next_node = node
                    break
            if next_node is None or next_node == "END":
                break
            route_nodes.append(next_node)
            current = next_node

        locations = []
        for node in route_nodes:
            if is_lunch_node(node):
                if lunch[caregiver_id].X < 0.5:
                    continue
                s = float(lunch_start[caregiver_id].X)
                locations.append(
                    {
                        "patient": data["caregivers"][caregiver_id]["departing_point"],
                        "service": "lunch_break",
                        "arrival_time": emit_time(s),
                        "departure_time": emit_time(s + lunch_duration),
                    }
                )
            elif is_restock_node(node):
                kit = restock_node_kit(node)
                if restock[caregiver_id, kit].X < 0.5:
                    continue
                rule = data["kit_restock_rules"][kit]
                duration = float(rule["restock_minutes"])
                s = float(restock_start[caregiver_id, kit].X)
                locations.append(
                    {
                        "patient": rule["restock_location"],
                        "service": f"kit_restock:{kit}",
                        "arrival_time": emit_time(s),
                        "departure_time": emit_time(s + duration),
                    }
                )
            else:
                job = jobs[node]
                s = float(start[node].X)
                locations.append(
                    {
                        "patient": job["patient"],
                        "service": job["service"],
                        "arrival_time": emit_time(s),
                        "departure_time": emit_time(s + float(job["duration"])),
                    }
                )
        if locations:
            current_location = caregiver["departing_point"]
            current_time = float(caregiver["working_shift"]["start"])
            for item in locations:
                duration = float(item["departure_time"]) - float(item["arrival_time"])
                earliest = current_time + travel_time(current_location, item["patient"], data)
                if float(item["arrival_time"]) + 1e-7 < earliest:
                    item["arrival_time"] = emit_time(earliest)
                    item["departure_time"] = emit_time(earliest + duration)
                current_time = float(item["departure_time"])
                current_location = item["patient"]
            routes.append({"caregiver_id": caregiver_id, "locations": locations})

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        json.dump({"routes": routes}, f, indent=2)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve the reference home healthcare routing model.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--solution", type=Path, default=DEFAULT_ENV_DIR / "submissions" / "solution.json")
    parser.add_argument("--time-limit", type=float, default=None)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    model, payload = build_model(args.env_dir)
    model.Params.SCIPGap = args.mip_gap
    if args.time_limit is not None:
        model.Params.TimeLimit = args.time_limit
    if args.quiet:
        model.Params.OutputFlag = 0
    model.optimize()
    if model.SolCount == 0:
        raise RuntimeError("Reference model did not find a solution.")
    write_solution(args.solution, payload)
    result = evaluate(args.solution, args.env_dir)
    print(
        json.dumps(
            {
                "solver_status": int(model.Status),
                "objective": model.ObjVal,
                "best_bound": model.ObjBound,
                "mip_gap": model.SCIPGap,
                "evaluation": result,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
