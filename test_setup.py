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


if __name__ == "__main__":
    unittest.main()
