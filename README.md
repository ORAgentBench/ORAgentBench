# ORAgentBench

ORAgentBench is a Harbor-style benchmark for evaluating how well AI agents turn
realistic operations-research task descriptions into working optimization
models and validated solution artifacts.

**Editable Harbor tasks** live in [`harbor_tasks/`](harbor_tasks/).  
**Source mirrors** live in [`source/agent_envs/`](source/agent_envs/) and
[`source/evals/`](source/evals/).  
**Reusable agent skill collections** live in [`skills/`](skills/).

## What Is ORAgentBench?

ORAgentBench tasks ask an agent to read a public operations packet, write a
mathematical model, implement a solver, and submit auditable files. The task
containers are designed for native PySCIPOpt/SCIP solving by default, with
hidden evaluators checking feasibility and objective/score from the submitted
artifacts.

The benchmark focuses on natural-language-to-optimization ability: assignments,
production planning, routing, scheduling, packing, inventory, and other
modeling-heavy OR scenarios.

## Quick Start

Build the shared task base image once:

```bash
cd ORAgentBench
bash scripts/build_base_image.sh
```

Run one Harbor task:

```bash
cd ORAgentBench
harbor run -p harbor_tasks/IndustryOR_12 -a claude-code -m "<model>"
```

Run the local Harbor task directory:

```bash
cd ORAgentBench
harbor run -p harbor_tasks -a claude-code -m "<model>"
```

Run an experiment config with an agent pre-built into the task base image:

```bash
cd ..
bash ORAgentBench/scripts/run_harbor_prebuild.sh -c ORAgentBench/experiments/config/run_claude_code.yaml
```

Set `pre_build: true` in the YAML to enable this path. The wrapper currently
supports `claude-code`, `codex`, and `mini-swe-agent`; it builds
`harbor-oragentbench-{agent}` and also tags that image as
`oragentbench-base:py311-scip` so existing task Dockerfiles can keep their
standard `FROM` line. With `--skip-build`, the wrapper first reuses a local
prebuilt image if present. If a remote image is configured through
`pre_build.pull_image` or `ORAGENTBENCH_PREBUILT_IMAGE_PREFIX`, it tries
`docker pull` next, and only builds locally if the image is neither local nor
pullable.

For Docker Hub-published prebuilt images, the `li14` tags for Claude Code,
Codex, and Mini SWE Agent are multi-arch (`linux/amd64` and `linux/arm64`), so
the same command works on Linux x86_64 and Apple Silicon Mac machines:

```bash
export ORAGENTBENCH_PREBUILT_IMAGE_PREFIX="docker.io/li14"

cd ..
bash ORAgentBench/scripts/run_harbor_prebuild.sh \
  -c ORAgentBench/experiments/config/run_claude_code.yaml \
  --skip-build

bash ORAgentBench/scripts/run_harbor_prebuild.sh \
  -c ORAgentBench/experiments/config/run_codex.yaml \
  --skip-build
```

Run the bundled oracle for a task, if your Harbor setup exposes an oracle agent:

```bash
cd ORAgentBench
harbor run -p harbor_tasks/IndustryOR_12 -a oracle
```

## Task Layout

Each Harbor task has this shape:

```text
harbor_tasks/<task>/
  instruction.md
  task.toml
  environment/
    Dockerfile
    app/
      AGENT_BRIEF.md
      PROBLEM_STATEMENT.md
      data/
      submissions/
  solution/
    solve.sh
    solve_reference.py
    evaluate_solution.py
  tests/
    test.sh
    evaluate_solution.py
```

Agents work only inside `/app` and are expected to create:

- `/app/submissions/model.md`
- `/app/submissions/solve.py`
- `/app/submissions/solve_log.md`
- `/app/submissions/solution.csv` or `/app/submissions/solution.json`

## Creating Or Refreshing Tasks

Edit the runnable Harbor package directly. For a standard single-step task,
the public prompt and data live under `harbor_tasks/<task>/environment/app`,
the verifier lives under `harbor_tasks/<task>/tests`, and the reference solver
lives under `harbor_tasks/<task>/solution`.

After editing a task, refresh the source mirror:

```bash
cd ORAgentBench
bash scripts/sync_harbor_sources.sh --tasks IndustryOR_12
```

Use `--dry-run` first when you want to inspect which source mirror files would
be replaced.

Task Dockerfiles default to:

```dockerfile
FROM oragentbench-base:py311-scip
```

Build that image with `bash scripts/build_base_image.sh` before running Harbor.
To mirror every Harbor task back into `source/`, omit `--tasks`:

```bash
cd ORAgentBench
bash scripts/sync_harbor_sources.sh
```

The old source-to-Harbor exporter is still present for legacy compatibility:
`bash scripts/export_harbor_tasks.sh --tasks <task>`. Avoid it for normal task
authoring, because it rewrites `harbor_tasks/<task>` from the source mirror.

## Skill Loading

Skills are selected at Harbor launch time, not by permanently rewriting the
checked-in task packages. By default, `scripts/run_harbor_prebuild.sh`
dynamically loads the base skill collection. If `skills/base-Skills/` exists,
that directory is used; otherwise the wrapper falls back to skills stored
directly under `skills/`.

The wrapper copies each selected Harbor task to a temporary directory, overlays
the configured skills into `environment/skills`, points the temporary
`task.toml` at `/skills`, and runs Harbor from the temporary config. The
original `harbor_tasks/` tree is left unchanged.

Experiment YAML can override the loaded skill collections. List one or more
directories under `skills.dirs`; each directory may either be a collection of
`<skill-name>/SKILL.md` folders or a single skill folder. Later directories
override earlier directories when they contain the same skill name:

```yaml
skills:
  dirs:
    - ORAgentBench/skills/base-Skills
    - ORAgentBench/skills/Expert-Skills
  environment_skills_dir: /skills
```

Set `skills: false` to run with no skills at all. The wrapper still uses
temporary task copies, but it empties `environment/skills` and removes
`[environment].skills_dir` from the temporary `task.toml`:

```yaml
skills: false
```

When using `--resume`, Harbor resumes the existing job config. Dynamic skills
are not reapplied; start a new job or cleanly recreate the job config when you
need a different skill selection.

For a manual refresh of the skills bundled into Harbor task environments:

```bash
cd ORAgentBench
bash scripts/load_skills.sh
```

The manual loader is implemented directly in bash and does not call a Python
loader script. It accepts repeated `--skills-dir` options, copies skills in
order with later same-name skills replacing earlier ones, and sets
`[environment].skills_dir = "/skills"` in `task.toml`.

After editing or syncing, inspect `instruction.md`, `task.toml`,
`environment/Dockerfile`, `tests/test.sh`, and `solution/solve.sh` before
treating the task as ready.


## Development Notes

- Keep public task files in `harbor_tasks/<task>/environment/app`.
- Keep hidden evaluator files in `harbor_tasks/<task>/tests`.
- Keep reference/oracle files in `harbor_tasks/<task>/solution`.
- Keep the `source/agent_envs/<task>` and `source/evals/<task>` trees as
  synchronized mirrors by running `scripts/sync_harbor_sources.sh`.
- Do not put provenance or raw source notes under
  `harbor_tasks/<task>/environment/app/data/source`; runnable tasks must not
  expose source metadata to agents.
- Do not leak hidden evaluator logic, reference optimums, or solved submissions
  into `environment/app`.
- Prefer native PySCIPOpt for agent-facing solve code.
