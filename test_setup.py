"""Offline smoke tests for installation and project handoff."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parent


class SetupTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.project = self.home / "sample project"
        self.agents = self.project / ".agents"
        self.env = dict(PATH=os.environ["PATH"], HOME=str(self.home),
                        CODEX_HOME=str(self.home / "config"), GIT_CONFIG_NOSYSTEM="1")
        self.command("git", "init", "-q", self.project)

    def command(self, *args, success=True):
        result = subprocess.run(args, env=self.env, cwd=self.home, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stdout.strip()

    def setup_tool(self, *args, success=True):
        return self.command(sys.executable, ROOT / "setup.py", *args, success=success)

    def test_install_and_preserve_custom_profile(self):
        self.setup_tool("install")
        self.setup_tool("install")
        profile = self.home / "config/local.config.toml"
        self.assertEqual(tomllib.loads(profile.read_text())["model_provider"], "strata")
        profile.write_text('model = "custom"')
        self.setup_tool("install", success=False)
        self.assertEqual(profile.read_text(), 'model = "custom"')

    def test_policy_is_offline_and_parent_only(self):
        self.setup_tool("install")
        policy = (self.home / "config/AGENTS.md").read_text()
        self.assertIn("spawn_agent", policy)
        self.assertIn("hybrid policy", policy)
        self.assertNotIn("reserve-astra", policy)
        details = self.command(self.home / ".local/bin/hybrid", "policy")
        self.assertIn("hybrid reserve-astra ID", details)
        self.assertIn("hybrid task ID --metrics", details)
        self.assertFalse((self.home / ".cache/hybrid-codex").exists())

    def test_autonomous_migration(self):
        self.setup_tool("install")
        self.setup_tool("init", self.project)
        plan = self.agents / "PLAN.json"
        state = self.agents / "STATE.json"
        before = state.read_bytes()
        tasks = [{"id": "custom", "route": "parent", "notes": ["keep"]}]
        old = dict(mode="manual, serial", tasks=tasks, custom=7, astra_max_launches=0)
        plan.write_text(json.dumps(old))
        self.assertIn("Preview only", self.setup_tool("migrate", self.project))
        self.assertEqual(json.loads(plan.read_text()), old)
        self.setup_tool("migrate", self.project, "--apply")
        self.assertEqual(json.loads(plan.read_text()), old | dict(mode="autonomous", astra_model="gpt-6.3-astra"))
        self.assertEqual(state.read_bytes(), before)
        self.assertNotIn("+++", self.setup_tool("migrate", self.project, "--apply"))
        plan.write_text(json.dumps(old))
        policy = self.home / "config/AGENTS.md"
        policy.write_text("## Optional hybrid sessions\nCustom policy")
        self.setup_tool("migrate", self.project, "--apply", success=False)
        self.assertEqual(json.loads(plan.read_text()), old)
        self.assertIn("Custom policy", policy.read_text())

    def test_existing_plan_does_not_opt_in(self):
        self.agents.mkdir()
        plan = self.agents / "PLAN.json"
        plan.write_text('{"tasks":[]}')
        self.setup_tool("init", self.project)
        self.assertEqual(json.loads(plan.read_text()), {"tasks": [], "mode": "manual, serial"})

    def test_astra_reservations(self):
        self.setup_tool("init", self.project)
        plan = self.agents / "PLAN.json"
        data = json.loads(plan.read_text())
        self.assertEqual(data["mode"], "autonomous")
        task = data["tasks"][0]
        self.launcher("reserve-astra", "T001", success=False)
        task.update(route="astra", reasoning_effort="high")
        for overrides in [dict(mode="manual, serial"), dict(astra_max_launches=0),
                          dict(astra_model="gpt-6.2-sol")]:
            plan.write_text(json.dumps(data | overrides))
            self.launcher("reserve-astra", "T001", success=False)
        plan.write_text(json.dumps(data))
        first = json.loads(self.launcher("reserve-astra", "T001").stdout)
        self.assertEqual((first["model"], first["reasoning_effort"], first["slot"]),
                         ("gpt-6.3-astra", "high", 1))
        self.launcher("reserve-astra", "T001", success=False)
        self.launcher("finish-astra", "1", "failed")
        self.launcher("finish-astra", "1", "verified", success=False)
        self.launcher("reserve-astra", "T001")
        self.launcher("finish-astra", "2", "verified")
        self.launcher("reserve-astra", "T001", success=False)
        rows = json.loads((self.agents / "ASTRA.json").read_text())["launches"]
        self.assertEqual([r["status"] for r in rows], ["failed", "verified"])

    def test_private_repo_and_merge(self):
        self.setup_tool("init", self.project)
        git = ("git", "-C", self.agents)
        self.assertEqual(self.command(*git, "rev-parse", "--show-toplevel"), str(self.agents))
        plan = json.loads((self.agents / "PLAN.json").read_text())
        for task in plan["tasks"]:
            self.assertTrue((self.project / task["packet"]).is_file())
        self.command(*git, "add", ".")
        self.command(*git, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-qm", "baseline")
        head = self.command(*git, "rev-parse", "HEAD")
        task = self.agents / "tasks/T001.md"
        task.write_text("Existing assignment")
        state = self.agents / "STATE.json"
        state.write_text('{"active_task":"custom","progress":7}')
        self.assertIn("FIRST STEP", self.setup_tool("init", self.project))
        packet = self.agents / "MERGE-REVIEW.md"
        before = packet.read_bytes()
        self.assertIn(b"tasks/T001.md", before)
        self.setup_tool("init", self.project)
        self.assertEqual(packet.read_bytes(), before)
        self.assertEqual(task.read_text(), "Existing assignment")
        saved = json.loads(state.read_text())
        self.assertEqual((saved["active_task"], saved["progress"]), ("custom", 7))
        self.assertIn("base", saved)
        self.assertEqual(self.command(*git, "rev-parse", "HEAD"), head)
        self.assertEqual(self.command("git", "-C", self.project, "status", "--porcelain"), "")

    def test_tracked_folder(self):
        self.agents.mkdir()
        brief = self.agents / "PROJECT.md"
        brief.write_text("Existing brief")
        self.command("git", "-C", self.project, "add", ".agents")
        self.setup_tool("init", self.project)
        self.assertFalse((self.agents / ".git").exists())
        self.assertEqual(brief.read_text(), "Existing brief")


    def launcher(self, *args, success=True):
        launch = ("import runpy,sys; from pathlib import Path; main=runpy.run_path(sys.argv.pop(1))['main']; "
                  "main.__globals__.update(ensure=lambda target: None, "
                  "runtime_dir=lambda prefix: Path.home()/prefix, status=lambda: 'unloaded'); main()")
        result = subprocess.run([sys.executable, "-c", launch, ROOT / "shared/hybrid", *args],
                                env=self.env, cwd=self.project, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result

    def fake_codex(self):
        self.setup_tool("install")
        stub = self.home / "codex"
        stub.write_text("""#!/usr/bin/env python3
