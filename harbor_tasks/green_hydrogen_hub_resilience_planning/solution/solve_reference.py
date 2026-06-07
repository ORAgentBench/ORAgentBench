#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, evaluate, hours, load_data, num, truthy


def build_and_solve(env_dir: Path, time_limit: float, mip_gap: float, quiet: bool):
    data = load_data(env_dir)
    cfg = data["config"]
    hrs = hours(data)
    sites = data["sites"]
    customers = data["customers"]
    lanes = data["lanes"]
    scenarios = data["scenarios"]

    model = Model("green_hydrogen_hub_resilience_planning")
    if quiet:
        model.hideOutput()
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))

    active = {s: model.addVar(vtype="B", name=f"active_{s}") for s in sites}
    modules = {
        s: model.addVar(vtype="I", lb=0, ub=int(site["max_modules"]), name=f"modules_{s}")
        for s, site in sites.items()
    }
    tanks = {
        s: model.addVar(vtype="I", lb=0, ub=int(site["max_tank_modules"]), name=f"tanks_{s}")
        for s, site in sites.items()
    }
    polish_active = {s: model.addVar(vtype="B", name=f"polish_active_{s}") for s in sites}
    for s, site in sites.items():
        model.addCons(modules[s] <= int(site["max_modules"]) * active[s], name=f"modules_active_{s}")
        model.addCons(tanks[s] <= int(site["max_tank_modules"]) * active[s], name=f"tanks_active_{s}")
        model.addCons(polish_active[s] <= active[s], name=f"polish_active_link_{s}")

    online = {}
    startup = {}
    production = {}
    renewable = {}
    grid = {}
    storage = {}
    vent = {}
    water = {}
    polish = {}
    delivery = {}
    trips = {}
    shortfall = {}
    scenario_cost: dict[str, Any] = {sid: 0.0 for sid in scenarios}

    for sid in scenarios:
        for hour in hrs:
            for site_id, site in sites.items():
                key = (sid, hour, site_id)
                online[key] = model.addVar(vtype="I", lb=0, ub=int(site["max_modules"]), name=f"online_{sid}_{hour}_{site_id}")
                startup[key] = model.addVar(vtype="I", lb=0, ub=int(site["max_modules"]), name=f"startup_{sid}_{hour}_{site_id}")
                production[key] = model.addVar(lb=0.0, name=f"prod_{sid}_{hour}_{site_id}")
                renewable[key] = model.addVar(lb=0.0, name=f"ren_{sid}_{hour}_{site_id}")
                grid[key] = model.addVar(lb=0.0, name=f"grid_{sid}_{hour}_{site_id}")
                storage[key] = model.addVar(lb=0.0, name=f"storage_{sid}_{hour}_{site_id}")
                vent[key] = model.addVar(lb=0.0, name=f"vent_{sid}_{hour}_{site_id}")
                water[key] = model.addVar(lb=0.0, name=f"water_{sid}_{hour}_{site_id}")
                polish[key] = model.addVar(lb=0.0, name=f"polish_{sid}_{hour}_{site_id}")
            for lane_id, lane in lanes.items():
                key = (sid, hour, lane_id)
                cap = int(data["lane_hourly"][(sid, hour, lane_id)]["max_trips"])
                delivery[key] = model.addVar(lb=0.0, name=f"del_{sid}_{hour}_{lane_id}")
                trips[key] = model.addVar(vtype="I", lb=0, ub=cap, name=f"trips_{sid}_{hour}_{lane_id}")
            for customer_id in customers:
                shortfall[(sid, hour, customer_id)] = model.addVar(lb=0.0, name=f"short_{sid}_{hour}_{customer_id}")

    def outbound(site_id: str, sid: str, hour: int):
        return quicksum(
            delivery[(sid, hour, lane_id)]
            for lane_id, lane in lanes.items()
            if str(lane["origin_site"]) == site_id
        )

    def high_purity_outbound(site_id: str, sid: str, hour: int):
        return quicksum(
            delivery[(sid, hour, lane_id)]
            for lane_id, lane in lanes.items()
            if str(lane["origin_site"]) == site_id
            and num(customers[str(lane["customer_id"])]["purity_required_pct"]) >= 99.99
        )

    for sid in scenarios:
        for hour in hrs:
            hour_driver_terms = []
            hour_inventory_terms = []
            for site_id, site in sites.items():
                key = (sid, hour, site_id)
                site_hour = data["site_hourly"][key]
                model.addCons(online[key] <= modules[site_id], name=f"online_modules_{sid}_{hour}_{site_id}")
                cap = num(site["module_capacity_kgph"]) * num(site_hour["module_capacity_multiplier"])
                model.addCons(production[key] <= cap * online[key], name=f"prod_cap_{sid}_{hour}_{site_id}")
                model.addCons(
                    production[key] >= cap * num(site["min_load_fraction"]) * online[key],
                    name=f"prod_minload_{sid}_{hour}_{site_id}",
                )
                prior_online = 0 if hour == 0 else online[(sid, hour - 1, site_id)]
                model.addCons(startup[key] >= online[key] - prior_online, name=f"startup_link_{sid}_{hour}_{site_id}")
                model.addCons(startup[key] <= online[key], name=f"startup_upper_{sid}_{hour}_{site_id}")
                required_energy = (
                    production[key] * num(cfg["energy_mwh_per_kg_h2"])
                    + polish[key] * num(cfg["polishing_mwh_per_kg"])
                )
                model.addCons(renewable[key] + grid[key] == required_energy, name=f"energy_{sid}_{hour}_{site_id}")
                model.addCons(
                    renewable[key]
                    <= num(data["forecast"][(hour, site_id)]["renewable_mwh"]) * num(site_hour["renewable_multiplier"]),
                    name=f"renewable_{sid}_{hour}_{site_id}",
                )
                model.addCons(grid[key] <= num(site_hour["grid_cap_mwh"]), name=f"grid_cap_{sid}_{hour}_{site_id}")
                model.addCons(water[key] == production[key] * num(cfg["water_m3_per_kg_h2"]), name=f"water_{sid}_{hour}_{site_id}")
                model.addCons(polish[key] <= production[key], name=f"polish_prod_{sid}_{hour}_{site_id}")
                model.addCons(polish[key] <= 10000.0 * polish_active[site_id], name=f"polish_active_{sid}_{hour}_{site_id}")
                model.addCons(polish[key] >= high_purity_outbound(site_id, sid, hour), name=f"purity_{sid}_{hour}_{site_id}")
                previous_storage = num(site["initial_inventory_kg"]) if hour == 0 else storage[(sid, hour - 1, site_id)]
                model.addCons(
                    storage[key] == previous_storage + production[key] - outbound(site_id, sid, hour) - vent[key],
                    name=f"storage_rec_{sid}_{hour}_{site_id}",
                )
                capacity = num(site["tank_base_kg"]) + tanks[site_id] * num(site["tank_module_capacity_kg"])
                model.addCons(storage[key] <= capacity, name=f"storage_cap_{sid}_{hour}_{site_id}")
                hour_inventory_terms.append(storage[key])
                scenario_cost[sid] += production[key] * num(site["variable_cost_per_kg"])
                scenario_cost[sid] += grid[key] * num(data["forecast"][(hour, site_id)]["grid_price_per_mwh"]) * num(scenarios[sid]["grid_price_multiplier"])
                scenario_cost[sid] += water[key] * num(cfg["water_cost_per_m3"])
                scenario_cost[sid] += startup[key] * num(cfg["startup_cost_per_module"])
                scenario_cost[sid] += vent[key] * num(cfg["vent_penalty_per_kg"])
                scenario_cost[sid] += polish[key] * num(site["polishing_cost_per_kg"])
                scenario_cost[sid] += grid[key] * num(data["forecast"][(hour, site_id)]["grid_emission_kg_per_mwh"]) * num(cfg["emission_cost_per_kg"])

            model.addCons(quicksum(hour_inventory_terms) >= num(cfg["system_min_reserve_kg"]), name=f"reserve_{sid}_{hour}")

            for lane_id, lane in lanes.items():
                key = (sid, hour, lane_id)
                impact = data["lane_hourly"][key]
                if truthy(impact["closed"]) or not (int(lane["hazmat_window_start"]) <= hour <= int(lane["hazmat_window_end"])):
                    model.addCons(trips[key] == 0, name=f"closed_trips_{sid}_{hour}_{lane_id}")
                    model.addCons(delivery[key] == 0, name=f"closed_delivery_{sid}_{hour}_{lane_id}")
                model.addCons(delivery[key] <= trips[key] * num(lane["kg_per_trip"]), name=f"payload_{sid}_{hour}_{lane_id}")
                hour_driver_terms.append(trips[key] * num(lane["driver_hours_per_trip"]) * num(impact["travel_time_multiplier"]))
                scenario_cost[sid] += trips[key] * num(lane["cost_per_trip"]) * num(impact["travel_time_multiplier"])

            model.addCons(
                quicksum(hour_driver_terms) <= num(scenarios[sid]["driver_hours_cap"]),
                name=f"driver_hours_{sid}_{hour}",
            )

            for customer_id, customer in customers.items():
                demand = num(data["demand"][(sid, hour, customer_id)]["demand_kg"])
                delivered = quicksum(
                    delivery[(sid, hour, lane_id)]
                    for lane_id, lane in lanes.items()
                    if str(lane["customer_id"]) == customer_id
                )
                model.addCons(delivered + shortfall[(sid, hour, customer_id)] == demand, name=f"demand_{sid}_{hour}_{customer_id}")
                model.addCons(
                    shortfall[(sid, hour, customer_id)] <= num(customer["max_hourly_shortfall_fraction"]) * demand,
                    name=f"hour_short_{sid}_{hour}_{customer_id}",
                )
                scenario_cost[sid] += (
                    shortfall[(sid, hour, customer_id)]
                    * num(customer["shortfall_cost_per_kg"])
                    * num(customer["priority_weight"])
                )

        for customer_id, customer in customers.items():
            total_demand = sum(num(data["demand"][(sid, h, customer_id)]["demand_kg"]) for h in hrs)
            total_short = quicksum(shortfall[(sid, h, customer_id)] for h in hrs)
            model.addCons(
                total_short <= (1.0 - num(customer["service_floor_fraction"])) * total_demand,
                name=f"service_{sid}_{customer_id}",
            )
            if str(customer["segment"]) == "critical":
                for start in range(len(hrs) - 2):
                    model.addCons(
                        quicksum(shortfall[(sid, hrs[start + offset], customer_id)] for offset in range(3)) <= 0.01,
                        name=f"critical_streak_{sid}_{customer_id}_{start}",
                    )

        emission_terms = []
        for hour in hrs:
            for site_id in sites:
                emission_terms.append(grid[(sid, hour, site_id)] * num(data["forecast"][(hour, site_id)]["grid_emission_kg_per_mwh"]))
        model.addCons(quicksum(emission_terms) <= num(scenarios[sid]["emission_cap_kg"]), name=f"emissions_{sid}")
        for site_id, site in sites.items():
            model.addCons(
                quicksum(water[(sid, hour, site_id)] for hour in hrs)
                <= num(site["water_limit_m3_per_day"])
                * max(num(data["site_hourly"][(sid, hour, site_id)]["water_limit_multiplier"]) for hour in hrs),
                name=f"water_limit_{sid}_{site_id}",
            )
            model.addCons(
                quicksum(startup[(sid, hour, site_id)] for hour in hrs) <= num(site["startup_limit"]),
                name=f"startup_limit_{sid}_{site_id}",
            )
            model.addCons(
                storage[(sid, hrs[-1], site_id)] >= num(site["final_min_inventory_kg"]),
                name=f"final_storage_{sid}_{site_id}",
            )

    first_stage = quicksum(
        modules[s] * num(site["module_daily_cost"])
        + tanks[s] * num(site["tank_daily_cost"])
        + polish_active[s] * num(site["polishing_daily_cost"])
        for s, site in sites.items()
    )
    eta = model.addVar(lb=-1e20, name="cvar_eta")
    excess = {sid: model.addVar(lb=0.0, name=f"cvar_excess_{sid}") for sid in scenarios}
    for sid in scenarios:
        model.addCons(excess[sid] >= scenario_cost[sid] - eta, name=f"cvar_link_{sid}")
    expected = quicksum(num(scenarios[sid]["probability"]) * scenario_cost[sid] for sid in scenarios)
    cvar = eta + (1.0 / (1.0 - num(cfg["tail_risk_alpha"]))) * quicksum(
        num(scenarios[sid]["probability"]) * excess[sid] for sid in scenarios
    )
    model.setObjective(first_stage + expected + num(cfg["tail_risk_weight"]) * cvar, "minimize")
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"SCIP found no feasible incumbent; status={model.getStatus()}")
    return model, {
        "active": active,
        "modules": modules,
        "tanks": tanks,
        "polish_active": polish_active,
        "online": online,
        "startup": startup,
        "production": production,
        "renewable": renewable,
        "grid": grid,
        "storage": storage,
        "vent": vent,
        "water": water,
        "polish": polish,
        "delivery": delivery,
        "trips": trips,
        "shortfall": shortfall,
        "scenario_cost": scenario_cost,
    }


