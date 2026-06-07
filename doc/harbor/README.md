# Harbor Layer

This folder documents the Harbor-facing layer for ORAgentBench.

Harbor expects each task to bundle an instruction, task metadata, an execution environment, optional oracle solution, and verifier tests. ORAgentBench now treats the runnable Harbor task as the editable benchmark package:

- public agent view: `harbor_tasks/<task>/environment/app`
- hidden verifier: `harbor_tasks/<task>/tests`
- reference/oracle files: `harbor_tasks/<task>/solution`
- multi-step assets, when present: `harbor_tasks/<task>/steps`

The `source/` tree is retained as a mirror for archival source copies, diff review, and legacy helper scripts:

- public mirror: `source/agent_envs/<task>`
- hidden/eval mirror: `source/evals/<task>`

After editing a Harbor task directly, refresh the source mirror with:

```bash
cd ORAgentBench
bash scripts/sync_harbor_sources.sh --tasks <task>
```

`scripts/export_harbor_tasks.sh` is kept only as a legacy compatibility path for older source-first tasks. Do not use it as the normal authoring flow for new ORAgentBench work.
