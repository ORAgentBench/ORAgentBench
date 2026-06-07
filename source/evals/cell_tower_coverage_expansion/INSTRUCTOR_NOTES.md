# Instructor Notes

This task is derived from line 55 of `OptMATH_Bench_166.jsonl`, the Cell Tower
Coverage Planning seed. The expansion preserves the budgeted maximum-coverage
core while adding realistic telecom planning constraints that require stronger
binary linking, shared-capacity reasoning, district aggregation, and careful
handling of sparse feasible-link tables.

The intended difficulty is L3 near L4: larger than a toy maximum-coverage
problem and with several interacting business rules, but still solvable by a
direct aggregate MIP within a 300 second benchmark budget.
