# Maintaining the hybrid orchestration toolkit

Read README.md for the operator workflow. Check git status, the diff and untracked files before editing. This repository distributes a reusable WSL toolkit. Use generic fixtures and keep downstream project names, paths, state, credentials, logs and model artifacts out of this repository.

## Design and ownership

- The operator starts a bounded read-only local worker. The cloud parent checks evidence, owns edits and records progress. Routing stays explicit to control quota. Keep setup deterministic and offline. A merge prints a cleanup prompt. The parent resolves meaning and the operator reviews the diff before continuing.
- This root AGENTS.md guides toolkit maintenance. shared/AGENTS.md is the policy copied into the user's Codex home. template/ holds starter files for each project's private .agents directory. An initialized project's files belong to that project. Avoid running init on this toolkit during maintenance.
- setup.py install copies machine files. Preserve existing user configuration on conflicts. Keep profile names, model IDs, context budgets and URLs consistent across shared/, the helper and README. Check the installed CLI help before changing profile syntax.
- setup.py init owns the mechanical merge. Preserve existing task IDs, lists, progress, custom files, nested Git history and project ownership. cleanup.md supplies the review packet header. Keep its instructions aligned with the printed prompt and README. The packet contains incoming templates. It is temporary and cannot serve as a backup of earlier project files.
- shared/hybrid coordinates foreground processes using a per-user lock and the Strata loopback API. Refuse GPU work on uncertain state. Keep external clients and background jobs in mind when interpreting the lock.

## Verification and handoff

Run `python3 -B test_setup.py` and `git diff --check` from the toolkit root. The offline tests use disposable homes and Git repositories. For changes to routing or GPU control, use the README's random-file tool probe and load/unload checks on an idle machine. Record which checks actually ran and any unavailable services. A successful models listing alone establishes only discovery.

Update README.md when operator steps change. Mention any migration needed for existing installations, since copies are independent. Before handoff, include new files in the change set and report outstanding risks and the next action. No external project checkout or earlier conversation is needed.