import json, sys
if "--json" not in sys.argv:
    print(json.dumps(sys.argv[1:]))
    sys.exit()
print(json.dumps(dict(type="item.completed", item=dict(type="command_execution"))))
print(json.dumps(dict(type="item.completed", item=dict(type="agent_message", text="synthetic answer"))))
print(json.dumps(dict(type="turn.completed", usage=dict(output_tokens=42))))
""")
        stub.chmod(0o700)
        self.env["PATH"] = str(self.home) + os.pathsep + self.env["PATH"]

    def test_efforts_metrics_and_lock(self):
        import fcntl
        self.setup_tool("init", self.project)
        self.fake_codex()
        self.assertNotIn("-c", json.loads(self.launcher("local", "legacy").stdout))
        for level in ("none", "low", "medium", "high"):
            argv = json.loads(self.launcher("local", "--effort", level, "hello").stdout)
            self.assertIn(f'model_reasoning_effort="{level}"', argv)
            self.assertEqual(argv[:6], ["exec", "--profile", "local", "--sandbox", "read-only", "--ephemeral"])
        self.launcher("local", "--effort", "bad", "hello", success=False)
        result = self.launcher("task", "T001", "--metrics", "--retry-count", "1")
        self.assertEqual(result.stdout.strip(), "synthetic answer")
        record, = (self.agents / "evidence").glob("run-*.json")
        self.assertNotIn("synthetic", record.read_text())
        saved = json.loads(record.read_text())
        self.assertEqual((saved["task"], saved["requested_effort"], saved["retry_count"],
                          saved["output_tokens"], saved["tool_calls"]), ("T001", "low", 1, 42, 1))
        self.assertIsNone(saved["verified"])
        with (self.home / ".cache/hybrid-codex/slot.lock").open() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertIn("GPU slot", self.launcher("task", "T001", success=False).stderr)

    def test_readonly_home_shares_gpu_lock(self):
        import errno
        import runpy
        from unittest.mock import patch

        helper = runpy.run_path(str(ROOT / "shared/hybrid"))
        with patch.dict(helper["gpu_slot"].__wrapped__.__globals__,
                        runtime_dir=lambda prefix: self.home / prefix):
            first = self.home / "first"
            second = self.home / "second"
            original_open = os.open

            def readonly(path, flags, mode=0o777):
                if path == first / ".cache/hybrid-codex/slot.lock" and flags & os.O_CREAT:
                    raise OSError(errno.EROFS, "read-only fixture")
                return original_open(path, flags, mode)

            with patch("os.open", side_effect=readonly), patch("sys.stderr"):
                with patch.object(Path, "home", return_value=first), helper["gpu_slot"]() as fds:
                    self.assertEqual(len(fds), 1)
                    with patch.object(Path, "home", return_value=second):
                        with self.assertRaisesRegex(RuntimeError, "holds the GPU slot"):
                            with helper["gpu_slot"]():
                                self.fail("Second launcher acquired the shared lock")
                legacy = first / ".cache/hybrid-codex/slot.lock"
                os.close(original_open(legacy, os.O_CREAT | os.O_WRONLY, 0o600))
                with patch.object(Path, "home", return_value=first), helper["gpu_slot"]() as fds:
                    self.assertEqual(len(fds), 2)

    def test_doctor_reports_masked_socket_and_checks_strata(self):
        self.fake_codex()
        socket_dir = self.home / "codex-daemon"
        socket_dir.mkdir(mode=0)
        result = self.launcher("doctor", success=False)
        self.assertIn("outer sandbox may be masking it", result.stderr)
        self.assertIn("Strata:", result.stderr + result.stdout)
        self.assertEqual(socket_dir.stat().st_mode & 0o777, 0)
        self.assertIn("outer sandbox", self.launcher("local", "fixture", success=False).stderr)

    def test_task_validation(self):
        self.setup_tool("init", self.project)
        self.fake_codex()
        plan = self.agents / "PLAN.json"
        task = json.loads(plan.read_text())["tasks"][0]
        self.launcher("task", "T002", success=False)
        self.launcher("task", "../T001", success=False)
        for change in (dict(allowed_writes=["."]), dict(reasoning_effort="bad"),
                       dict(depends_on=["T002"]), dict(packet=".agents/tasks/../PROJECT.md"),
                       dict(packet=".agents/tasks/missing.md")):
            plan.write_text(json.dumps(dict(tasks=[task | change])))
            self.launcher("task", "T001", success=False)
        plan.write_text(json.dumps(dict(tasks=[task, task])))
        self.launcher("task", "T001", success=False)
        del task["reasoning_effort"]
        plan.write_text(json.dumps(dict(tasks=[task])))
        self.assertNotIn("-c", json.loads(self.launcher("task", "T001").stdout))
        packet = self.project / task["packet"]
        packet.unlink()
        packet.symlink_to(self.agents / "PROJECT.md")
        self.launcher("task", "T001", success=False)

    def test_direct_control_and_matrix(self):
        import benchmark
        import contextlib
        import io
        import runpy
        from unittest.mock import patch

        helper = runpy.run_path(str(ROOT / "shared/hybrid"))
        response = dict(model=helper["model"], status="completed", usage={},
                        output=[dict(type="message", content=[dict(type="output_text", text="379")])])
        output = io.StringIO()
        with patch.object(helper["client"], "open", return_value=io.StringIO(json.dumps(response))) as request:
            with contextlib.redirect_stdout(output):
                helper["probe"]("medium")
            self.assertEqual(json.loads(request.call_args.args[0].data)["reasoning"]["effort"], "medium")
            self.assertTrue(json.loads(output.getvalue())["verified"])

        def synthetic(folder, case, level):
            self.assertTrue((folder / ".git").is_dir())
            return dict(case=case, requested_effort=level, tool_calls=1, elapsed_seconds=1, verified=True)

        for flags, count in [([], 26), (["--case", "direct"], 8)]:
            path = self.home / f"{count}.jsonl"
            with patch.object(benchmark, "trial", synthetic), contextlib.redirect_stdout(output):
                with patch.object(sys, "argv", ["benchmark", "run", str(path), "--repeat", "2", *flags]):
                    benchmark.main()
                    with self.assertRaises(FileExistsError):
                        benchmark.main()
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual(len(rows), count)
            self.assertNotEqual(rows[0]["requested_effort"], rows[count // 2]["requested_effort"])

    def test_benchmark_scoring(self):
        import benchmark
        from unittest.mock import patch

        def fake(command, cwd, **kwargs):
            record = dict(tool_calls=1, requested_effort="low", elapsed_seconds=2)
            (cwd / ".agents/evidence/run-test.json").write_text(json.dumps(record))
            token = (cwd / "probe.txt").read_text().strip()
            return subprocess.CompletedProcess(command, 0, "Strata loaded\n" + token + " 10")

        (self.agents / "evidence").mkdir(parents=True)
        with patch.object(benchmark.subprocess, "run", fake):
            self.assertTrue(benchmark.trial(self.project, "trace", "low")["verified"])
            self.assertFalse(benchmark.trial(self.project, "defect", "low")["verified"])
        report = self.home / "samples.jsonl"
        report.write_text(json.dumps(dict(case="trace", tool_calls=1, requested_effort="low",
                                          elapsed_seconds=2, verified=True)) + "\n")
        self.assertIn("trace low 1/1", self.command(sys.executable, ROOT / "benchmark.py", "summary", report))


if __name__ == "__main__":
    unittest.main()
