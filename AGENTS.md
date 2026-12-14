# Maintaining the hybrid orchestration toolkit

Read relevant README sections. Check Git status, diff and untracked files before edits. Use generic fixtures only. Exclude downstream identities, paths, state, credentials, logs and model artifacts. Never initialize this toolkit as a downstream project.

- Keep shared/AGENTS.md (installed globally) short. Sol reads dispatch details via hybrid policy. In autonomous mode Sol launches read-only Qwen4 and budgeted Astra workers, verifies evidence, edits and records progress. Preserve manual mode until explicit migration.
- Keep setup deterministic and offline. Protect user configuration on install conflicts. Align profiles, IDs, context budgets and URLs across shared/, helper and README. Check installed CLI help before profile syntax changes.
- template/ seeds private project handoffs. Preserve existing task IDs, lists, progress, custom files, nested Git history and ownership during init. Keep cleanup.md, printed merge prompt and README aligned. Incoming templates are temporary references, not backups. Parent reconciles meaning. Operator reviews before continuing.
- shared/hybrid serializes foreground GPU use via per-user lock and Strata loopback. Refuse uncertain state. Account for external clients and background jobs.

Run python3 -B test_setup.py and git diff --check. For routing or GPU changes use README's random-file and load/unload checks on idle hardware. Model discovery alone is insufficient. Document operator changes and migration for independent installed copies. Include new files and report checks, unavailable services, risks and next action.
