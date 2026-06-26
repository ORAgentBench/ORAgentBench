<div align="center">

# ORAgentBench

**Can LLM Agents Solve Challenging Operations Research Tasks End to End?**

[Project Website](https://oragentbench.github.io/) · [arXiv:2606.19787](https://arxiv.org/abs/2606.19787)

</div>

> 107 human-reviewed executable tasks | Easy · Medium · Hard |
> Feasibility · Quality · Pass Rate

ORAgentBench is the first execution-grounded benchmark for evaluating
autonomous LLM agents on realistic end-to-end operations-research workflows.

Real OR work is not formulation alone. It requires data reconciliation, model
design, implementation, solver execution, validation, and revision before a
decision can be used. Existing OR benchmarks usually evaluate either solvers on
already-formalized instances or models that translate text into formulations.
ORAgentBench instead evaluates the complete workflow from operational artifacts
to validated decisions.

![Motivation and scope of ORAgentBench](assets/figures/overview.png)

*Realistic OR work relies on coordinated expertise. ORAgentBench asks one
autonomous agent to complete the executable workflow inside an isolated OR
environment.*

## Benchmark Overview

Each task is packaged as an isolated Harbor environment with a natural-language
brief, multi-file operational data, configuration artifacts, and a required
submission schema. Given this public task packet, an agent must jointly choose
a modeling strategy and a solving strategy, implement them as executable code,
and produce a concrete decision artifact. A hidden task-specific validator then
checks the artifact rather than judging the plausibility of the formulation.

| Component | Description |
|---|---|
| **Task input** | Operational brief, tables, calendars, scenarios, capacities, inventories, and domain rules |
| **Agent workflow** | Reconcile the data, design the model and solving strategy, implement and execute the solver, validate, and revise |
| **Agent output** | Model documentation, executable solver code, solver logs, and decision files |
| **Hidden evaluation** | Submission schema, hard-constraint feasibility, and normalized objective quality |

Tasks cover planning, routing, scheduling, packing, network design, inventory,
resource allocation, and dynamic replanning. They are built from OR papers,
benchmark seeds, public data, and realistic operational scenarios.

The benchmark contains 107 tasks: 32 easy, 41 medium, and 34 hard. Eight tasks
use staged events to evaluate multi-step replanning. Difficulty is calibrated
from L1 to L5 using modeling burden, constraint coupling, dynamic structure,
data scale, and solving-strategy requirements.

![ORAgentBench composition](assets/figures/benchmark_composition.png)

*ORAgentBench varies along six construction-time difficulty dimensions, task
mode, and reference-model scale. Difficulty is not determined by instance size
alone.*

The benchmark reports feasibility, normalized objective quality, and pass rate.
Feasibility is a hard gate, and a task is passed only when the decision artifact
is feasible and its normalized quality exceeds `0.4`.

The paper evaluates 14 frontier model-agent configurations over all 107 tasks.
The best configuration passes 35.51% of all tasks and 20.59% of hard tasks.
Feasibility is consistently higher than pass rate, exposing the benchmark's
central **feasibility-quality gap**: current agents can often produce valid
decisions, but still struggle to make them operationally competitive. Failure
analysis attributes much of the remaining gap to missed business rules, brittle
formulations, weak feasible-solution construction, and insufficient solution
improvement rather than coding alone.

ORAgentBench also provides reference solvers, reusable optimization skills,
experiment configurations, and result-analysis utilities. The pre-build
workflow currently supports Claude Code, Codex, and Mini SWE Agent.

## Contents

- [Benchmark Overview](#benchmark-overview)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [Run Agent Experiments](#run-agent-experiments)
- [Configure Experiments](#configure-experiments)
- [Skills](#skills)
- [Task Development](#task-development)
- [Project Structure](#project-structure)
- [Common Commands](#common-commands)
- [Citation](#citation)
- [License](#license)

## Prerequisites

- Python with [`uv`](https://docs.astral.sh/uv/) available for installing
  Harbor.
- Docker with a running daemon. Task environments are Linux containers.
- Bash for the repository scripts.
- An API key for the model provider used by an agent experiment. The bundled
  oracle does not require a model API key.

Install the Harbor CLI:

```bash
uv tool install harbor
```

Confirm that Harbor and Docker are available:

```bash
harbor --version
docker ps
```

The task image uses Python 3.11 with PySCIPOpt/SCIP, Pyomo, NumPy, pandas,
SciPy, and NetworkX. Agent-facing tasks do not require Gurobi.

## Quick Start

Run all commands in this README from the ORAgentBench project root.

Build the shared task image:

```bash
bash scripts/build_base_image.sh
```

Run one task with the bundled deterministic oracle:

```bash
harbor run -p harbor_tasks/IndustryOR_12 -a oracle
```

Run the same task with a supported Harbor agent:

```bash
harbor run \
  -p harbor_tasks/IndustryOR_12 \
  -a claude-code \
  -m "<model>"
```

Run the complete task directory:

```bash
harbor run \
  -p harbor_tasks \
  -a claude-code \
  -m "<model>"
```

Each task asks the agent to work under `/app` and produce the artifacts declared
in its `task.toml`. Standard single-step tasks usually require:

```text
/app/submissions/model.md
/app/submissions/solve.py
/app/submissions/solve_log.md
/app/submissions/solution.csv  # or solution.json
```

## Run Agent Experiments

The pre-build wrapper installs the selected agent CLI into a reusable Docker
image, applies the configured skill collection to temporary task copies, and
then launches Harbor. Checked-in task packages remain unchanged.

Inspect a batch run without building images or starting Harbor:

```bash
bash scripts/run_harbor_prebuild.sh \
  -c experiments/config/run_codex.yaml \
  --dry-run
```

Run a configured experiment:

```bash
bash scripts/run_harbor_prebuild.sh \
  -c experiments/config/run_codex.yaml
```

Reuse a local pre-built image or pull a configured image:

```bash
bash scripts/run_harbor_prebuild.sh \
  -c experiments/config/run_codex.yaml \
  --skip-build
```

Resume an existing job:

```bash
bash scripts/run_harbor_prebuild.sh \
  -c experiments/config/run_codex.yaml \
  --resume
```

Add `--cleanup-before-resume` when a stopped job has incomplete trials or
orphan Harbor containers. The wrapper refuses cleanup while another Harbor
process is active.

Published pre-built images can be selected with:

```bash
export ORAGENTBENCH_PREBUILT_IMAGE_PREFIX="docker.io/li14"
```

The published `li14` images are configured for `linux/amd64` and
`linux/arm64`.

Image pulls are attempted three times by default. The Codex config sets
`pre_build.build_on_pull_failure: false`, so a persistent registry/network
failure stops with an explicit error instead of unexpectedly rebuilding the
agent image. Set the option to `true` only when a local build is an acceptable
fallback.

## Configure Experiments

Experiment YAML files live in [`experiments/config/`](experiments/config/).
They define the job directory, concurrency, retry policy, Docker environment,
agent and model settings, metrics, task selection, and optional pre-build
behavior. Start from the configuration matching your agent, then update the
model, task selection, concurrency, and provider environment variables as
needed.

Keep credentials in shell environment variables and reference them from YAML.
For example:

```bash
export YOUR_API_KEY="..."
```

Do not commit real API keys. Review the selected YAML, inspect it with
`--dry-run`, and launch it through `scripts/run_harbor_prebuild.sh` as shown
above.

## Skills

Reusable agent-facing skills live under [`skills/`](skills/):

```text
skills/
├── base-Skills/
│   ├── advanced-mip-patterns/
│   ├── optimization-modeling-core/
│   ├── optimization-solver-repair/
│   └── or-pyscipopt/
└── Expert-Skills/
```

Dynamic skill loading is enabled by default in the pre-build wrapper. Configure
one or more collections in an experiment YAML:

```yaml
skills:
  dirs:
    - ORAgentBench/skills/base-Skills
    - ORAgentBench/skills/Expert-Skills
  environment_skills_dir: /skills
```

Collections are applied in order. A later collection replaces an earlier skill
with the same directory name.

Disable skills for an ablation run:

```yaml
skills: false
```

To update the skills stored directly in checked-in Harbor tasks:

```bash
bash scripts/load_skills.sh --tasks IndustryOR_12 --dry-run
bash scripts/load_skills.sh --tasks IndustryOR_12
```

See [`skills/README.md`](skills/README.md) for the skill layout and override
rules.

## Task Development

ORAgentBench tasks follow a four-stage construction process: scenario selection,
task and data enrichment, agent-assisted validation, and human review. Candidate
settings are retained only when they represent a concrete operational decision,
can run reproducibly in an isolated environment, and admit deterministic
validation. Human review checks data validity, validator correctness, reference
quality, instruction clarity, leakage, shortcuts, and anti-cheating risks.

![ORAgentBench task construction pipeline](assets/figures/task_construction.png)

*Tasks are developed from OR papers, benchmark seeds, and real operational
scenarios through human-agent co-construction, executable validation, and final
human review.*

The runnable Harbor package is the source of truth. Edit tasks directly under:

```text
harbor_tasks/<task>/
├── instruction.md
├── task.toml
├── environment/
│   └── app/              # public packet visible to the agent
├── solution/             # reference/oracle implementation
├── tests/                # hidden evaluator
└── steps/                # staged assets for multi-step tasks, when present
```

Keep the public and hidden boundaries strict:

- Public problem statements, data, and templates belong in
  `environment/app/`.
- Evaluator logic and reference metrics belong in `tests/`.
- Reference solvers and oracle assets belong in `solution/`.
- Provenance-only files, solved submissions, hidden objectives, and evaluator
  details must not be copied into the public packet.

After changing a task, inspect the mirror update before applying it:

```bash
bash scripts/sync_harbor_sources.sh \
  --tasks IndustryOR_12 \
  --dry-run
```

Then synchronize the archival source mirror:

```bash
bash scripts/sync_harbor_sources.sh --tasks IndustryOR_12
```

The mirror locations are:

- `source/agent_envs/<task>` for public task sources
- `source/evals/<task>` for hidden evaluation and reference sources

`scripts/export_harbor_tasks.sh` is retained for legacy source-first tasks and
controlled migrations. It rewrites Harbor packages from `source/`, so it is
not the normal authoring path.

## Project Structure

| Path | Purpose |
|---|---|
| [`harbor_tasks/`](harbor_tasks/) | Runnable Harbor benchmark packages |
| [`experiments/`](experiments/) | Batch-run YAML configurations and launch scripts |
| [`skills/`](skills/) | Reusable optimization skills for agents |
| [`harbor_agents/`](harbor_agents/) | Harbor adapters for pre-installed agent CLIs |
| [`metrics/`](metrics/) | Harbor reward aggregation scripts |
| [`scripts/`](scripts/) | Image build, execution, sync, audit, and analysis tools |
| [`source/`](source/) | Archival public/hidden mirrors, datasets, and legacy helpers |
| [`docker/`](docker/) | Shared task image and pre-built agent images |
| [`analysis/`](analysis/) | Generated benchmark summaries and model-size reports |
| [`ORAgentBench-trajectories/`](ORAgentBench-trajectories/) | Harbor job outputs and trajectories |

## Common Commands

| Command | Purpose |
|---|---|
| `bash scripts/build_base_image.sh` | Build `oragentbench-base:py311-scip` |
| `harbor run -p harbor_tasks/<task> -a oracle` | Validate one task with its reference oracle |
| `bash scripts/run_harbor_prebuild.sh -c <config>` | Run a configured agent experiment |
| `bash scripts/load_skills.sh --tasks <task>` | Refresh bundled task skills |
| `bash scripts/sync_harbor_sources.sh --tasks <task>` | Mirror a Harbor task into `source/` |
| `python scripts/summarize_results.py <job-dir>` | Aggregate scores, pass rates, usage, and runtime |
| `python scripts/analyze_reference_model_sizes.py --existing-only` | Summarize recorded reference-model sizes |

## Documentation Maintenance

Update this README when:

- the task count, difficulty distribution, or multi-step task set changes;
- experiment configuration names or required environment variables change;
- wrapper flags, supported agents, image tags, or skill-loading behavior change;
- the Harbor task layout, scoring logic, source-mirror workflow, or paper
  figures change.

## Citation

If you use ORAgentBench, please cite:

```bibtex
@article{li2026oragentbench,
  title={ORAgentBench: Can LLM Agents Solve Challenging Operations Research Tasks End to End?},
  author={Li, Jiajun and Cai, Mingshu and Li, Yixuan and Ding, Yu and Hou, Ran and Nie, Guanyu and Han, Xiongwei and Wang, Wanyuan},
  journal={arXiv preprint arXiv:2606.19787},
  year={2026},
  url={https://arxiv.org/abs/2606.19787}
}
```

## License

The code in this repository is released under the MIT License. 
The benchmark data and documentation are released under CC BY 4.0.
