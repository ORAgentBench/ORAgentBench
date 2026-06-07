#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from pyscipopt import Model, quicksum

_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 5:
    sys.path.insert(0, str(_THIS_FILE.parents[5]))
from evaluate_solution import (
    DEFAULT_ENV_DIR,
    block_eligible,
    f,
    i,
    in_outage,
    load_data,
    price_for_hour,
    validate_and_score,
)


def build_charge_tuples(data: dict[str, Any]) -> list[tuple[str, str, int]]:
    horizon = int(data["config"]["planning_horizon_hours"])
    tuples: list[tuple[str, str, int]] = []
    for bus_id, bus in data["buses"].items():
        for charger_id, charger in data["chargers"].items():
            if (bus["plug_family"], charger["plug_type"]) not in data["compatibility"]:
                continue
            for hour in range(horizon):
                if not in_outage(charger, hour):
                    tuples.append((bus_id, charger_id, hour))
    return tuples


def assignment_pairs(data: dict[str, Any]) -> list[tuple[str, str]]:
    return [
        (block_id, bus_id)
        for block_id, block in data["blocks"].items()
        for bus_id, bus in data["buses"].items()
        if block_eligible(bus, block)
    ]


def block_uses_hour(block: dict[str, str], bus: dict[str, str], hour: int) -> bool:
    return max(0, i(block, "depart_hour") - i(bus, "prep_buffer_hours")) <= hour < i(block, "return_hour")