def solution_from_model(data: dict[str, Any], model: Model, var: dict[str, Any]) -> dict[str, Any]:
    hrs = hours(data)
    sites = data["sites"]
    customers = data["customers"]
    lanes = data["lanes"]
    scenarios = data["scenarios"]

    def val(x: Any) -> float:
        return float(model.getVal(x))

    def rounded(x: Any, ndigits: int = 6) -> float:
        value = val(x)
        if abs(value) < 1e-7:
            value = 0.0
        return round(value, ndigits)

    solution: dict[str, Any] = {
        "infrastructure": [],
        "operations": [],
        "deliveries": [],
        "shortfalls": [],
    }
    for site_id in sorted(sites):
        solution["infrastructure"].append(
            {
                "site_id": site_id,
                "active": val(var["active"][site_id]) > 0.5,
                "electrolyzer_modules": int(round(val(var["modules"][site_id]))),
                "tank_modules": int(round(val(var["tanks"][site_id]))),
                "polishing_active": val(var["polish_active"][site_id]) > 0.5,
            }
        )
    for sid in sorted(scenarios):
        for hour in hrs:
            for site_id in sorted(sites):
                key = (sid, hour, site_id)
                solution["operations"].append(
                    {
                        "scenario_id": sid,
                        "hour": hour,
                        "site_id": site_id,
                        "online_modules": int(round(val(var["online"][key]))),
                        "startup_modules": int(round(val(var["startup"][key]))),
                        "production_kg": rounded(var["production"][key]),
                        "renewable_mwh": rounded(var["renewable"][key]),
                        "grid_mwh": rounded(var["grid"][key]),
                        "storage_end_kg": rounded(var["storage"][key]),
                        "vent_kg": rounded(var["vent"][key]),
                        "water_m3": rounded(var["water"][key]),
                        "polishing_kg": rounded(var["polish"][key]),
                    }
                )
            for lane_id in sorted(lanes):
                key = (sid, hour, lane_id)
                kg = rounded(var["delivery"][key])
                trip_count = int(round(val(var["trips"][key])))
                if kg > 1e-5 or trip_count > 0:
                    solution["deliveries"].append(
                        {
                            "scenario_id": sid,
                            "hour": hour,
                            "lane_id": lane_id,
                            "kg": kg,
                            "trips": trip_count,
                        }
                    )
            for customer_id in sorted(customers):
                key = (sid, hour, customer_id)
                solution["shortfalls"].append(
                    {
                        "scenario_id": sid,
                        "hour": hour,
                        "customer_id": customer_id,
                        "kg": rounded(var["shortfall"][key]),
                    }
                )
    return solution


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    data = load_data(args.env_dir)
    model, variables = build_and_solve(args.env_dir, args.time_limit, args.mip_gap, args.quiet)
    solution = solution_from_model(data, model, variables)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(solution, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    evaluation = evaluate(args.output, args.env_dir)
    payload = {
        "status": str(model.getStatus()),
        "objective": float(model.getObjVal()),
        "best_bound": float(model.getDualbound()),
        "gap": float(model.getGap()),
        "solution_path": str(args.output),
        "evaluation_feasible": bool(evaluation.get("feasible")),
        "evaluation_objective": evaluation.get("objective"),
        "evaluation_errors": evaluation.get("errors", [])[:5],
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
