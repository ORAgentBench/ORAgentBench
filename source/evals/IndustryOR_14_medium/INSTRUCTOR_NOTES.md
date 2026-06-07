# Instructor Notes

Seed id `14` is the dinner protein maximization problem. The preserved core is
the choice of proteins and vegetables under budget, meal weight, and vegetable
variety rules.

The expansion is intentionally medium-scale: five days and fourteen ingredients.
The main modeling burden is not size, but the interaction between integer
service units, use binaries, daily menu diversity, station capacity, weekly
frequency rules, and a public data packet that requires joining ingredient
catalog, nutrition, cost, limit, and station-assignment tables. Supplier,
allergen, and historical-feedback tables are intentionally relevant business
context but not hard constraints. The seafood and plant-protein requirements
make the original salmon/tofu ingredients materially relevant despite their
different economics.

Public files disclose every rule checked by the evaluator. Reference metrics and
the solved menu must stay hidden.