def solve(
    env_dir: Path = DEFAULT_ENV_DIR,
    output: Path | None = None,
    time_limit: float | None = None,
    mip_gap: float = 0.0005,
    quiet: bool = False,
) -> dict[str, Any]:
    data = load_data(env_dir)
    horizon = int(data["config"]["planning_horizon_hours"])
    efficiency = float(data["config"]["charging_efficiency"])
    charge_tuples = build_charge_tuples(data)
    assign_pairs = assignment_pairs(data)
    tuples_by_bus_hour: dict[tuple[str, int], list[tuple[str, str, int]]] = defaultdict(list)
    tuples_by_charger_hour: dict[tuple[str, int], list[tuple[str, str, int]]] = defaultdict(list)
    for tpl in charge_tuples:
        bus_id, charger_id, hour = tpl
        tuples_by_bus_hour[(bus_id, hour)].append(tpl)
        tuples_by_charger_hour[(charger_id, hour)].append(tpl)

    assign_by_block: dict[str, list[str]] = defaultdict(list)
    assign_by_bus: dict[str, list[str]] = defaultdict(list)
    for block_id, bus_id in assign_pairs:
        assign_by_block[block_id].append(bus_id)
        assign_by_bus[bus_id].append(block_id)

    model = Model("electric_bus_depot_charging_reference")
    if quiet:
        model.hideOutput()
    if time_limit is not None:
        model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))

    x = {(block_id, bus_id): model.addVar(vtype="B", name=f"x[{block_id},{bus_id}]") for block_id, bus_id in assign_pairs}
    y = {tpl: model.addVar(vtype="B", name=f"y[{tpl[0]},{tpl[1]},{tpl[2]}]") for tpl in charge_tuples}
    p = {tpl: model.addVar(lb=0.0, name=f"p[{tpl[0]},{tpl[1]},{tpl[2]}]") for tpl in charge_tuples}
    energy = {
        (bus_id, hour): model.addVar(lb=0.0, ub=f(bus, "battery_kwh"), name=f"E[{bus_id},{hour}]")
        for bus_id, bus in data["buses"].items()
        for hour in range(horizon + 1)
    }
    segment = {
        (bus_id, hour, seg_idx): model.addVar(vtype="B", name=f"socseg[{bus_id},{hour},{seg_idx}]")
        for bus_id in data["buses"]
        for hour in range(horizon)
        for seg_idx, _row in enumerate(data["charging_curve"])
    }
    session_start = {
        (bus_id, hour): model.addVar(vtype="B", name=f"session_start[{bus_id},{hour}]")
        for bus_id in data["buses"]
        for hour in range(horizon)
    }
    session_end = {
        (bus_id, hour): model.addVar(vtype="B", name=f"session_end[{bus_id},{hour}]")
        for bus_id in data["buses"]
        for hour in range(1, horizon)
    }
    peak_site = model.addVar(lb=0.0, name="peak_site_kw")

    for block_id, bus_ids in assign_by_block.items():
        model.addCons(quicksum(x[(block_id, bus_id)] for bus_id in bus_ids) == 1, name=f"assign_once[{block_id}]")

    for bus_id, bus in data["buses"].items():
        for hour in range(horizon):
            active_blocks = [
                x[(block_id, bus_id)]
                for block_id in assign_by_bus.get(bus_id, [])
                if block_uses_hour(data["blocks"][block_id], bus, hour)
            ]
            active_charges = [y[tpl] for tpl in tuples_by_bus_hour.get((bus_id, hour), [])]
            model.addCons(quicksum(active_blocks + active_charges) <= 1, name=f"bus_available[{bus_id},{hour}]")

    for tpl in charge_tuples:
        bus_id, charger_id, _hour = tpl
        bus = data["buses"][bus_id]
        charger = data["chargers"][charger_id]
        max_power = min(f(charger, "max_power_kw"), f(bus, "max_charge_kw"))
        model.addCons(p[tpl] <= max_power * y[tpl], name=f"max_power[{tpl}]")
        model.addCons(p[tpl] >= f(charger, "min_power_kw") * y[tpl], name=f"min_power[{tpl}]")

    for charger_id in data["chargers"]:
        for hour in range(horizon):
            terms = tuples_by_charger_hour.get((charger_id, hour), [])
            if terms:
                model.addCons(quicksum(y[tpl] for tpl in terms) <= 1, name=f"one_bus[{charger_id},{hour}]")

    for cap in data["feeder_capacity"]:
        feeder_id = cap["feeder_id"]
        for hour in range(i(cap, "hour_start"), i(cap, "hour_end")):
            terms = [
                p[tpl]
                for tpl in charge_tuples
                if tpl[2] == hour and data["chargers"][tpl[1]]["feeder_id"] == feeder_id
            ]
            if terms:
                model.addCons(quicksum(terms) <= f(cap, "max_kw"), name=f"feeder[{feeder_id},{hour}]")

    for limit in data["site_limits"]:
        for hour in range(i(limit, "hour_start"), i(limit, "hour_end")):
            terms = [p[tpl] for tpl in charge_tuples if tpl[2] == hour]
            if terms:
                site_power = quicksum(terms)
                model.addCons(site_power <= f(limit, "max_site_kw"), name=f"site[{limit['limit_id']},{hour}]")
                model.addCons(peak_site >= site_power, name=f"peak[{hour}]")

    for cap in data["aisle_capacity"]:
        aisle_id = cap["aisle_id"]
        for hour in range(i(cap, "hour_start"), i(cap, "hour_end")):
            terms = [
                y[tpl]
                for tpl in charge_tuples
                if tpl[2] == hour and data["chargers"][tpl[1]]["aisle_id"] == aisle_id
            ]
            if terms:
                model.addCons(quicksum(terms) <= i(cap, "max_active_buses"), name=f"aisle[{aisle_id},{hour}]")

    for bus_id, bus in data["buses"].items():
        battery = f(bus, "battery_kwh")
        model.addCons(energy[(bus_id, 0)] == f(bus, "initial_energy_kwh"), name=f"initial_energy[{bus_id}]")
        for hour in range(horizon):
            charge_terms = [p[tpl] for tpl in tuples_by_bus_hour.get((bus_id, hour), [])]
            depart_terms = [
                f(data["blocks"][block_id], "energy_kwh") * x[(block_id, bus_id)]
                for block_id in assign_by_bus.get(bus_id, [])
                if i(data["blocks"][block_id], "depart_hour") == hour
            ]
            model.addCons(
                energy[(bus_id, hour + 1)]
                == energy[(bus_id, hour)] - quicksum(depart_terms) + efficiency * quicksum(charge_terms),
                name=f"energy_balance[{bus_id},{hour}]",
            )
            for block_id in assign_by_bus.get(bus_id, []):
                block = data["blocks"][block_id]
                if i(block, "depart_hour") == hour:
                    model.addCons(
                        energy[(bus_id, hour)]
                        >= f(block, "energy_kwh") + f(bus, "reserve_kwh") - battery * (1 - x[(block_id, bus_id)]),
                        name=f"departure_ready[{block_id},{bus_id}]",
                    )

            model.addCons(
                quicksum(segment[(bus_id, hour, seg_idx)] for seg_idx, _row in enumerate(data["charging_curve"])) == 1,
                name=f"one_soc_segment[{bus_id},{hour}]",
            )
            for seg_idx, row in enumerate(data["charging_curve"]):
                s = segment[(bus_id, hour, seg_idx)]
                model.addCons(energy[(bus_id, hour)] >= f(row, "soc_min_fraction") * battery - battery * (1 - s))
                model.addCons(energy[(bus_id, hour)] <= f(row, "soc_max_fraction") * battery + battery * (1 - s))
            max_curve_power = quicksum(
                f(bus, "max_charge_kw") * f(row, "max_power_fraction") * segment[(bus_id, hour, seg_idx)]
                for seg_idx, row in enumerate(data["charging_curve"])
            )
            model.addCons(quicksum(charge_terms) <= max_curve_power, name=f"soc_taper[{bus_id},{hour}]")

        model.addCons(energy[(bus_id, horizon)] >= f(bus, "target_end_energy_kwh"), name=f"target_end[{bus_id}]")

    min_session = int(data["config"]["minimum_session_hours"])
    for bus_id, bus in data["buses"].items():
        active = {
            hour: quicksum(y[tpl] for tpl in tuples_by_bus_hour.get((bus_id, hour), []))
            for hour in range(horizon)
        }
        for hour in range(horizon):
            previous = active[hour - 1] if hour > 0 else 0
            model.addCons(session_start[(bus_id, hour)] >= active[hour] - previous)
            model.addCons(session_start[(bus_id, hour)] <= active[hour])
            length = min(min_session, horizon - hour)
            model.addCons(
                quicksum(active[tau] for tau in range(hour, hour + length))
                >= length * session_start[(bus_id, hour)],
                name=f"min_session[{bus_id},{hour}]",
            )
        for hour in range(1, horizon):
            model.addCons(session_end[(bus_id, hour)] >= active[hour - 1] - active[hour])
            model.addCons(session_end[(bus_id, hour)] <= active[hour - 1])
            model.addCons(session_end[(bus_id, hour)] <= 1 - active[hour])
        model.addCons(
            quicksum(session_start[(bus_id, hour)] for hour in range(horizon)) <= i(bus, "max_sessions"),
            name=f"max_sessions[{bus_id}]",
        )

    for cap in data["crew_capacity"]:
        for hour in range(i(cap, "hour_start"), i(cap, "hour_end")):
            model.addCons(
                quicksum(session_start[(bus_id, hour)] for bus_id in data["buses"]) <= i(cap, "max_plugin_starts"),
                name=f"crew_start[{hour}]",
            )
            if hour > 0:
                model.addCons(
                    quicksum(session_end[(bus_id, hour)] for bus_id in data["buses"]) <= i(cap, "max_unplug_finishes"),
                    name=f"crew_end[{hour}]",
                )

    energy_cost = quicksum(p[tpl] * price_for_hour(data, tpl[2]) for tpl in charge_tuples)
    wear_cost = quicksum(p[tpl] * efficiency * f(data["buses"][tpl[0]], "wear_cost_per_kwh") for tpl in charge_tuples)
    session_cost = quicksum(
        session_start[(bus_id, hour)] * float(data["config"]["session_start_cost"])
        for bus_id in data["buses"]
        for hour in range(horizon)
    )
    demand_cost = peak_site * float(data["config"]["site_demand_charge_per_kw"])
    model.setObjective(energy_cost + wear_cost + session_cost + demand_cost, "minimize")
    model.optimize()

    status = model.getStatus()
    if status not in {"optimal", "timelimit", "gaplimit", "bestsollimit"} or model.getNSols() == 0:
        raise RuntimeError(f"SCIP did not find a feasible solution. Status: {status}")

    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w", newline="") as fobj:
            writer = csv.DictWriter(
                fobj,
                fieldnames=["row_type", "bus_id", "block_id", "hour", "charger_id", "power_kw"],
            )
            writer.writeheader()
            for block_id, bus_id in sorted(assign_pairs):
                if model.getVal(x[(block_id, bus_id)]) > 0.5:
                    writer.writerow(
                        {
                            "row_type": "assignment",
                            "bus_id": bus_id,
                            "block_id": block_id,
                            "hour": "",
                            "charger_id": "",
                            "power_kw": "",
                        }
                    )
            for bus_id, charger_id, hour in sorted(charge_tuples, key=lambda item: (item[0], item[2], item[1])):
                value = model.getVal(p[(bus_id, charger_id, hour)])
                if value > 1e-6:
                    writer.writerow(
                        {
                            "row_type": "charge",
                            "bus_id": bus_id,
                            "block_id": "",
                            "hour": hour,
                            "charger_id": charger_id,
                            "power_kw": f"{value:.9f}",
                        }
                    )

    result: dict[str, Any] = {
        "status": status,
        "objective": float(model.getObjVal()),
        "best_bound": float(model.getDualbound()),
        "gap": float(model.getGap()),
    }
    if output is not None:
        result["evaluation"] = validate_and_score(output, env_dir)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--time-limit", type=float, default=None)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    result = solve(args.env_dir, args.output, args.time_limit, args.mip_gap, args.quiet)
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
