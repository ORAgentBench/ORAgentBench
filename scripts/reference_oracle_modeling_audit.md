# Reference Oracle Modeling Audit

Scope: task-level review of the 37 Harbor tasks whose reference rows did not
produce a model size in `reference_model_sizes.csv`. Multi-step tasks are
collapsed to one task-level finding.

The absence of a counted model is not always a quality problem. Some references
already build and solve a MIP, but the model construction is inside `solve()`,
`build_and_solve()`, or a step script rather than a reusable `build_model()`.
Those are marked `OK-MIP`. Tasks marked `REWORK` should be migrated toward an
explicit core model, model-guided decomposition, or MIP/CP subproblem before
being treated as strong reference-oracle evidence.

## Criteria

- `OK-MIP`: reference explicitly creates an optimization model and solves it;
  the main fix is exposing a no-solve `build_model()` interface for accounting.
- `OK-HYBRID`: reference combines an exact model with candidate generation,
  path enumeration, repair, or evaluator screening. This is acceptable for hard
  tasks when the model is structurally central.
- `OK-MATHEURISTIC`: no monolithic model, but the heuristic is a structured OR
  decomposition with problem-specific feasibility simulation, repair, local
  improvement, and evaluator screening. It is acceptable for L5 routing,
  scheduling, packing, or online replanning tasks, but should be documented as a
  model-informed oracle rather than a bound-proving reference.
- `REWORK`: reference is mainly greedy, random, or candidate-grid search and
  should add an explicit model or model-guided subproblem.

## Findings

