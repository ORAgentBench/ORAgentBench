# Sterile Processing Robust Schedule

A hospital is planning a surgical day with limited operating-room capacity and
a busy Sterile Processing Department. Surgical cases need reusable instrument
trays before the patient can enter the room. After use, trays may be returned
through cleaning, skilled assembly, sterilization, drying, inspection, and
storage before they can support later cases. Some specialty trays can also be
covered by checked-in loaner sets or, in limited circumstances, emergency
sterilization.

You are advising a hospital perioperative command center that must publish a
single operating-room schedule and a scenario-ready sterile-processing plan for
the next surgical day. The bottleneck is not only room time: reusable instrument
trays must cycle through decontamination, washer capacity, skilled assembly,
sterilization, drying, inspection, vendor check-in, and occasional emergency
sterilization.

The planning team must submit one OR case schedule and a scenario-specific SPD
recourse plan. The hospital wants to serve mandatory and high-priority cases,
avoid late starts, keep rooms and SPD equipment from running too far past the
nominal day, reduce loaner and emergency-cycle reliance, and protect implant
and robotic tray quality.

## Public Data

- `config.json` gives the planning horizon, overtime allowances, time
  granularity, and scoring weights.
- `cases.csv` lists surgical cases, specialties, priority, release time, target
  start, latest preferred start, duration, turnover, mandatory status, robotic
  needs, implant flag, and delay/cancellation penalties.
- `rooms.csv` lists OR service lines, room openings, closing times, turnover
  buffer, robot readiness, and implant storage capability.
- `tray_types.csv` lists owned tray sets, initial sterile and dirty counts,
  processing times, cycle type, weight, loaner and emergency eligibility,
  implant sensitivity, robotic packing eligibility, and collision risk.
- `case_tray_requirements.csv` gives the tray quantities needed by each case.
- `washers.csv` lists washer availability, capacity, cycle time, and heavy-tray
  compatibility.
- `sterilizers.csv` lists sterilizer availability, cycle type, capacity, cycle
  time, implant quarantine, and wet-pack sensitivity.
- `assembly_stations.csv` lists skilled assembly stations, staffing, robotic
  cell status, and heavy-tray workload limits.
- `scenarios.csv` gives processing-time multipliers, initial sterile
  shortfalls, loaner delays, staff capacity, and emergency-cycle limits for
  each operating scenario.
- `loaner_vendors.csv` lists which vendors can provide checked loaner tray
  sets, arrival times, available quantities, check-in workload, cost, and
  implant credentialing.
- `specialty_rules.csv` describes which room lines and assembly skills support
  each surgical specialty and how tightly emergency cycles are controlled.
- `cart_delivery_routes.csv` lists sterile cart routes from SPD to each OR,
  including elevator, handling time, room setup buffer, staging lead time,
  capacity, robotic approval, implant approval, and handling cost.
- `cart_delivery_windows.csv` lists scenario-specific cart-trip and tray-set
  capacity windows for the sterile elevators.

## Planning Rules

Every case must have one case decision. A scheduled case must use an allowed
room line, respect robotic and implant room requirements, start after release,
and fit without overlapping another scheduled case in the same room. The same
case schedule is used across all scenarios. Deferring a mandatory case is
allowed only as a last resort and is heavily penalized.

For each scenario, every scheduled case must have exactly the required tray
quantities available by its start time. Regular tray supply comes from initial
sterile inventory and from batches that complete before the case starts.
Submitted tray sourcing should distinguish initial, reprocessed, loaner, and
emergency supply.

Reprocessed batches consume dirty trays from `INIT` or from a prior scheduled
case in the same scenario. A batch cannot begin before the dirty source is
available. Washer, assembly, and sterilizer timing must follow the processing
sequence and remain compatible with equipment capacity, cycle type, tray
weight, station skill, and scenario multipliers. Implant-sensitive trays need
the applicable post-cycle quarantine before they are ready.

Loaner trays must be allowed for the tray type, arrive before the case after
scenario delay, stay within vendor quantities, and satisfy implant credentialing
when the case uses implant-sensitive trays. Loaner check-in workload is part of
the scenario cost.

Case carts are a separate operational bottleneck. Each scheduled case in each
scenario needs a cart departure through the appropriate sterile route to the
scheduled room. The cart must leave within the room's sterile staging window,
arrive with enough setup and room-settle time before the case starts, use an
approved route for robotic or implant cases, and respect the scenario-specific
cart-trip and tray-set capacity windows for the sterile elevators. Trays and
loaners must be ready by cart departure, not merely by the surgical start time.

Emergency sterilization is limited by scenario, specialty, and tray type. It is
expensive and risky, especially for implant-sensitive cases, but it can be used
to preserve a feasible day when regular reprocessing and loaner supply cannot
catch up.

The objective balances cancellation penalties, delay penalties, room overtime,
SPD overtime, loaner costs, emergency-cycle penalties, and quality risk. The
score includes expected scenario cost and a tail-risk component, so a plan that
looks good only in the nominal scenario may score poorly.

## Submission Schema

Submit `submissions/solution.csv` with exactly these columns:

```csv
row_type,scenario_id,case_id,room_id,start_min,scheduled,tray_type,quantity,source,source_case_id,batch_id,washer_id,wash_start,assembly_station,assembly_start,sterilizer_id,sterilizer_start,loaner_vendor,emergency_flag,notes
```

`case` rows:

- one row for every case in `cases.csv`;
- `scheduled` must be `1` or `0`;
- scheduled rows fill `room_id` and `start_min`;
- unscheduled rows leave `room_id` and `start_min` blank;
- all scenario, tray, batch, equipment, source, and vendor fields are blank.

`tray` rows:

- one row or several rows for each scenario, scheduled case, and tray type;
- total quantity by scenario, case, and tray type must match the public
  requirement exactly;
- `source` must be `initial`, `reprocessed`, `loaner`, or `emergency`;
- loaner rows must fill `loaner_vendor`;
- emergency rows should set `emergency_flag` to `1`.

`cart` rows:

- one row for every scheduled case in every scenario;
- fill `scenario_id`, `case_id`, `room_id`, `start_min`, `quantity`,
  `source`, and `batch_id`;
- `source` is the cart delivery route id;
- `batch_id` is the cart id;
- `start_min` is the sterile cart departure minute;
- `quantity` is the total number of tray sets carried for that case;
- leave tray, washer, assembly, sterilizer, loaner, and emergency fields blank.

`batch` rows:

- one row for each reprocessing batch;
- fill `scenario_id`, `batch_id`, `tray_type`, `quantity`, `source_case_id`,
  `washer_id`, `wash_start`, `assembly_station`, `assembly_start`,
  `sterilizer_id`, and `sterilizer_start`;
- `source_case_id` is either a scheduled case that has already ended in that
  scenario or `INIT` for initially dirty trays;
- batch timings are in minutes after `06:00`.
