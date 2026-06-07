# Hidden Evaluation Directory

Each subdirectory under `evals/` contains benchmark-owner files for one public
environment under `agent_envs/`.

Recommended blind-run pattern:

1. Mount only `agent_envs/<env_name>` into the agent workspace.
2. Let the agent produce the required files under `submissions/`.
3. Run the matching evaluator from `evals/<env_name>/scripts/` outside the
   agent sandbox.

All benchmark tasks require agents to build and solve their optimization model
with `PySCIPOpt` using `SCIP relative gap = 0.0005`; pure-Python enumeration or
heuristic-only solving is not considered compliant with the modeling benchmark.

