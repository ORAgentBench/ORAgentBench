# Problem and Data Understanding

## Contents

1. Frame the decision
2. Handle ambiguity
3. Inspect data proportionally
4. Understand keys, units, and time
5. Run early feasibility checks
6. Recognize data risks

## 1. Frame the decision

Start with a short decision brief:

```text
Decision:
Decision maker or consumer:
Horizon and timing:
Objective/priorities:
Hard requirements:
Allowed compromises:
Required output:
Runtime/deployment constraints:
```

Separate the real decision from convenient proxy metrics. For example, minimize
cost may be secondary to meeting service, safety, or legal requirements.

Clarify information timing in dynamic or uncertain problems: which values are
known when each decision is made?

For complex work, map major requirements to model treatment and validation.
For small work, a concise assumption list is enough.

## 2. Handle ambiguity

Spend effort according to impact.

- Resolve ambiguity that changes feasibility, objective, timing, or output.
- State a reasonable convention when evidence supports it.
- Ask for clarification when alternatives would lead to materially different
  decisions and clarification is available.
- Use sensitivity cases when no single interpretation is defensible.
- Do not invent missing prices, capacities, or policies.

Distinguish:

- observed facts;
- derived values;
- modeling assumptions;
- data corrections;
- scenario choices.

## 3. Inspect data proportionally

For each relevant source understand:

- schema and representative rows;
- entity keys;
- measures and units;
- time fields;
- missing/sentinel values;
- expected role in the model.

For large tables:

1. inspect file size, columns, and a few rows;
2. identify the columns needed for joins and decisions;
3. use chunked counts, filters, and aggregates;
4. load only the required subset;
5. inspect unusual groups rather than printing the whole table.

The bundled `scripts/inspect_data.py` previews CSV, TSV, JSON, JSONL, and NDJSON
sources. It is an orientation tool, not a substitute for domain-specific data
validation. Its sample types are lexical hints, not a data contract; infer
identifier semantics from keys and source documentation. Numeric-looking values
with leading zeros remain strings.

## 4. Understand keys, units, and time

### Keys and joins

Check the joins that can change model semantics:

- primary-key duplicates;
- unmatched foreign keys;
- one-to-many versus many-to-many relationships;
- identifier type and formatting;
- sparse relationship tables versus complete matrices.

Many-to-many joins can duplicate quantities and objective terms. Compare row
counts or aggregates before and after the join.

### Units

Track conversions that matter:

```text
parameter | source unit | model unit | conversion
```

Common mismatches include daily versus hourly capacity, currency versus
thousands, energy versus power, weight versus volume, and distance versus time.

### Time and state

Define whether quantities are measured at the start or end of a period/event.
Check lead-time offsets, inclusive/exclusive windows, time zones, and terminal
state conventions.

## 5. Run early feasibility checks

Use cheap necessary conditions before optimization:

- mandatory demand versus total and local supply;
- required workload versus eligible capacity;
- cumulative demand versus inventory and arrivals;
- network reachability;
- time-window reachability;
- lower bounds versus upper bounds;
- fixed commitments versus available resources.

Global sufficiency does not imply local feasibility. Check the dimensions that
restrict substitution: product, skill, location, period, mode, or scenario.

These checks diagnose obvious contradictions; they do not replace the model.

## 6. Recognize data risks

Investigate when relevant:

- duplicate keys;
- missing required references;
- lower bound above upper bound;
- negative capacity or duration;
- demand with no eligible option;
- missing initial or terminal state;
- blank values automatically treated as zero;
- sentinel values such as `-1`, `999999`, or `"N/A"`;
- historical data used as if it were a hard future commitment;
- averages masking peaks or heterogeneity.

Correct data only with a defensible rule. Otherwise expose the issue or model
the uncertainty.
