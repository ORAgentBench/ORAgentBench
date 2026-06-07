#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
from pathlib import Path
from random import Random


ROOT = Path(__file__).resolve().parents[1]
RNG = Random(82741)


def write_csv(name: str, rows: list[dict[str, object]], fieldnames: list[str]) -> None:
    path = ROOT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    config = {
        "snapshot_date": "2026-05-17",
        "planning_horizon_slots": 72,
        "slot_minutes": 5,
        "solution_tolerance": 1e-6,
        "cleaning_buffer_slots": 1,
        "max_order_lateness_slots_for_priority_orders": 10,
        "objective_weights": {
            "weighted_tardiness": 80.0,
            "visit_travel": 0.42,
            "energy_used": 0.18,
            "station_imbalance": 9.0,
            "charge_time": 3.5,
            "split_order": 18.0,
            "peak_congestion": 6.0,
            "priority_late": 220.0,
            "promise_group_spread": 55.0,
        },
    }
    (ROOT / "config.json").write_text(json.dumps(config, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    stations = [
        {
            "station_id": "ST_A",
            "station_type": "standard",
            "x": 7,
            "y": 2,
            "open_order_capacity": 7,
            "pod_visits_per_slot": 2,
            "max_units_per_visit": 9,
            "charger_slots": 1,
            "allows_cold": 0,
            "allows_hazmat": 0,
        },
        {
            "station_id": "ST_B",
            "station_type": "cold_chain",
            "x": 15,
            "y": 2,
            "open_order_capacity": 6,
            "pod_visits_per_slot": 2,
            "max_units_per_visit": 8,
            "charger_slots": 1,
            "allows_cold": 1,
            "allows_hazmat": 0,
        },
        {
            "station_id": "ST_C",
            "station_type": "controlled",
            "x": 23,
            "y": 2,
            "open_order_capacity": 5,
            "pod_visits_per_slot": 2,
            "max_units_per_visit": 7,
            "charger_slots": 1,
            "allows_cold": 1,
            "allows_hazmat": 1,
        },
    ]
    write_csv(
        "stations.csv",
        stations,
        [
            "station_id",
            "station_type",
            "x",
            "y",
            "open_order_capacity",
            "pod_visits_per_slot",
            "max_units_per_visit",
            "charger_slots",
            "allows_cold",
            "allows_hazmat",
        ],
    )

    zones = []
    for zone_id, x, y, aisle in [
        ("Z01", 4, 8, "A1"),
        ("Z02", 8, 8, "A1"),
        ("Z03", 12, 8, "A2"),
        ("Z04", 16, 8, "A2"),
        ("Z05", 20, 8, "A3"),
        ("Z06", 24, 8, "A3"),
        ("Z07", 6, 14, "A4"),
        ("Z08", 12, 14, "A4"),
        ("Z09", 18, 14, "A5"),
        ("Z10", 24, 14, "A5"),
    ]:
        zones.append({"zone_id": zone_id, "x": x, "y": y, "aisle_group": aisle})
    write_csv("zones.csv", zones, ["zone_id", "x", "y", "aisle_group"])

    robots = []
    for idx in range(1, 7):
        robots.append(
            {
                "robot_id": f"RB{idx:02d}",
                "start_zone": f"Z{idx:02d}",
                "battery_capacity": 170,
                "initial_battery": 92 + (idx % 3) * 8,
                "min_battery": 14,
                "energy_per_distance": 0.24,
                "charge_per_slot": 24,
                "shift_start": 0,
                "shift_end": 72,
            }
        )
    write_csv(
        "robots.csv",
        robots,
        [
            "robot_id",
            "start_zone",
            "battery_capacity",
            "initial_battery",
            "min_battery",
            "energy_per_distance",
            "charge_per_slot",
            "shift_start",
            "shift_end",
        ],
    )

    maintenance_windows = [
        {"robot_id": "RB02", "start_slot": 18, "end_slot": 24, "reason": "firmware_calibration"},
        {"robot_id": "RB04", "start_slot": 31, "end_slot": 36, "reason": "lift_table_inspection"},
        {"robot_id": "RB06", "start_slot": 44, "end_slot": 49, "reason": "battery_health_check"},
    ]
    write_csv("robot_maintenance_windows.csv", maintenance_windows, ["robot_id", "start_slot", "end_slot", "reason"])

    skus = []
    for idx in range(1, 37):
        temp = "ambient"
        hazmat = 0
        fragile = 0
        if idx in {4, 9, 15, 21, 27, 33}:
            temp = "cold"
        if idx in {6, 17, 29, 35}:
            hazmat = 1
        if idx in {3, 11, 18, 26, 34}:
            fragile = 1
        skus.append(
            {
                "sku_id": f"SKU{idx:02d}",
                "temperature_class": temp,
                "hazmat": hazmat,
                "fragile": fragile,
                "unit_pick_time": 1 + (idx % 3),
            }
        )
    write_csv("skus.csv", skus, ["sku_id", "temperature_class", "hazmat", "fragile", "unit_pick_time"])

    pods = []
    zone_ids = [row["zone_id"] for row in zones]
    temp_caps = ["ambient", "ambient", "ambient", "cold", "ambient", "controlled", "ambient"]
    for idx in range(1, 31):
        pods.append(
            {
                "pod_id": f"P{idx:02d}",
                "zone_id": zone_ids[(idx - 1) % len(zone_ids)],
                "temperature_capability": temp_caps[idx % len(temp_caps)],
                "weight_class": "heavy" if idx % 5 == 0 else "standard",
                "return_buffer_slots": 1 + (1 if idx % 9 == 0 else 0),
            }
        )
    write_csv("pods.csv", pods, ["pod_id", "zone_id", "temperature_capability", "weight_class", "return_buffer_slots"])

    inventory_rows = []
    sku_ids = [row["sku_id"] for row in skus]
    for pod in pods:
        pod_idx = int(pod["pod_id"][1:])
        candidates = []
        for offset in [0, 5, 11, 17, 23]:
            candidates.append(sku_ids[(pod_idx * 3 + offset) % len(sku_ids)])
        if pod["temperature_capability"] in {"cold", "controlled"}:
            candidates.extend([sku["sku_id"] for sku in skus if sku["temperature_class"] == "cold"][:2])
        if pod["temperature_capability"] == "controlled":
            candidates.extend([sku["sku_id"] for sku in skus if int(sku["hazmat"]) == 1][:2])
        for sku_id in sorted(set(candidates)):
            inventory_rows.append(
                {
                    "pod_id": pod["pod_id"],
                    "sku_id": sku_id,
                    "quantity": 18 + ((pod_idx + int(sku_id[3:])) % 7) * 4,
                }
            )

    orders = []
    order_lines = []
    for idx in range(1, 43):
        priority = "priority" if idx in {3, 8, 14, 19, 25, 31, 37, 41} else "standard"
        due_slot = 18 + (idx * 5) % 42
        if priority == "priority":
            due_slot -= 4
        line_count = 2 + (idx % 3 == 0)
        selected = []
        base = (idx * 7) % len(sku_ids)
        for step in range(line_count):
            selected.append(sku_ids[(base + step * 9 + (idx % 5)) % len(sku_ids)])
        if idx in {5, 12, 20, 28, 36}:
            selected[0] = "SKU04"
        if idx in {9, 18, 27, 40}:
            selected[-1] = "SKU17"
        if idx in {7, 16, 24, 33}:
            selected[0] = "SKU03"
        order_temp = "cold" if any(s in {"SKU04", "SKU09", "SKU15", "SKU21", "SKU27", "SKU33"} for s in selected) else "ambient"
        order_hazmat = 1 if any(s in {"SKU06", "SKU17", "SKU29", "SKU35"} for s in selected) else 0
        max_split = 3 if priority == "priority" else 4
        orders.append(
            {
                "order_id": f"O{idx:03d}",
                "release_slot": max(0, due_slot - 18 - idx % 4),
                "due_slot": due_slot,
                "priority": priority,
                "temperature_class": order_temp,
                "hazmat": order_hazmat,
                "max_split_pods": max_split,
            }
        )
        for sku_id in sorted(set(selected)):
            order_lines.append(
                {
                    "order_id": f"O{idx:03d}",
                    "sku_id": sku_id,
                    "quantity": 1 + ((idx + int(sku_id[3:])) % 3),
                }
            )

    demand: dict[str, int] = {}
    for row in order_lines:
        demand[row["sku_id"]] = demand.get(row["sku_id"], 0) + int(row["quantity"])
    available: dict[str, int] = {}
    for row in inventory_rows:
        available[row["sku_id"]] = available.get(row["sku_id"], 0) + int(row["quantity"])
    for sku_id, required in demand.items():
        if available.get(sku_id, 0) >= required + 8:
            continue
        target_pod = pods[(int(sku_id[3:]) * 5) % len(pods)]["pod_id"]
        inventory_rows.append({"pod_id": target_pod, "sku_id": sku_id, "quantity": required + 16})

    write_csv("orders.csv", orders, ["order_id", "release_slot", "due_slot", "priority", "temperature_class", "hazmat", "max_split_pods"])
    write_csv("order_lines.csv", order_lines, ["order_id", "sku_id", "quantity"])
    write_csv("pod_inventory.csv", inventory_rows, ["pod_id", "sku_id", "quantity"])

    promise_groups = []
    for group_id, order_ids, target in [
        ("PG_EXPRESS_NORTH", ["O003", "O014", "O025", "O037"], 8),
        ("PG_COLD_ROUTE", ["O005", "O012", "O020", "O036"], 10),
        ("PG_CONTROLLED_BATCH", ["O009", "O018", "O027", "O040"], 9),
        ("PG_FRAGILE_DROP", ["O007", "O016", "O024", "O033"], 11),
    ]:
        for order_id in order_ids:
            promise_groups.append(
                {
                    "group_id": group_id,
                    "order_id": order_id,
                    "target_spread_slots": target,
                    "description": "orders in this customer promise group should complete close together",
                }
            )
    write_csv("promise_groups.csv", promise_groups, ["group_id", "order_id", "target_spread_slots", "description"])

    aisle_rows = []
    for aisle in ["A1", "A2", "A3", "A4", "A5"]:
        for slot in range(config["planning_horizon_slots"]):
            peak = 22 <= slot <= 44
            cap = 2 if peak else 3
            if aisle in {"A2", "A4"} and peak:
                cap = 1
            aisle_rows.append({"aisle_group": aisle, "slot": slot, "capacity": cap, "peak": int(peak)})
    write_csv("aisle_capacity.csv", aisle_rows, ["aisle_group", "slot", "capacity", "peak"])

    station_windows = []
    for station in stations:
        station_windows.append({"station_id": station["station_id"], "start_slot": 0, "end_slot": 72, "max_active_orders": station["open_order_capacity"]})
        if station["station_id"] == "ST_C":
            station_windows.append({"station_id": "ST_C", "start_slot": 22, "end_slot": 44, "max_active_orders": 4})
    write_csv("station_windows.csv", station_windows, ["station_id", "start_slot", "end_slot", "max_active_orders"])

    control_notes = [
        {
            "note_id": "N1",
            "note": "Cold orders must stay on a station certified for cold-chain handling until the order is complete.",
        },
        {
            "note_id": "N2",
            "note": "Hazmat picks use the controlled station and force a cleaning gap before the same robot handles ordinary or cold food products.",
        },
        {
            "note_id": "N3",
            "note": "Peak aisle capacity is tight in the middle of the wave; batching by pod can help but increases order split and lateness risk.",
        },
        {
            "note_id": "N4",
            "note": "Robot maintenance windows are firm downtime: neither charging nor carrying a pod can overlap those slots.",
        },
        {
            "note_id": "N5",
            "note": "Customer promise groups reward completing related orders close together rather than letting one order lag far behind the rest.",
        },
    ]
    write_csv("control_notes.csv", control_notes, ["note_id", "note"])

    provenance = {
        "task": "robotic_mobile_fulfillment_orchestration",
        "snapshot_date": config["snapshot_date"],
        "source_type": "synthesized benchmark data anchored to recent RMFS optimization literature",
        "sources": [
            {
                "title": "Optimal resource allocation and routing in robotic mobile fulfillment systems",
                "year": 2024,
                "venue": "Computers & Operations Research",
                "doi": "10.1016/j.cor.2024.106571",
                "url": "https://www.sciencedirect.com/science/article/pii/S0305054824000431",
                "retained_structure": "order sequencing, rack allocation, rack scheduling, robot routing, travel and tardiness tradeoff, decomposition/VNS motivation",
            },
            {
                "title": "Joint optimization of order picking and replenishment in robotic mobile fulfillment systems",
                "year": 2024,
                "venue": "Transportation Research Part E",
                "doi": "10.1016/j.tre.2024.103930",
                "url": "https://www.sciencedirect.com/science/article/pii/S1366554524005210",
                "retained_structure": "integrated order-station-pod-robot routing decisions and VNS-style practical solution motivation",
            },
            {
                "title": "SOAR: Real-Time Joint Optimization of Order Allocation and Robot Scheduling in Robotic Mobile Fulfillment Systems",
                "year": 2026,
                "venue": "arXiv",
                "doi": "10.48550/arXiv.2605.03842",
                "url": "https://arxiv.org/abs/2605.03842",
                "retained_structure": "event-driven industrial pressure, strong coupling of order allocation and robot scheduling, fast-response requirement",
            },
        ],
        "scale_reduction": "42 orders, 30 pods, 36 SKUs, 6 robots, 3 stations, 72 five-minute slots, robot maintenance windows, and four customer promise groups; data are synthetic and deterministic.",
        "anonymization": "No proprietary warehouse data are included.",
    }
    (ROOT / "source" / "provenance.json").write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