| Task | Band | Verdict | Evidence | Required action |
|---|---:|---|---|---|
| `IndustryOR_17` | hard | OK-MIP | Uses PySCIPOpt `Model`, binary options, and `optimize()` in `solve_option_mip`. | Extract no-solve `build_model()` wrapper for size accounting. |
| `IndustryOR_17_medium` | medium | OK-MIP | Same explicit option MIP pattern as `IndustryOR_17`. | Extract no-solve `build_model()` wrapper. |
| `aerospace_composite_autoclave_scheduling` | hard | OK-MATHEURISTIC | Batch construction, geometry packing, resource calendar simulation, and candidate screening. | Add a batch-selection/set-packing model to choose feasible batches before dispatch. |
| `airport_gate_assignment` | medium | OK-MIP | Uses `scip_compat`, `addVars`, and `optimize()` in the reference. | Extract `build_model()` wrapper. |
| `container_gate_dro_appointment_planning` | hard | OK-MIP | Uses PySCIPOpt model inside `build_and_solve`; random mention is not the primary method. | Extract `build_model()` wrapper and keep stochastic pieces deterministic. |
| `cycling_network_design` | medium | OK-HYBRID | Enumerates path options, then solves an explicit MIP. | Extract `build_model()` wrapper. |
| `disaster_relief_prepositioning` | hard | OK-MIP | Explicit PySCIPOpt model in `build_and_solve`. | Extract `build_model()` wrapper. |
| `dynamic_cold_chain_vaccine_replanning` | hard | OK-MIP | Each step uses a PySCIPOpt model in `build_and_solve`. | Extract shared step `build_model()` wrapper. |
| `dynamic_supply_disruption_replanning` | medium | OK-MIP | Each step uses a PySCIPOpt model in `build_and_solve`. | Extract shared step `build_model()` wrapper. |
| `electric_bus_depot_charging` | medium | OK-MIP | Explicit assignment/charging MIP is present. | Extract `build_model()` wrapper. |
| `electric_medical_waste_lrp` | hard | OK-HYBRID | Added a reusable facility-opening/clinic-assignment MIP with capacity, compatibility, window-kg, max-open, and minimum-throughput constraints; the MIP assignment is now screened through the existing EV route constructor/evaluator. Counted size: 181 vars / 242 cons; oracle remains feasible at objective 15468.610262049602. | Optional next step: add a route-set MIP over generated chunks to strengthen the routing layer. |
| `evtol_vertiport_recovery` | hard | OK-HYBRID | Added a robust request-acceptance/aircraft-start assignment MIP with cross-scenario accept decisions, request coverage, service floors, request-group coupling, aircraft time/SOC budgets, pad/corridor/noise caps, and profit proxy. Counted size: 8386 vars / 1965 cons. The model-guided ordering preserves the calibrated feasible oracle at profit -4664.178186956522. | Optional next step: add reposition/charging arcs to close the gap between the relaxation and the state-simulation repair. |
| `flood_relief_multimodal_routing` | hard | OK-MATHEURISTIC | Builds feasible truck/drone/boat candidates, applies nearest-neighbor/2-opt and assignment improvement. | Add optional set-partitioning over route candidates for stronger model-guided selection. |
| `fuel_tanker_compartment_routing` | hard | OK-MATHEURISTIC | Uses route consolidation, swap neighborhoods, and exact compartment feasibility logic. | Add route-set MIP over candidate trips to make the decomposition explicit. |
| `green_hydrogen_hub_resilience_planning` | hard | OK-MIP | Explicit PySCIPOpt model and `solution_from_model`. | Extract `build_model()` wrapper. |
| `green_port_berth_planning` | medium | OK-HYBRID | Candidate power modes plus explicit PySCIPOpt optimization. | Extract `build_model()` wrapper. |
| `medical_supply_dro_response` | hard | OK-MIP | Explicit PySCIPOpt model. | Extract `build_model()` wrapper. |
| `naloxone_drone_response_network` | hard | OK-HYBRID | Added a scenario-zone base-opening/provisioning MIP with fleet, budget, regional staffing, ground-capacity, corridor-capacity, queue-utilization, kit-reserve, backup-coverage, and equity-fast-share constraints. The MIP candidate now improves the oracle objective from 140463.1028846262 to 139170.69611067677. Counted size: 1489 vars / 2196 cons. | Optional next step: model Erlang-C queue delay more tightly or add a second-stage dispatch repair MIP. |
| `offshore_wind_maintenance` | medium | OK-MIP | Explicit model after feasible assignment-pattern generation. | Extract `build_model()` wrapper. |
| `online_electric_bus_depot_replanning` | hard | REWORK-IN-PROGRESS | Charging plan is threshold/candidate based. The rolling charger-placement model now includes charger-time variables, SOC prefix constraints, feeder/site caps, incident session limits, reserve-checkpoint constraints, same-bus no-overlap constraints, soft terminal SOC buffers, and conservative energy rounding before evaluator handoff. The initial model-only plan can improve the one-step objective but damages later event feasibility under future session limits, so the robust heuristic remains the initial incumbent and the model candidate is kept for replan stages only. Current counted sizes are 3597/31873, 4481/45498, and 4981/50273 vars/cons across the three steps. | Not fully finished: add a model-aware lookahead/repair layer that prices future charger-session scarcity before allowing the MIP plan to replace the initial incumbent. |
| `online_field_service_repair_dispatch` | hard | OK-HYBRID | Uses a technician-ticket assignment MIP through `build_model()`; its chosen tickets drive appended model/model-LNS candidates with staging-limit screening. The calibrated incumbent pool is retained as a quality safeguard, and smoke checks preserve the three reference objectives 1720.12 / 3463.26 / 6318.06. Current counted sizes are 65/188, 84/355, and 107/493 vars/cons across the three steps. | Optional future cleanup: reduce the remaining seeded random fallback once model-guided LNS matches the final-step incumbent by itself. |
| `online_grocery_order_slot_replanning` | medium | OK-MIP | Each step uses PySCIPOpt `build_and_solve`. | Extract step `build_model()` wrapper. |
| `online_hotel_booking_upgrade_replanning` | medium | OK-MIP | Each step uses PySCIPOpt `build_and_solve`. | Extract step `build_model()` wrapper. |
| `online_kidney_exchange_chain_replanning` | hard | OK-HYBRID | Enumerates chains/cycles, solves set-packing MIP, then applies replanning repair. | Extract model-size wrapper for the set-packing stage. |
| `online_liner_slot_empty_repositioning` | hard | OK-HYBRID | Added a booking path-selection MIP with frozen-decision handling, booking-path choices, vessel TEU/reefer/DG capacity constraints, priority service floors, medical mandatory acceptance, and revenue/reject-penalty objective. The model-guided candidate is screened by the existing empty-inventory repair/evaluator. Counted size across steps: 109 vars / 117 cons. Three-step smoke preserves reference objectives 3936.0199999999923, 21428.760000000006, and 46923.64. | Optional next step: extend the model with empty reposition/lease flow variables instead of leaving empty stock repair entirely to evaluator-screened local search. |
| `petroleum_terminal_dro_inventory` | hard | OK-HYBRID | The two-stage DRO inventory MIP now receives a complete warm start from the best evaluator-feasible inventory/dispatch incumbent, including inbound, scenario delivery, emergency recourse, active-stop binaries, depot/station inventory, shortage, scenario-cost, and worst-cost variables. The warm-started MIP is accepted and selected when it ties or improves the constructed incumbent; smoke objective remains 119255.66622681647 with `mip_warm_start: true`. Counted size: 26609 vars / 29827 cons. | Optional future improvement: decompose or extend solve time if a strict MIP improvement over the warm-start incumbent is required. |
| `precision_ag_sprayer_tanker_routing` | hard | OK-MATHEURISTIC | Event-driven synchronized sprayer/tender simulation with repair and evaluator screening. | Add assignment/route-cluster MIP to seed event-driven scheduling. |
| `railway_disruption_recovery` | hard | OK-MATHEURISTIC | Dispatch-repair over train order, crew/station/throat feasibility checks, evaluator screening. | Add train-option set-packing model for route/platform/order candidates. |
| `robotic_mobile_fulfillment_orchestration` | hard | OK-HYBRID | Added an order-station-pod assignment MIP with station compatibility, max split pods, line coverage, pod inventory, station-pod linking, and travel/split objective. The model-guided station assignment is evaluator-screened against the original schedule candidate and improves the oracle objective from 10883.536 to 9040.6648. Counted size: 6161 vars / 11266 cons. | Optional next step: add robot-time/charging constraints to the MIP rather than leaving robot sequencing to the scheduler. |
| `robust_kidney_exchange_clearing` | hard | OK-HYBRID | Enumerates robust exchange structures and solves set-packing. | Extract `build_model()` wrapper. |
| `robust_microgrid_islanding_dispatch` | hard | OK-MIP | Explicit PySCIPOpt model. | Extract `build_model()` wrapper. |
| `semiconductor_ion_implant_scheduling` | hard | OK-MATHEURISTIC | Qualification-aware dispatch, batching, maintenance avoidance, and multi-rule candidate screening. | Add lot-operation option MIP or batch-selection model to seed dispatch. |
| `steel_scc_ladle_energy_reschedule` | hard | OK-MATHEURISTIC | Multi-start assignment parameters, resource bucket repair, and schedule evaluation. | Add machine/ladle assignment MIP before timeline dispatch. |
| `sterile_processing_robust_schedule` | hard | REWORK-IN-PROGRESS | The case-room-start MIP now includes explicit per-scenario cart-window assignment variables and window trip/tray-set capacities, raising the counted model size to about 25446 vars / 15377 cons. A model-seed pruning repair can produce an evaluator-feasible seed, but it is too conservative; the solver therefore keeps the stronger greedy/search incumbent. A 35s smoke run remains feasible with 24 scheduled cases and objective 2169727.3584000003. | Not fully finished: add tray/SPD resource cuts or a model-aware conflict repair that removes only the true SPD/loaner offenders, rather than pruning too many cases. |
| `stochastic_surgery_capacity_planning` | hard | OK-MIP | Explicit PySCIPOpt model. | Extract `build_model()` wrapper. |
| `synchromodal_freight_recovery` | hard | OK-MIP | Enumerates paths then solves an explicit recovery model. | Extract `build_model()` wrapper. |
| `wildfire_bus_evacuation_planning` | hard | OK-HYBRID | Added a two-stage shelter/corridor/aggregate evacuation assignment MIP with shelter opening, corridor activation, budget, backup-power floor, scenario pickup-shelter flow, SIP/unserved recourse, shelter medical/wheelchair/pet capacity, service floors, and corridor trip caps. The model first-stage is evaluator-screened against the calibrated fixed plan and preserves the feasible oracle objective 860886.0992884045. Counted size: 711 vars / 1004 cons. | Optional next step: add individual bus-trip timing variables so the model controls the route constructor more directly. |

## Priority Queue

1. Add `build_model()` extraction to `OK-MIP` and `OK-HYBRID` references so
   model-size accounting covers them without solving.
2. Remaining honest `REWORK-IN-PROGRESS` references where a model exists but
   still does not reliably drive the incumbent:
   `sterile_processing_robust_schedule`,
   `online_electric_bus_depot_replanning`.
3. For `OK-MATHEURISTIC` tasks, preserve the heuristic only when it is
   explicitly model-informed: route/set-packing, interval scheduling,
   assignment, min-cost flow, or resource-capacity subproblems should seed or
   repair the constructive phase.
