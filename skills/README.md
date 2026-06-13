# Repo Skills

Store reusable skills here. The default dynamic runtime loader uses
`skills/base-Skills/` when that collection exists; otherwise it falls back to
skills stored directly under `skills/`.

```text
skills/base-Skills/<skill-name>/SKILL.md
skills/Expert-Skills/<skill-name>/SKILL.md
```

Current skill set:

Base skills:

- `or-pyscipopt`: SCIP/PySCIPOpt execution and debugging with the user/project-selected Python environment.
- `optimization-modeling-core`: general natural-language-to-mathematical-model workflow.
- `optimization-solver-repair`: repair crashing, infeasible, rejected, or model/code-inconsistent solver implementations.
- `advanced-mip-patterns`: fixed charges, logic, sequencing, piecewise, and other advanced MIP structures.

Expert skills:

- `metaheuristic-optimization`: feasible heuristic, local-search, and matheuristic design.
- `column-generation`: restricted-master, exact-pricing, and integer-completion workflows.
- `constraint-programming`: CP concepts with executable PySCIPOpt fallback encodings.
- `stochastic-optimization`: scenarios, nonanticipativity, chance constraints, CVaR, and robust alternatives.
- `multi-objective-optimization`: payoff tables, epsilon constraints, priorities, and Pareto filtering.
- `routing-optimization`: vehicle routing, dispatch, route-state propagation, heuristics, extraction, and route replay.
- `network-flow-optimization`: sparse flow, circulation, multi-commodity capacity, network design, and flow validation.
- `or-workflow`: general end-to-end decision, data, modeling, solving, diagnosis, validation, and delivery workflow.
- `or-diagnosis-repair`: evidence-driven diagnosis and repair across data, model construction, solver status, search, numerics, output, and downstream validation.

### Expert skill provenance

The domain expert skills below are adapted and substantially rewritten for the
ORAgentBench runtime from
[`kishorkukreja/awesome-supply-chain`](https://github.com/kishorkukreja/awesome-supply-chain)
at upstream commit
[`f8cf557`](https://github.com/kishorkukreja/awesome-supply-chain/commit/f8cf557df58af5a39de99016f2273904afa6d09b).
`or-workflow` is an original, solver-agnostic workflow skill that can coordinate
the local base and domain expert skills.

| Local expert skill | Source |
|---|---|
| `metaheuristic-optimization` | [`skills/metaheuristic-optimization`](https://github.com/kishorkukreja/awesome-supply-chain/tree/f8cf557df58af5a39de99016f2273904afa6d09b/skills/metaheuristic-optimization) |
| `column-generation` | [`skills/column-generation`](https://github.com/kishorkukreja/awesome-supply-chain/tree/f8cf557df58af5a39de99016f2273904afa6d09b/skills/column-generation) |
| `constraint-programming` | [`skills/constraint-programming`](https://github.com/kishorkukreja/awesome-supply-chain/tree/f8cf557df58af5a39de99016f2273904afa6d09b/skills/constraint-programming) |
| `stochastic-optimization` | [`skills/stochastic-optimization`](https://github.com/kishorkukreja/awesome-supply-chain/tree/f8cf557df58af5a39de99016f2273904afa6d09b/skills/stochastic-optimization) |
| `multi-objective-optimization` | [`skills/multi-objective-optimization`](https://github.com/kishorkukreja/awesome-supply-chain/tree/f8cf557df58af5a39de99016f2273904afa6d09b/skills/multi-objective-optimization) |
| `routing-optimization` | [`skills/vehicle-routing-problem`](https://github.com/kishorkukreja/awesome-supply-chain/tree/f8cf557df58af5a39de99016f2273904afa6d09b/skills/vehicle-routing-problem), [`skills/vrp-time-windows`](https://github.com/kishorkukreja/awesome-supply-chain/tree/f8cf557df58af5a39de99016f2273904afa6d09b/skills/vrp-time-windows), and [`skills/pickup-delivery-problem`](https://github.com/kishorkukreja/awesome-supply-chain/tree/f8cf557df58af5a39de99016f2273904afa6d09b/skills/pickup-delivery-problem) |
| `network-flow-optimization` | [`skills/network-flow-optimization`](https://github.com/kishorkukreja/awesome-supply-chain/tree/f8cf557df58af5a39de99016f2273904afa6d09b/skills/network-flow-optimization) |
| `or-workflow` | Original solver-agnostic end-to-end OR workflow authored in this repository |
| `or-diagnosis-repair` | Original evidence-driven OR diagnosis and repair workflow authored in this repository |

The adapted skills are environment-specific rewrites rather than verbatim
copies. Examples that depended on unavailable packages or visualization were
removed or replaced with PySCIPOpt, NumPy, SciPy, NetworkX, or standard-library
alternatives.
License and attribution details are in `Expert-Skills/LICENSE`.

When adding or substantially extending an expert skill, update this table in
the same change and pin every upstream source link to a commit.

These skills are agent-facing solving aids. Keep benchmark-authoring workflow
rules, hidden evaluator notes, and source-mirror maintenance instructions out of
this folder unless they are intentionally safe for a task-solving agent to see.
ORAgentBench task authoring is Harbor-first: edit `harbor_tasks/<task>` directly,
then mirror the runnable package back to `source/` with:

```bash
bash scripts/sync_harbor_sources.sh --tasks <task>
```

Experiment YAML can select one or more skill collections without changing the
checked-in Harbor tasks:

```yaml
skills:
  dirs:
    - ORAgentBench/skills/base-Skills
    - ORAgentBench/skills/Expert-Skills
```

The loader copies the selected task packages to a temporary directory, overlays
the skills there, and points Harbor at the temporary copy. If two collections
contain the same skill name, the later collection wins.

Use `skills: false` in an experiment YAML to run with no skills at all. The
runtime wrapper will create temporary task copies with an empty
`environment/skills` directory and no `skills_dir` in temporary `task.toml`
files.

Manually refresh the skills bundled into Harbor task environments:

```bash
bash scripts/load_skills.sh --tasks <task>
```

Omit `--tasks` to refresh the skills bundled into every Harbor task:

```bash
bash scripts/load_skills.sh
```

This bash script copies the selected repo skills into
`harbor_tasks/<task>/environment/skills` and sets `[environment].skills_dir =
"/skills"` in the task metadata. It accepts repeated `--skills-dir` options,
with later folders overriding same-named earlier skills.

To inspect without writing:

```bash
bash scripts/load_skills.sh --tasks <task> --dry-run
```
