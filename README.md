# Hybrid orchestration for Codex on WSL2

Use a local Qwen worker for a bounded read-only audit and a Sol parent for decisions, implementation and verification. You launch each role explicitly. The parent can use the same accepted plan across sessions. All commands below run in WSL Bash.

## 1. Start here on the already configured computer

Start Strata in Windows with the saved 32K Qwen preset. Open WSL and run the following from this toolkit checkout. Keep this shell open so the toolkit path stays available.

```bash
TOOLKIT="$(pwd -P)"
command -v hybrid
hybrid status
codex --version
```

A status of loaded or unloaded means the local endpoint recognized the configured model. If a command is missing or you're on another computer, complete the machine setup below first.

## 2. Initialize another project once

Change the path below to the target Git checkout. Start from its root. For a new project without Git, run `git init` there first.

```bash
cd /path/to/your/project
git status --short
python3 "$TOOLKIT/setup.py" init "$PWD"
git status --short
git -C .agents status --short
```

### First step after merging an existing folder

Run the cleanup command printed by the initializer **before starting any project task**. If you already have a parent session, paste this prompt there instead.

> Edit only the handoff in .agents. Compare MERGE-REVIEW.md if present. Deduplicate and compress the agent files. Preserve project-specific constraints, decision history, active work, task IDs, progress and evidence references. Reconcile template tasks with existing plans. Validate JSON, dependencies and packet paths. Flag ambiguous conflicts, show the changes and stop.

Review the diff and untracked files, including the active task and next action. Remove the generated .agents/MERGE-REVIEW.md after accepting the cleanup and before committing. Resume an existing plan at its actual active task. Steps 3 and 4 below illustrate a fresh project.

The initializer performs a mechanical merge. Differing Markdown and JSON templates are collected in MERGE-REVIEW.md so both versions are available without inserting competing instructions into live task files. No AI runs automatically.

- Missing directories and template files are created. Existing nonempty Markdown and task packets win, including custom T001 and T002. Check the actual active task before following the example below.
- STATE.json and PLAN.json receive missing top-level keys. Existing values, task lists, progress, custom keys and baseline take priority. The initial baseline defaults to HEAD. Invalid JSON and non-object formats are reported and preserved.
- Missing results and evidence exclusions are appended to the handoff .gitignore. Existing files already tracked by Git stay tracked.
- For a private folder, the initializer adds a local Git exclusion and creates a separate repository only if needed. Existing nested Git history is preserved. If the project already tracks .agents, additions are visible to the project repository. In that case skip the separate handoff commit instructions and review privacy before staging any files.
- Use real directories for .agents, tasks, results and evidence. The initializer skips conflicting file paths and symlinked files. The Git exclusion applies only to Git. Check packaging and sync rules separately.

Fill in .agents/PROJECT.md with the goal and constraints you know, or ask the parent to fill it during T002. Keep private data, raw logs and secrets out of handoff files.

## 3. Run the first local audit

Stop other GPU workloads before loading Qwen. Use the project root.

```bash
mkdir -p .agents/results .agents/evidence
report=".agents/results/T001-$(date +%Y%m%d-%H%M%S).md"
hybrid task T001 --metrics > "$report" && cat "$report"
```

Check that the command succeeded, the CLI selected the local Strata provider and the report cites real files. The helper writes a load status line before the final answer. Treat a partial report from a failed command as incomplete. Stop on a routing mismatch. No automatic fallback is configured by this toolkit.

## 4. Start the parent and give it the goal

```bash
codex --profile parent
```

Check /status for gpt-6.2-sol with low reasoning effort. Paste the following, replacing the bracketed goal.

> My goal is [describe the work]. Read .agents/STATE.json, .agents/PLAN.json and the latest successful T001 report in .agents/results. Check its claims against source. Complete .agents/tasks/T002.md and prepare the first implementation task. Follow the project rules and keep orchestration artifacts private.

Review the plan. Tell the parent to implement the agreed task when ready. For subsequent local audits, copy .agents/tasks/TEMPLATE.md to a new task ID, add the assignment and dependencies to PLAN.json, and repeat step 3 with that ID and a fresh output filename. The parent records decisions, evidence, blockers and the next task. Workers never delegate. Use separate worktrees for parallel writers and initialize a private handoff in each as needed.

### Assign local reasoning effort

