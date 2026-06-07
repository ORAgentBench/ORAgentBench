# Repo Skills

Store reusable skills here. The default dynamic runtime loader uses
`skills/base-Skills/` when that collection exists; otherwise it falls back to
skills stored directly under `skills/`.

```text
skills/base-Skills/<skill-name>/SKILL.md
skills/Expert-Skills/<skill-name>/SKILL.md
```

Current skill set:

- `or-pyscipopt`: SCIP/PySCIPOpt execution and debugging with the user/project-selected Python environment.
- `optimization-modeling-core`: general natural-language-to-mathematical-model workflow.
- `optimization-solver-repair`: repair crashing, infeasible, rejected, or model/code-inconsistent solver implementations.
- `advanced-mip-patterns`: fixed charges, logic, sequencing, piecewise, and other advanced MIP structures.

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
