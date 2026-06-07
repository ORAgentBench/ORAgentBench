# Precision Agriculture Sprayer-Tanker Routing

A precision agriculture contractor must spray a set of crop fields during one operating day. Several self-propelled sprayers leave a service depot with product in their tanks, visit assigned fields, and apply a crop-protection mix. Tender trucks do not spray fields; they shuttle product from the depot to listed field pads and must meet sprayers at the same pad and time when a sprayer needs a refill.

The planning goal is to minimize operating cost while producing a feasible, synchronized route schedule. Cost includes sprayer and tender travel, tender reload activity, field setup and spray time, waiting at synchronized refills, lateness after preferred agronomic windows, and penalties for applying below the listed ideal rate. Every field must be sprayed exactly once within its hard window and within its allowed application-rate range.

## Data

All input files are in `/app/data/`.

- `config.json`: depot location, operating horizon, travel parameters, service rates, synchronization tolerance, and cost weights.
- `sprayers.csv`: sprayer tank sizes, starting product, speed, operating windows, access class, and field capability.
- `tenders.csv`: tender capacities, speed, reload rate, refill rate, and shift limits.
- `mixes.csv`: crop-protection mix families and rinse requirements.
- `fields.csv`: field coordinates, area, terrain, required mix, weather zone, application-rate interval, time windows, access class, sensitivity, and priority.
- `pads.csv`: legal refill/rinse pads, coordinates, access classes, water availability, and supported mixes.
- `sensitive_separations.csv`: field pairs that need a minimum time separation between spray starts.
- `cluster_windows.csv`: agronomic blocks where all listed fields must be completed within a limited elapsed time after the first field in the block starts.
- `weather_windows.csv`: mix-specific weather and drift windows by field zone.
- `pad_capacity.csv`: simultaneous service capacity at each pad.
- `pad_blackouts.csv`: temporary pad closure intervals caused by local traffic, irrigation, or shared-lane conflicts.

Times are minutes after midnight. Distances are computed from coordinates and the listed road factor.

## Operating Rules

Each field must be sprayed once by a compatible sprayer. The applied liters for a field must be within the field's minimum and maximum rate multiplied by its area. Applying less than the ideal rate is allowed but penalized. Field service time depends on field area, terrain, sprayer productivity, fixed setup, and applied liters.

Sprayers start at the depot with the listed starting mix and starting tank volume. A sprayer may spray only when its current tank mix matches the field's required mix and enough product remains in the tank. Refills occur only at listed pads and must be synchronized with a tender event at the same pad. A refill cannot exceed the sprayer tank's remaining capacity.

A sprayer may change to a different residue family only by visiting a water-capable pad and recording a rinse event before receiving the new mix. Rinsing empties the sprayer tank and consumes the listed rinse time. Pads and vehicles also have access-class restrictions.

Tenders start at the depot and may reload product at the depot. A tender reload chooses one mix and a loaded quantity that fits the tender capacity. After reloading, the tender can deliver that mix to one or more synchronized sprayer refills until its onboard quantity is depleted. Product delivery at a rendezvous must match the sprayer refill in pad, mix, liters, and service time. Tenders must respect travel time, reload time, refill time, capacity, and shift limits.

Field service must lie inside both the field's hard time window and one listed weather window for that field's weather zone and mix. Starts after the preferred latest time are feasible but penalized. The listed sensitive field pairs require minimum spacing between spray starts. Each cluster-window row lists a block of fields that must finish within the listed elapsed time after the first field in that block starts.

Pad service is also constrained. A rinse or synchronized refill cannot overlap a blackout interval at that pad. Each pad has a simultaneous service capacity, and separate sprayer service intervals at the same pad must leave enough turnover time for hose handling and lane clearance.

## Submission Schema

Write `/app/submissions/solution.json` with this structure:

```json
{
  "sprayer_routes": [
    {
      "sprayer_id": "SP01",
      "events": [
        {
          "event_id": "S001",
          "event_type": "spray",
          "field_id": "F01",
          "arrival_min": 410.0,
          "start_min": 414.0,
          "end_min": 438.5,
          "applied_liters": 385.2
        },
        {
          "event_id": "R001",
          "event_type": "rendezvous",
          "sync_id": "SYNC001",
          "pad_id": "P01",
          "tender_id": "TN01",
          "arrival_min": 512.0,
          "start_min": 520.0,
          "end_min": 533.0,
          "mix_id": "MIX_A",
          "refill_liters": 760.0
        },
        {
          "event_id": "W001",
          "event_type": "rinse",
          "pad_id": "P02",
          "arrival_min": 650.0,
          "start_min": 652.0,
          "end_min": 676.0,
          "from_mix_id": "MIX_A",
          "to_mix_id": "MIX_B"
        }
      ]
    }
  ],
  "tender_routes": [
    {
      "tender_id": "TN01",
      "events": [
        {
          "event_id": "L001",
          "event_type": "reload",
          "arrival_min": 360.0,
          "start_min": 360.0,
          "end_min": 386.0,
          "mix_id": "MIX_A",
          "loaded_liters": 2500.0
        },
        {
          "event_id": "T001",
          "event_type": "rendezvous",
          "sync_id": "SYNC001",
          "sprayer_id": "SP01",
          "pad_id": "P01",
          "arrival_min": 514.0,
          "start_min": 520.0,
          "end_min": 533.0,
          "mix_id": "MIX_A",
          "delivered_liters": 760.0
        }
      ]
    }
  ]
}
```

Event times must be nondecreasing along each vehicle route. Spray events use `field_id`; sprayer rendezvous and rinse events use `pad_id`; tender reload events occur at the depot and do not need a pad.
