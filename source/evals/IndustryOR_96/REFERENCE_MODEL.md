# Reference Model

The reference model enumerates every feasible aggregate cutting pattern for each
raw pipe lot and saw shift. A feasible pattern respects lot-specific usable
length, kerf, remnant, grade and finish eligibility, maximum piece count,
maximum distinct sizes, and forbidden same-pipe pairings.

Integer variables select how many pipes use each feasible lot-shift-pattern.
Binary variables activate patterns, raw lots, and the prefix of used frequency
ranks. The model minimizes raw pipe cost, shift labor cost for per-pipe and
setup minutes, accepted surplus penalties, and rank-administration surcharges.

Demand may be exceeded only up to each size's public surplus allowance. Shift
service commitments, lot availability, minimum lot release quantities, shift
minute budgets, setup limits, and active pattern count limits are enforced.
