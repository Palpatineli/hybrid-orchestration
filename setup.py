#!/usr/bin/env python3
"""Install shared WSL tooling or initialize a private per-project handoff."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tomllib

ROOT = Path(__file__).resolve().parent
SHARED = ROOT / "shared"


def install():
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    targets = {home / name: SHARED / name for name in
               ("parent.config.toml", "local.config.toml", "AGENTS.md")}
    targets[Path.home() / ".local/bin/hybrid"] = SHARED / "hybrid"
    config = home / "config.toml"
    provider = SHARED / "strata.toml"
    if config.exists():
        current = tomllib.loads(config.read_text()).get("model_providers", {}).get("strata", {})
        expected = tomllib.loads(provider.read_text())["model_providers"]["strata"]
        if any(current.get(key) != expected[key] for key in ("base_url", "wire_api")):
            raise SystemExit(f"Merge {provider} into {config} manually, then rerun.")
    else:
        targets[config] = provider
    conflicts = [str(path) for path, src in targets.items() if path.exists()
                 and src.read_bytes().strip() != path.read_bytes().strip()
                 and not (path.name == "AGENTS.md" and src.read_text().strip() in path.read_text())]
    if conflicts:
        raise SystemExit("Review existing files before installing: " + ", ".join(conflicts))
    for path, src in targets.items():
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                out.write(src.read_bytes())
            shutil.copymode(src, path)
        print("Ready", path)


def init(project):
    project = project.resolve()

    def git(*args):
        return subprocess.check_output(["git", "-C", project, *args], text=True).strip()

    if Path(git("rev-parse", "--show-toplevel")).resolve() != project:
        raise SystemExit("Specify the project Git root.")
    dest = project / ".agents"
    if dest.exists() or dest.is_symlink() or git("ls-files", "--", ".agents"):
        raise SystemExit("Existing or tracked .agents detected. Inspect it before proceeding.")
    head = subprocess.run(["git", "-C", project, "rev-parse", "--verify", "--quiet", "HEAD"],
                          capture_output=True, text=True, check=False)
    exclude = Path(git("rev-parse", "--path-format=absolute", "--git-path", "info/exclude"))
    exclude.parent.mkdir(parents=True, exist_ok=True)
    if not exclude.exists() or "/.agents/" not in exclude.read_text().splitlines():
        with exclude.open("a") as stream:
            stream.write("\n/.agents/\n")
    git("check-ignore", "-q", ".agents/STATE.json")
    shutil.copytree(ROOT / "template", dest)
    for folder in ("results", "evidence"):
        (dest / folder).mkdir()
    state = dest / "STATE.json"
    data = json.loads(state.read_text())
    data["base"] = head.stdout.strip() or None
    state.write_text(json.dumps(data, indent=2) + "\n")
    git("init", "-q", "-b", "main", str(dest))
    print("Private handoff ready at", dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("install")
    commands.add_parser("init").add_argument("project", type=Path)
    options = parser.parse_args()
    if options.command == "install":
        install()
    else:
        init(options.project)
