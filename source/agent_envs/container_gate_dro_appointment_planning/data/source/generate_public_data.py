#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def write_csv(name: str, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    path = ROOT / name
    with path.open("w", newline="", encoding="utf-8") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def main() -> None:
    config = {
        "planning_date": "2026-04-14",
        "slot_minutes": 60,
        "minimum_total_quota": 386,
        "maximum_total_quota": 492,
        "quota_admin_cost": 1.75,
        "extra_team_cost": 86.0,
        "team_work_unit_gain": 8.4,
        "max_extra_teams_per_slot": 7,
        "quota_ramp_limit": 54,
        "tail_risk_alpha": 0.75,
        "tail_risk_weight": 0.42,
        "emission_cap_penalty_note": "Slot-level drayage exposure caps are hard constraints, not soft penalties.",
    }
    (ROOT / "config.json").write_text(json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    slots = [
        ("S01", 1, "06:00", "07:00", 44, 15, 24, 708.0, 16),
        ("S02", 2, "07:00", "08:00", 48, 17, 28, 756.0, 18),
        ("S03", 3, "08:00", "09:00", 52, 18, 32, 794.0, 21),
        ("S04", 4, "09:00", "10:00", 50, 18, 34, 772.0, 23),
        ("S05", 5, "10:00", "11:00", 47, 17, 33, 739.0, 24),
        ("S06", 6, "11:00", "12:00", 45, 16, 31, 705.0, 23),
        ("S07", 7, "12:00", "13:00", 42, 14, 28, 661.0, 21),
        ("S08", 8, "13:00", "14:00", 43, 15, 26, 673.0, 21),
        ("S09", 9, "14:00", "15:00", 39, 13, 22, 638.0, 19),
        ("S10", 10, "15:00", "16:00", 35, 11, 18, 587.0, 16),
        ("S11", 11, "16:00", "17:00", 31, 10, 16, 541.0, 14),
        ("S12", 12, "17:00", "18:00", 27, 8, 13, 486.0, 12),
    ]
    write_csv(
        "time_slots.csv",
        [
            "slot_id",
            "slot_index",
            "start_time",
            "end_time",
            "base_gate_capacity",
            "queue_limit_trucks",
            "reefer_inspection_limit",
            "drayage_exposure_cap",
            "min_quota",
        ],
        [
            {
                "slot_id": slot_id,
                "slot_index": idx,
                "start_time": start,
                "end_time": end,
                "base_gate_capacity": gate,
                "queue_limit_trucks": queue,
                "reefer_inspection_limit": reefer,
                "drayage_exposure_cap": exposure,
                "min_quota": min_quota,
            }
            for slot_id, idx, start, end, gate, queue, reefer, exposure, min_quota in slots
        ],
    )

    classes = [
        ("dry_import_20", "Dry import 20ft pickup", "import", 4.5, 34, 2.1, 14.2, 0, 0, 12, "S01|S02|S03|S04|S05|S06|S07|S08|S09|S10|S11|S12", 0),
        ("dry_import_40", "Dry import 40ft pickup", "import", 5.1, 38, 2.3, 15.8, 0, 0, 12, "S01|S02|S03|S04|S05|S06|S07|S08|S09|S10|S11|S12", 0),
        ("export_laden_20", "Loaded export 20ft drop", "export", 4.7, 55, 2.0, 16.9, 0, 0, 8, "S01|S02|S03|S04|S05|S06|S07|S08", 1),
        ("export_laden_40", "Loaded export 40ft drop", "export", 5.4, 62, 2.4, 18.1, 0, 0, 8, "S01|S02|S03|S04|S05|S06|S07|S08", 1),
        ("reefer_export", "Reefer export with plug-in inspection", "reefer", 6.3, 88, 3.2, 20.4, 1, 0, 7, "S01|S02|S03|S04|S05|S06|S07", 1),
        ("hazmat_import", "Hazardous import pickup", "hazmat", 6.8, 96, 3.8, 23.2, 0, 1, 6, "S01|S02|S03|S04|S05|S06", 1),
        ("empty_return", "Empty return repositioning", "empty", 3.8, 24, 1.6, 11.5, 0, 0, 12, "S01|S02|S03|S04|S05|S06|S07|S08|S09|S10|S11|S12", 0),
        ("oog_export", "Out-of-gauge export requiring escort", "special", 7.6, 118, 4.5, 26.7, 0, 0, 6, "S01|S02|S03|S04|S05|S06", 1),
        ("customs_exam_import", "Import container routed through customs exam pad", "exam", 7.1, 104, 4.2, 24.6, 0, 0, 9, "S02|S03|S04|S05|S06|S07|S08|S09", 1),
    ]
    write_csv(
        "truck_classes.csv",
        [
            "class_id",
            "description",
            "flow_type",
            "work_units_default",
            "shortage_penalty",
            "waiting_cost_per_slot",
            "exposure_units",
            "reefer_flag",
            "hazmat_flag",
            "latest_service_slot",
            "allowed_slots",
            "cutoff_zero_queue",
        ],
        [
            {
                "class_id": cid,
                "description": desc,
                "flow_type": flow,
                "work_units_default": work,
                "shortage_penalty": pen,
                "waiting_cost_per_slot": wait,
                "exposure_units": exposure,
                "reefer_flag": reefer,
                "hazmat_flag": haz,
                "latest_service_slot": latest,
                "allowed_slots": allowed,
                "cutoff_zero_queue": cutoff,
            }
            for cid, desc, flow, work, pen, wait, exposure, reefer, haz, latest, allowed, cutoff in classes
        ],
    )

    blocks = [
        ("YB_A", "north_import_row", "import|empty", 30.8, 3, 1, 0, 0),
        ("YB_B", "south_import_row", "import|empty|hazmat", 28.9, 3, 0, 1, 0),
        ("YB_C", "export_stack_near_rail", "export|reefer|special", 27.6, 4, 1, 0, 1),
        ("YB_D", "reefer_crossdock", "reefer|export", 22.4, 3, 1, 0, 1),
        ("YB_E", "empty_and_oog_pad", "empty|special|hazmat", 21.7, 2, 0, 1, 0),
        ("YB_F", "customs_exam_pad", "exam|import|hazmat|special", 18.9, 2, 0, 1, 0),
    ]
    write_csv(
        "yard_blocks.csv",
        [
            "block_id",
            "description",
            "served_flow_types",
            "base_work_units",
            "max_extra_teams",
            "reefer_capable",
            "hazmat_capable",
            "rail_adjacent",
        ],
        [
            {
                "block_id": bid,
                "description": desc,
                "served_flow_types": flows,
                "base_work_units": base,
                "max_extra_teams": teams,
                "reefer_capable": reefer,
                "hazmat_capable": hazmat,
                "rail_adjacent": rail,
            }
            for bid, desc, flows, base, teams, reefer, hazmat, rail in blocks
        ],
    )

    eligibility: list[dict[str, object]] = []
    class_flow = {cid: flow for cid, _, flow, *_ in classes}
    for cid, _, flow, work, *_ in classes:
        for bid, _, flows, _, _, reefer_cap, hazmat_cap, rail in blocks:
            if flow not in flows.split("|"):
                continue
            if cid == "reefer_export" and not reefer_cap:
                continue
            if cid == "hazmat_import" and not hazmat_cap:
                continue
            if cid in {"export_laden_20", "export_laden_40", "reefer_export"} and not rail:
                continue
            factor = {
                "YB_A": 0.96,
                "YB_B": 1.04,
                "YB_C": 0.93,
                "YB_D": 1.08,
                "YB_E": 1.15,
                "YB_F": 1.12,
            }[bid]
            if class_flow[cid] == "empty":
                factor -= 0.08 if bid == "YB_E" else 0.0
            handling_cost = round(3.8 + work * factor * 0.71 + (1.6 if bid in {"YB_D", "YB_E"} else 0.0), 2)
            eligibility.append(
                {
                    "class_id": cid,
                    "block_id": bid,
                    "work_units": round(work * factor, 2),
                    "handling_cost": handling_cost,
                }
            )
    write_csv("class_block_eligibility.csv", ["class_id", "block_id", "work_units", "handling_cost"], eligibility)

    scenarios = [
        ("SC_BASE", 0.16, 1.00, "Nominal vessel exchange and routine gate staffing"),
        ("SC_MORNING_SURGE", 0.12, 0.94, "Early drayage surge plus two vessel gangs competing for import rows"),
        ("SC_RAIL_CUTOFF", 0.11, 0.97, "Rail cutoff compression for export stacks"),
        ("SC_REEFER_WAVE", 0.10, 0.93, "Reefer documentation wave and inspection slowdown"),
        ("SC_CRANE_OUTAGE", 0.10, 0.88, "Short crane outage in one import block and late lunch relief"),
        ("SC_CITY_CURFEW", 0.13, 0.86, "City traffic management reduces gate lanes after lunch"),
        ("SC_HAZMAT_HOLD", 0.08, 0.90, "Hazmat checks occupy the south import row"),
        ("SC_STACK_IMBALANCE", 0.10, 0.92, "Vessel discharge imbalance shifts yard block productivity"),
        ("SC_CUSTOMS_BACKLOG", 0.10, 0.89, "Customs exam backlog consumes inspection pads and slows late import pickups"),
    ]
    write_csv(
        "scenarios.csv",
        ["scenario_id", "probability", "gate_multiplier", "description"],
        [
            {"scenario_id": sid, "probability": prob, "gate_multiplier": gate, "description": desc}
            for sid, prob, gate, desc in scenarios
        ],
    )

    slot_idx = {slot_id: idx for slot_id, idx, *_ in slots}
    block_ids = [row[0] for row in blocks]
    scenario_ids = [row[0] for row in scenarios]
    capacity_rows: list[dict[str, object]] = []
    for sid in scenario_ids:
        for slot_id, idx, *_ in slots:
            for bid in block_ids:
                mult = 1.0
                if sid == "SC_MORNING_SURGE" and bid in {"YB_A", "YB_B"} and idx in {2, 3, 4}:
                    mult = 0.82
                elif sid == "SC_RAIL_CUTOFF" and bid in {"YB_C", "YB_D"} and idx in {5, 6, 7}:
                    mult = 0.86
                elif sid == "SC_REEFER_WAVE" and bid == "YB_D" and idx in {3, 4, 5, 6}:
                    mult = 0.78
                elif sid == "SC_CRANE_OUTAGE" and bid == "YB_A" and idx in {6, 7}:
                    mult = 0.62
                elif sid == "SC_CITY_CURFEW" and idx >= 7:
                    mult = 0.83 if bid in {"YB_A", "YB_C"} else 0.91
                elif sid == "SC_HAZMAT_HOLD" and bid in {"YB_B", "YB_E"} and idx in {2, 3, 4, 5}:
                    mult = 0.72
                elif sid == "SC_STACK_IMBALANCE" and bid in {"YB_C", "YB_E"} and idx in {4, 5, 6, 7, 8}:
                    mult = 0.79
                elif sid == "SC_CUSTOMS_BACKLOG" and bid == "YB_F" and idx in {4, 5, 6, 7, 8, 9}:
                    mult = 0.57
                elif sid == "SC_CUSTOMS_BACKLOG" and bid in {"YB_A", "YB_B"} and idx >= 7:
                    mult = 0.88
                capacity_rows.append(
                    {
                        "scenario_id": sid,
                        "slot_id": slot_id,
                        "block_id": bid,
                        "capacity_multiplier": round(mult, 3),
                    }
                )
    write_csv("scenario_block_capacity.csv", ["scenario_id", "slot_id", "block_id", "capacity_multiplier"], capacity_rows)

    base_profile = {
        "dry_import_20": [18, 24, 28, 26, 22, 18, 15, 14, 11, 8, 6, 4],
        "dry_import_40": [16, 20, 24, 23, 20, 17, 13, 12, 10, 7, 5, 4],
        "export_laden_20": [10, 13, 16, 19, 21, 18, 14, 10, 0, 0, 0, 0],
        "export_laden_40": [9, 12, 15, 18, 19, 17, 13, 8, 0, 0, 0, 0],
        "reefer_export": [4, 6, 9, 12, 13, 11, 8, 0, 0, 0, 0, 0],
        "hazmat_import": [5, 6, 7, 7, 6, 4, 0, 0, 0, 0, 0, 0],
        "empty_return": [11, 12, 13, 14, 13, 12, 11, 10, 8, 6, 5, 4],
        "oog_export": [2, 3, 4, 5, 5, 4, 0, 0, 0, 0, 0, 0],
        "customs_exam_import": [0, 4, 6, 8, 9, 8, 7, 6, 5, 0, 0, 0],
    }
    scenario_factor = {
        "SC_BASE": 1.00,
        "SC_MORNING_SURGE": 1.08,
        "SC_RAIL_CUTOFF": 1.03,
        "SC_REEFER_WAVE": 1.02,
        "SC_CRANE_OUTAGE": 0.96,
        "SC_CITY_CURFEW": 0.98,
        "SC_HAZMAT_HOLD": 1.01,
        "SC_STACK_IMBALANCE": 1.04,
        "SC_CUSTOMS_BACKLOG": 1.05,
    }
    class_bump = {
        "SC_BASE": {},
        "SC_MORNING_SURGE": {"dry_import_20": 1.16, "dry_import_40": 1.13, "empty_return": 0.91},
        "SC_RAIL_CUTOFF": {"export_laden_20": 1.21, "export_laden_40": 1.18, "reefer_export": 1.09},
        "SC_REEFER_WAVE": {"reefer_export": 1.32, "dry_import_20": 0.94},
        "SC_CRANE_OUTAGE": {"dry_import_20": 1.06, "dry_import_40": 1.08},
        "SC_CITY_CURFEW": {"empty_return": 1.13, "export_laden_40": 0.95},
        "SC_HAZMAT_HOLD": {"hazmat_import": 1.45, "dry_import_40": 0.96},
        "SC_STACK_IMBALANCE": {"oog_export": 1.34, "export_laden_20": 1.08},
        "SC_CUSTOMS_BACKLOG": {"customs_exam_import": 1.58, "dry_import_20": 1.08, "dry_import_40": 1.06},
    }
    demand_rows: list[dict[str, object]] = []
    for sid in scenario_ids:
        for cid, profile in base_profile.items():
            for slot_id in slot_idx:
                idx = slot_idx[slot_id]
                base = profile[idx - 1]
                if base == 0:
                    demand = 0
                else:
                    jitter = ((idx * 7 + len(cid) * 3 + len(sid)) % 5) - 2
                    demand = max(0, int(round(base * scenario_factor[sid] * class_bump[sid].get(cid, 1.0) + jitter)))
                demand_rows.append(
                    {
                        "scenario_id": sid,
                        "slot_id": slot_id,
                        "class_id": cid,
                        "requested_trucks": demand,
                    }
                )
    write_csv("scenario_demand.csv", ["scenario_id", "slot_id", "class_id", "requested_trucks"], demand_rows)

    mix_rows: list[dict[str, object]] = []
    for slot_id, idx in slot_idx.items():
        if idx <= 6:
            mix_rows.append(
                {
                    "slot_id": slot_id,
                    "rule_id": "inspection_fire_marshal",
                    "classes": "reefer_export|hazmat_import|oog_export|customs_exam_import",
                    "max_admissions": 29 if idx in {3, 4, 5} else 24,
                }
            )
    write_csv("slot_class_mix_limits.csv", ["slot_id", "rule_id", "classes", "max_admissions"], mix_rows)

    team_pool_rows: list[dict[str, object]] = []
    for slot_id, idx in slot_idx.items():
        team_pool_rows.append(
            {
                "slot_id": slot_id,
                "pool_id": "rtg_import_swing_pool",
                "blocks": "YB_A|YB_B|YB_F",
                "max_extra_teams": 5 if idx <= 8 else 4,
            }
        )
        team_pool_rows.append(
            {
                "slot_id": slot_id,
                "pool_id": "rail_reefer_swing_pool",
                "blocks": "YB_C|YB_D",
                "max_extra_teams": 5 if idx <= 7 else 3,
            }
        )
    write_csv("team_pool_limits.csv", ["slot_id", "pool_id", "blocks", "max_extra_teams"], team_pool_rows)

    commitment_rows = [
        ("SC_RAIL_CUTOFF", "export_laden_20", "S08", 34),
        ("SC_RAIL_CUTOFF", "export_laden_40", "S08", 30),
        ("SC_REEFER_WAVE", "reefer_export", "S07", 20),
        ("SC_HAZMAT_HOLD", "hazmat_import", "S06", 22),
        ("SC_CUSTOMS_BACKLOG", "customs_exam_import", "S09", 8),
        ("SC_STACK_IMBALANCE", "oog_export", "S06", 12),
    ]
    write_csv(
        "scenario_service_commitments.csv",
        ["scenario_id", "class_id", "by_slot_id", "min_served_trucks"],
        [
            {
                "scenario_id": scenario_id,
                "class_id": class_id,
                "by_slot_id": by_slot_id,
                "min_served_trucks": min_served,
            }
            for scenario_id, class_id, by_slot_id, min_served in commitment_rows
        ],
    )


if __name__ == "__main__":
    main()
