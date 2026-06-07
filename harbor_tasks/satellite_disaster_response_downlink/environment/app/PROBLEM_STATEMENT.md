# Satellite Disaster-Response Downlink

A mission operations team is scheduling a short Earth-observation response
campaign after several disaster agencies submit urgent image requests. The team
must decide which requests to image before the actual cloud and downlink
disruption scenario is known. After a scenario is realized, it can adapt the
downlink plan using the observed imagery that is onboard each satellite.

You are helping an Earth-observation mission operations team plan a short
disaster-response horizon. Several agile satellites can image flood, wildfire,
storm-surge, urban-damage, river, and landslide requests, store the imagery
onboard, and downlink it through a small ground-station network. The exact cloud
and station-disruption scenario is unknown when the imaging plan is chosen, but
the downlink plan can adapt after the scenario is known.

The goal is to maximize response value after observation cost, downlink cost,
critical-request penalties, and tail-risk exposure are considered. A request is
valuable only in scenarios where its image is usable and its complete data volume
is downlinked by its deadline.

## Data

`satellites.csv` lists each satellite's onboard memory, initial memory, battery
energy, solar recharge per slot, downlink energy use, downlink thermal load,
and rolling thermal limit.

`ground_stations.csv` lists the available stations and how many simultaneous
satellite contacts each station can support in one slot.

`requests.csv` lists the disaster image requests, criticality, data size, value,
deadline, region, and any stereo-pair grouping. A stereo-pair bonus is earned in
a scenario only when every request in that pair is delivered in that scenario.

`observation_windows.csv` lists the satellite/slot choices that can image each
request, including instrument type, image energy, slew class, and thermal load.

`downlink_windows.csv` lists satellite-to-ground-station contacts and their
nominal data capacity.

`scenarios.csv` gives the probability and target profit for each disruption
scenario.

`scenario_observation_quality.csv` says whether each request is usable in each
scenario and how its delivered value changes.

`scenario_downlink_multipliers.csv` gives the scenario-specific capacity
multiplier for each ground station and slot. A zero multiplier means that contact
capacity is unavailable in that scenario.

`region_ingest_capacity.csv` gives the maximum GB that each disaster-region
analysis cell can ingest in each scenario and slot. It represents analyst,
network, and emergency-command processing limits after the data reaches the
ground.

`config.json` contains planning constants, service floors, costs, and the
tail-risk settings.

## Operating Rules

Observation decisions are first-stage decisions. They must not depend on the
scenario. Downlink decisions are scenario-specific recourse decisions.

Each request can be observed at most once, and only through a listed observation
window. A satellite can perform at most one observation in a slot. If either of
two consecutive observations for the same satellite is marked as high-slew,
there must be a recovery slot between them.

Each satellite has a maximum number of observations over the horizon. It cannot
observe and downlink in the same slot in any scenario. It also has a rolling
thermal envelope. For every scenario, the sum of observation thermal loads and
downlink thermal loads over each configured rolling slot window must stay within
that satellite's thermal limit.

Downlink rows must use listed contacts. In each scenario, the contact capacity is
the nominal contact capacity multiplied by that scenario's station-slot
multiplier. Ground-station antenna counts limit the number of satellites using a
station in the same slot. Data for a request can only be downlinked by the
satellite that observed it, and only after the observation slot. Full request
data must be downlinked by the request deadline to receive credit.

Downlinked data also consumes disaster-region ingest capacity. In a given
scenario and slot, all downlinked GB for requests from the same disaster region
must fit inside that region's ingest capacity for the slot.

For every scenario and satellite, onboard memory and battery energy are tracked
through time. Observations add data to memory and consume image energy.
Downlinks remove data from memory and consume energy per GB. Solar recharge is
available each slot up to the satellite's battery capacity. Battery energy must
stay above the reserve level, and memory must stay within capacity and
nonnegative.

In each scenario, the delivered plan must satisfy the configured critical-request
delivery floor, regional coverage floor, and delivered-value floor over usable
requests.

The score is based on expected scenario profit minus first-stage observation
cost and a weighted tail-risk loss. Scenario profit includes delivered image
value, stereo-pair bonuses, downlink cost, and penalties for usable critical
requests that were not delivered.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of the first-stage observation plan,
  scenario downlink recourse, storage, energy, thermal handling, ingest
  capacity, service floors, and risk treatment.
- `solve.py`: the script used to create the submitted policy.
- `solution.csv`: the observation and scenario downlink policy.
- `solve_log.md`: commands run, solver status, objective or score if available,
  and validation checks.

The `solution.csv` file must have exactly these columns:

```csv
row_type,scenario_id,satellite_id,slot,request_id,ground_station,mode,quantity
```

Use `observe` rows for first-stage imaging decisions. Use `downlink` rows for
scenario-specific data transfers.

For an observation:

- `row_type` is `observe`;
- `scenario_id`, `ground_station`, and `quantity` are blank;
- `satellite_id`, `slot`, and `request_id` identify a listed observation window;
- `mode` is `image`.

For a downlink:

- `row_type` is `downlink`;
- `scenario_id` identifies the scenario;
- `satellite_id`, `slot`, and `ground_station` identify a listed contact;
- `request_id` identifies the image data being transmitted;
- `mode` is `downlink`;
- `quantity` is the GB transmitted on that row.
