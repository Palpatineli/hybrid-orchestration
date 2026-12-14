## Optional hybrid sessions

Apply only with both .agents/PLAN.json and .agents/STATE.json. Keep orchestration private, decisions in project records and existing edits intact. Exclude secrets, clinical records and private model data from prompts and reports.

Workers read only their assignment and required inputs. No writes, delegation, retries or hybrid commands.

Sol parent reads plan, state and current packet. When mode is "autonomous", these instructions explicitly request proactive delegation to local Qwen4 and native Astra (spawn_agent with astra_model and task effort). Before dispatch read `hybrid policy` once per session. If unavailable, stop dispatch. Other modes remain manual. No launches during setup, merge review, policy inspection or pauses. Never silently change providers.

Use `hybrid gpu COMMAND ARGUMENTS` for GPU tests. For interactive tests keep Strata unloaded via `hybrid unload`. Stop if busy, uncertain or inferring locally.
