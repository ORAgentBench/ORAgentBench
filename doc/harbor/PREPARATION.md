# Preparation For Harbor-Based ORAgentBench Runs

Before using Harbor as the public benchmark runner, prepare these pieces.

1. Install Harbor.

   ```bash
   uv tool install harbor
   # or
   pip install harbor
   ```

2. Prepare Docker.

   Harbor runs tasks inside container environments. Install Docker Desktop or a compatible Docker daemon, then verify:

   ```bash
   docker info
   ```

3. Prepare PySCIPOpt inside the container path.

   The local OR conda environment at `/opt/miniconda3/envs/or/bin/python` is
   still the default for the current local harness and should have `pyscipopt`
   available. Harbor containers are separate, so each task Dockerfile should
   install or inherit `pyscipopt` directly and does not require a SCIP license.

4. Edit Harbor tasks directly.

   The runnable task package under `harbor_tasks/<task>` is now the editable
   benchmark package. Make public prompt/data changes in
   `environment/app/`, verifier changes in `tests/`, reference-solver changes
   in `solution/`, and multi-step event changes in `steps/`.

5. Refresh the source mirror after benchmark edits.

   ```bash
   cd ORAgentBench
   bash scripts/sync_harbor_sources.sh --tasks IndustryOR_12
   ```

6. Sanity-check one task before bulk runs.

   ```bash
   harbor run -p harbor_tasks/IndustryOR_12 -a claude-code -m "<model>"
   ```

7. Keep the benchmark boundary clean.

   Public task data belongs in `harbor_tasks/<task>/environment/app`. Hidden
   checks and reference solvers belong in `harbor_tasks/<task>/tests` and
   `harbor_tasks/<task>/solution`. The `source/` tree is a mirror copy, not the
   place to author new task changes.
