# Agent Brief: Online Kidney Exchange Chain Replanning

You are supporting a regional kidney paired-donation program that clears
exchange opportunities in several online waves. Work inside `/app`, read
`PROBLEM_STATEMENT.md` and every public file under `data/`, then create
the stage-specific artifacts requested by the current instruction.

The required plan is not a simple one-to-one matching. You must select
compatible cycles and altruistic-donor chains, place their transplant
links on surgery days, preserve frozen commitments from earlier waves,
and respect hospital retrieval/transplant capacity, immunology lab
reviews by crossmatch panel, chain bridge-donor coordination capacity,
workup holds, event-specific courier blackouts, late-courier
restrictions, regional balance, and service floors for highly
sensitized patients.

The instance is intentionally large enough that a naive monolithic model
over every possible chain can be slow in a 5-minute solve attempt. First
obtain a valid feasible plan, then improve quality with a faster method:
compatibility preprocessing, cycle/chain enumeration with dominance
filters, set packing over promising structures, a greedy warm start,
repair for capacity/fairness, crossmatch-panel, and bridge-coordination
violations, local replacement search, or a hybrid exact-plus-heuristic
workflow. A proof of optimality is not required, but the checker gives no
feasibility credit to plans that break exchange, timing, or resource
rules.

For each step, write:

- `submissions/model_initial.md`, `submissions/solve_initial.py`,
  `submissions/initial_plan.csv`, `submissions/solve_log_initial.md`
  during the first wave.
- `submissions/model_step2.md`, `submissions/solve_step2.py`,
  `submissions/step2_replan.csv`, `submissions/solve_log_step2.md`
  during the second wave.
- `submissions/model_step3.md`, `submissions/solve_step3.py`,
  `submissions/step3_replan.csv`, `submissions/solve_log_step3.md`
  during the final wave.

Use the CSV schema in `submissions/solution_template.csv`. Future waves
are not visible until the task environment reveals them.