The parent chooses the lowest effort likely to meet the evidence requirements when planning each task. The operator launches one assignment at a time. The helper never chooses a provider, retries or changes the plan on the worker's behalf.

| PLAN.json reasoning_effort | Good starting point |
|---|---|
| `none` | Exact extraction after confirming reliable tool use |
| `low` | Orientation, summaries and simple inspection |
| `medium` | Multi-file tracing, test analysis and consistency checks |
| `high` | Subtle defects, concurrency and conflicting explanations |

These are [Strata Responses API](https://github.com/InnateC/Strata-Qwen/blob/main/docs/DETAILS.md) values. [Qwen4 native labels](https://huggingface.co/Qwen/Qwen4-35B-A3B) differ. Effort guides reasoning without imposing a token limit. The local profile and context budget stay the same.

```bash
hybrid local 'Summarize the README.'
hybrid local --effort low 'List documented build prerequisites.'
hybrid task T003 --metrics
```

Run from the initialized project root. A planned task needs a unique ID (letters, digits, underscores and hyphens, starting with a letter or digit, up to 64 characters), route `local`, explicit `allowed_writes: []` and a regular Markdown packet such as `.agents/tasks/T003.md`. Use simple filenames directly under tasks. Record prerequisite IDs as strings in STATE.json completed after parent verification. The operator chooses the ID explicitly. The helper checks dependencies but does not change active_task. A missing effort inherits the previous configuration. An invalid value stops before loading. For ad hoc prompts beginning with a dash, use `hybrid local -- '...'`.

Review the cited evidence. Fix missing inputs, oversized scope or tool failures first. If reasoning was insufficient, record why, raise the plan effort one step and launch manually with `hybrid task T003 --metrics --retry-count 1`. Stop after two materially different failed attempts and return evidence to the parent. No automatic escalation occurs.

With `--metrics`, the launcher consumes Codex JSON events, prints the final answer after the load line and sends the record path to stderr. Each .agents/evidence/run-*.json contains the task ID, requested effort (null means inherited), elapsed seconds excluding model load, exit code, operator-supplied retry count, observed command and MCP calls, and available token counts. No prompts, answers or reasoning traces are stored in metrics. Interrupted runs may lack a record. After checking the answer, set verified from null to true or false in that record. Keep evidence ignored and review existing tracking rules.

## 5. Save and resume

Review and commit private handoff changes independently. The private repository ignores results and evidence. Save a sanitized summary in STATE.json before switching machines.

```bash
git -C .agents status --short
git -C .agents add .gitignore PROJECT.md STATE.json PLAN.json DECISIONS.md tasks
git -C .agents diff --cached
git -C .agents commit -m "Record project handoff"
```

On a later day open WSL in the target project. Start a fresh parent with this command.

```bash
codex --profile parent 'Read .agents/STATE.json, .agents/PLAN.json and the active task. Check the current Git baseline and resume from the recorded next step.'
```

A second clone needs its own local exclusion and a copy or clone of the private handoff. Back up that repository privately. This toolkit contains blank templates only.

## GPU sharing

```bash
hybrid status
hybrid unload
hybrid load
```

For manual GPU sessions, unload first and leave Strata unloaded until finished. For a foreground GPU command use `hybrid gpu COMMAND ARGUMENTS`. For example, `hybrid gpu /usr/bin/true` exercises the unload gate. The helper refuses a busy request or unconfirmed state. The next local audit loads Qwen again. The lock covers only cooperating commands on this WSL account, for the lifetime of the foreground command. A browser or direct API client can bypass it. A command that submits a background job releases the lock before that job finishes.

## Machine setup for a fresh installation

1. Install Git, Python 3.11 or newer and Codex CLI in WSL. Sign in for cloud access. Run `codex exec --help` and check that --profile layers a NAME.config.toml file over the base config. This layout was checked with CLI 0.177.4.
2. Install Strata on Windows and start the model on loopback port 8080. The supplied profile expects qwen4-35b-a3b-ud-q4_k_xl and a 32768-token context. From WSL run `curl -fsS http://127.0.0.1:8080/v1/models`. Check the ID, context and single-model status. Keep the server private. The helper expects the Strata models, load and unload endpoints and unauthenticated loopback access.
3. Inspect shared/. If using different settings, align the URL in strata.toml and hybrid, model ID in hybrid and local.config.toml, and context settings in local.config.toml. Check cloud model availability in the CLI picker. Back up existing instructions and configuration before any manual merges.
4. From the toolkit root run the installer below. It creates missing files and refuses conflicting ones. If config.toml already exists, merge the provider table from shared/strata.toml into it once. Append shared/AGENTS.md to any existing global policy once. For conflicting profiles or helper, review the differences and resolve them manually. Rerun after resolving conflicts.

```bash
export PATH="$HOME/.local/bin:$PATH"
python3 setup.py install
hybrid status
```

The installer copies shared/hybrid to ~/.local/bin and the profiles and conditional AGENTS.md to CODEX_HOME (default ~/.codex). Persist the PATH addition in your shell startup file if needed. Updating this checkout does not automatically update installed copies.

5. Verify local tool calling with disposable data before sending any project context. Check that the model used a shell tool and returned the same random bytes shown by cat. If this fails, verify Strata supports streamed Responses API tool calls. Check for inherited integrations and avoid sending sensitive data during troubleshooting.

```bash
(
  set -e
  cd "$(mktemp -d)"
  git init -q
  head -c 12 /dev/urandom | od -An -tx1 > probe.txt
  hybrid local 'Read probe.txt using a shell tool and return its exact contents.'
  cat probe.txt
)
```

6. Return to step 1. Model weights, vendor runtimes, credentials and cloud subscriptions are external prerequisites.

## Benchmarking and upgrades

For existing installations compare shared/hybrid with ~/.local/bin/hybrid, back up and update the installed executable, then merge the local reasoning section from shared/AGENTS.md into the Codex home policy. Rerun setup.py install to check conflicts. No profile changes are needed. Existing task lists are preserved. Add effort fields during planning and review old packet names and completed IDs before using hybrid task. The original hybrid local command remains available.

From the toolkit checkout run `python3 -B probe_effort.py` with Codex installed. It uses a temporary home, the repository profiles and a loopback mock to check that Codex forwards all four effort values and returns a final answer. It skips Strata and the GPU gate. Repeat after CLI upgrades because the configuration override flag is deprecated.

For live checks use an idle GPU, the installed local profile and the intended Strata preset. Check the provider and the random-file test above first. The benchmark runs shared/hybrid from this checkout and creates a disposable Git repository per trial. Each trial holds the normal lock independently. The model stays loaded. Run these commands from an initialized project with TOOLKIT set as in step 1. Choose fresh output names.

```bash
python3 -B "$TOOLKIT/benchmark.py" run .agents/evidence/direct.jsonl --case direct
python3 -B "$TOOLKIT/benchmark.py" run .agents/evidence/tools.jsonl --case extract --effort none --effort low --effort medium --effort high
python3 -B "$TOOLKIT/benchmark.py" run .agents/evidence/suite.jsonl --repeat 3
python3 -B "$TOOLKIT/benchmark.py" summary .agents/evidence/suite.jsonl
python3 -B "$TOOLKIT/benchmark.py" summary .agents/evidence/run-*.json
```

The direct control sends a small arithmetic request to Strata without Codex and records available reasoning-token counts. It requires non-streaming Responses support. Success establishes request acceptance and answer correctness. Confirm the effective template setting separately in your Strata build. Easy questions can elicit identical behavior at different levels.

The standard suite runs 13 Codex trials per repetition. Extraction uses none and low, orientation uses none through medium, trace and defect use low through high, and conflict uses medium and high. Repeat --case or --effort to select subsets or override the matrix. Order rotates across repeats. Each answer must include a fresh random token read from disk, match the expected answer exactly and have a recorded tool call. A formatting error counts as a failure. A helper failure stops the suite and preserves finished rows. Inspect failures before interpreting timings.

Summary works offline. Compare pass rates first, then median elapsed seconds, aggregate seconds per verified pass (including failed attempts) and mean tool calls. Unreviewed rows suppress seconds per pass. Compare runs on the same machine and preset. Token counts, when reported, remain in the raw metrics. Use repeated results and reviewed project outcomes to adjust future assignments. The benchmark never edits routing policy. Unload with hybrid unload when finished if needed.

## Maintaining this toolkit

Start with [AGENTS.md](AGENTS.md) for the design decisions, file ownership and handoff checklist. Run `python3 -B test_setup.py` for offline installation and merge checks in disposable directories.
