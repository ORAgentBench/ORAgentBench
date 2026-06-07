# Robust Kidney Exchange Clearing
You are supporting a regional kidney exchange program preparing one quarterly
clearing run.

## Planning Goal

Create a quarterly kidney exchange clearing plan for a network of transplant
hospitals. The pool contains incompatible patient-donor pairs plus altruistic
donors. Public compatibility arcs describe which donor can donate to which
patient, along with travel time, virtual-crossmatch quality, estimated
failure risk, and clinical value.

Select directed exchange cycles among patient-donor pairs and altruistic donor
chains, then assign each selected exchange to surgery day(s). The plan should
maximize clinical value after accounting for failure risk, courier burden,
and tail-risk stress scenarios, while respecting hospital resources and
regional balance. The pool is large enough that the main challenge is choosing
good exchange structures and surgery days, not reading a tiny matching table by
inspection.

## Operational Rules

Each patient-donor pair can receive at most one kidney in the clearing plan.
If a pair appears inside a cycle, its donor also gives within that same cycle.
If a pair appears inside an altruistic chain, it receives from the previous
donor in the chain, and its own donor may continue the chain to the next
listed pair. Altruistic donors can start at most one chain.

Cycles may contain two or three patient-donor pairs. All transplants in a
cycle happen on the assigned day. Altruistic chains may contain one to three
patient-donor pairs. A chain uses consecutive operating days, with the first
two links on the start day and the next two links on the following day.
The program can actively coordinate only a limited number of altruistic chain
starts in the round, so cycles and chains must be balanced rather than relying
on every altruistic donor at once.

Every arc used by a selected cycle or chain must appear in `donor_edges.csv`.
The recipient must be able to accept the courier travel time on that arc. If
an arc requires late courier movement, the donor hospital must be marked as
able to ship late.

For every surgery day, each hospital has limited donor retrieval slots,
recipient transplant slots, and immunology lab review slots. A selected link
uses a retrieval slot at the donor hospital and a transplant slot at the
recipient hospital on the link's surgery day. Links with weak virtual
crossmatch quality use one immunology lab slot in the recipient hospital's
region on that day.

Recipient hospitals also publish daily surgical-team calendars. Critical,
highly sensitized, or weak-crossmatch transplants require a senior transplant
team slot at the recipient hospital on the surgery day. Pediatric recipients
require a pediatric transplant team slot at the recipient hospital on that day.
These team limits are separate from the ordinary transplant-slot capacity.

Cross-region kidney shipments use fixed courier lanes. Each donor-region to
recipient-region lane has a day-specific shipment limit, reflecting blood
sample timing, cold-ischemia control, and courier availability. Same-region
links do not consume a cross-region lane, but every cross-region link in a
cycle or chain consumes one lane slot on the link's surgery day.

The plan must meet service floors for highly sensitized patients and pediatric
patients. Each region also has a minimum transplant floor. Cross-region donor
flows must stay balanced enough that no region exports substantially more
donor opportunities than it receives as patient transplants.

The score rewards high-value transplants that remain useful under failure
stress, and penalizes long courier moves, fragile cycles, and weak tail-risk
performance. The data include several stress scenarios that amplify failure
risks differently; a strong plan should avoid relying only on structures that
look good in the baseline case.

## Data Dictionary

`data/config.json`

- global limits for cycle and chain lengths, high-priority service floors,
  active chain starts, candidate filtering, risk thresholds, scoring weights,
  and solve-budget hints.

`data/hospitals.csv`

- hospital region, donor retrieval capacity, recipient transplant capacity,
  immunology lab capacity, late-courier capability, and coordination cost.

`data/surgical_teams.csv`

- daily senior-team and pediatric-team capacity for each recipient hospital.
  These capacities apply only to the transplant day of selected links that
  need those teams.

`data/courier_lanes.csv`

- daily cross-region courier lane capacity and cold-ischemia risk flags for
  donor-region to recipient-region shipments.

`data/planning_days.csv`

- available surgery days and non-round day factors reflecting uneven staffing.

`data/region_policy.csv`

- minimum regional transplant targets and cross-region credit balance limits.

`data/patient_pairs.csv`

- pair hospital, region, blood types, cPRA, pediatric flag, dialysis waiting
  time, priority tier, and maximum accepted courier travel time.

`data/altruistic_donors.csv`

- altruistic donor hospital, region, blood type, first available day, and
  chain-start value.

`data/donor_edges.csv`

- directed compatibility arcs from a patient-pair donor or altruistic donor to
  a patient recipient, with travel time, crossmatch score, failure probability,
  value, and courier flags.

`data/stress_scenarios.csv`

- fixed stress cases used to value robustness against crossmatch failures and
  courier disruption.

## Submission Format

Create `submissions/solution.json` with this top-level structure:

```json
{
  "cycles": [
    {
      "cycle_id": "C001",
      "day_id": "DAY2",
      "pair_sequence": ["P004", "P021", "P037"]
    }
  ],
  "chains": [
    {
      "chain_id": "A01_CHAIN1",
      "start_day_id": "DAY1",
      "altruistic_donor_id": "A01",
      "pair_sequence": ["P010", "P044", "P002", "P058"]
    }
  ]
}
```

Use any stable string identifiers for `cycle_id` and `chain_id`. Include every
selected cycle and chain. Omit empty lists only if no structure of that type is
selected.
