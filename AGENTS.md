# ORAgentBench Instructions

- Author benchmark tasks directly in `harbor_tasks/<task>`.
- Treat `harbor_tasks/<task>/environment/app` as the public task packet.
- Treat `harbor_tasks/<task>/tests` as the hidden verifier layer.
- Treat `harbor_tasks/<task>/solution` as the bundled reference/oracle layer.
- For multi-step tasks, edit staged workdirs and tests directly under
  `harbor_tasks/<task>/steps`.
- After Harbor edits, refresh the source mirror with
  `bash scripts/sync_harbor_sources.sh --tasks <task>`.
- Keep `source/agent_envs/<task>` and `source/evals/<task>` as mirror copies
  for archival review and legacy helper scripts, not as the normal authoring
  source of truth.
- Use `scripts/export_harbor_tasks.sh` only for legacy source-first tasks or
  controlled migration work, because it rewrites Harbor packages from `source`.
- Do not expose hidden evaluator logic, reference objectives, solved
  submissions, or provenance-only `data/source` material inside
  `harbor_tasks/<task>/environment/app`.
