#!/usr/bin/env python3
"""Install shared WSL tooling or initialize a private per-project handoff."""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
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


# Exact releases only. Never overwrite a locally modified helper or policy block.
OLD_HELPERS = {
    "1624fdfb2309e42d87f6d8232dfea0b475e2741b6b287fa0d02e0d053a91311d",
    "527f63ba362f5ac8c17622113e1a4f01455f153e395426352c9a49b5337b2165",
    "619829f672d0e476cd40577449ef7b96c32e9b7a9c8ecb7244982dc8e6d3e6e5",
    "30b2034f94594ee49e3f0b7e17433c657d978d32b7b6174c0afc0b9f622e9f07",
}
OLD_POLICIES = {
    3900: "47a0c906835b495051f5349bac1df702b2aaf844cea1bea911a689b881c900f9",
    2190: "3f5e522e8a9615668d2bc9c70a60138dc3f7c94e85cf1ee142d48c19629a483f",
    1204: "38fa2b2d0cd70097ed4f103ba286a5bfa47ddf05094199d3c0a56df56c7b318a",
}


def upgrade_policy(text):
    new = (SHARED / "AGENTS.md").read_text().rstrip()
    heading = "## Optional hybrid sessions"
    if text.count(heading) != 1:
        raise SystemExit("Missing or duplicate hybrid policy. Merge shared/AGENTS.md manually.")
    start = text.index(heading)
    if text.startswith(new, start):
        return text
    for size, digest in OLD_POLICIES.items():
        old = text[start:start + size - 1]
        if hashlib.sha256((old + "\n").encode()).hexdigest() == digest:
            rest = text[start + len(old):]
            if rest.lstrip().startswith("### Local reasoning effort"):
                break
            return text[:start] + new + rest
    raise SystemExit("Customized hybrid policy. Merge shared/AGENTS.md manually.")


def migrate(project, apply):
    project = project.resolve()
    folder = project / ".agents"
    if project == ROOT or folder.is_symlink() or not folder.is_dir():
        raise SystemExit("Specify an initialized downstream project.")
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    policy = home / "AGENTS.md"
    helper = Path.home() / ".local/bin/hybrid"
    plan = folder / "PLAN.json"
    state = folder / "STATE.json"
    for path in (policy, helper, plan, state):
        if path.is_symlink() or not path.is_file():
            raise SystemExit(f"Expected an existing regular file at {path}. Review manually.")
    if not os.access(helper, os.X_OK):
        raise SystemExit("Installed hybrid is not executable.")
    if (folder / "MERGE-REVIEW.md").exists():
        raise SystemExit("Finish merge review before migration.")
    current = json.loads(plan.read_text())
    if (not isinstance(current, dict) or not isinstance(current.get("tasks"), list)
            or not isinstance(json.loads(state.read_text()), dict)
            or current.get("mode") not in (None, "manual", "manual, serial", "autonomous")):
        raise SystemExit("Custom plan or state format. Review manually.")
    defaults = json.loads((ROOT / "template/PLAN.json").read_text())
    updated = dict(current, mode="autonomous")
    for key in ("astra_model", "astra_max_launches"):
        updated.setdefault(key, defaults[key])
    new_helper = (SHARED / "hybrid").read_text()
    if helper.read_text() != new_helper and hashlib.sha256(helper.read_bytes()).hexdigest() not in OLD_HELPERS:
        raise SystemExit("Customized helper. Merge shared/hybrid manually.")
    changes = {policy: upgrade_policy(policy.read_text()), helper: new_helper}
    if current != updated:
        changes[plan] = json.dumps(updated, indent=2, ensure_ascii=False) + "\n"
    for target, content in changes.items():
        before = target.read_text()
        if before == content:
            continue
        print("".join(difflib.unified_diff(before.splitlines(True), content.splitlines(True),
                                           str(target), str(target) + " (updated)", n=0)))
        if apply:
            with tempfile.NamedTemporaryFile(dir=target.parent, mode="w", delete=False) as stream:
                pending = Path(stream.name)
                stream.write(content)
            try:
                shutil.copymode(target, pending)
                pending.replace(target)
            finally:
                pending.unlink(missing_ok=True)
    print("Migration complete." if apply else "Preview only. Repeat with --apply to update.")


def init(project):
    project = project.resolve()

    def git(*args):
        return subprocess.check_output(["git", "-C", project, *args], text=True).strip()

    if Path(git("rev-parse", "--show-toplevel")).resolve() != project:
        raise SystemExit("Specify the project Git root.")
    dest = project / ".agents"
    template = ROOT / "template"
    directories = [dest, dest / "tasks", dest / "results", dest / "evidence"]
    for folder in directories:
        if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            raise SystemExit(f"Expected a real directory at {folder}")
    tracked = bool(git("ls-files", "--", ".agents"))
    if tracked:
        print("Project tracks .agents. Preserving project Git ownership. Review additions before committing.")
    elif (dest / ".git").is_symlink():
        raise SystemExit("Refusing a symlinked .agents/.git")
    head = subprocess.run(["git", "-C", project, "rev-parse", "--verify", "--quiet", "HEAD"],
                          capture_output=True, text=True, check=False)
    merging = dest.is_dir() and any(dest.iterdir())
    incoming = []
    changes = {}
    for src in sorted(template.rglob("*")):
        if not src.is_file():
            continue
        target = dest / src.relative_to(template)
        if target.is_symlink() or (target.exists() and not target.is_file()):
            print("Skipped conflicting path", target)
            continue
        content = src.read_text()
        if target.exists() and src.suffix in {".md", ".json"} and target.stat().st_size:
            if target.read_bytes() != src.read_bytes():
                incoming.append(f"## {src.relative_to(template)}\n\n````{src.suffix[1:]}\n{content}\n````")
        if src.suffix == ".json":
            defaults = json.loads(content)
            if merging and src.name == "PLAN.json":
                # Init never opts an existing handoff into delegation.
                defaults = dict(mode="manual, serial", tasks=defaults["tasks"])
            if src.name == "STATE.json":
                defaults["base"] = head.stdout.strip() or None
            if target.exists():
                try:
                    existing = json.loads(target.read_text() or "{}")
                except (ValueError, UnicodeError):
                    print("Kept unreadable JSON, review manually:", target)
                    continue
                if not isinstance(existing, dict):
                    print("Kept custom JSON format:", target)
                    continue
                if defaults.keys() <= existing.keys():
                    continue
                defaults.update(existing)
            content = json.dumps(defaults, indent=2, ensure_ascii=False) + "\n"
        elif src.name == ".gitignore" and target.exists():
            previous = target.read_text()
            missing = [line for line in content.splitlines() if line not in previous.splitlines()]
            if not missing:
                continue
            content = previous + ("" if previous.endswith("\n") else "\n") + "\n".join(missing) + "\n"
        elif target.exists() and target.stat().st_size:
            print("Kept", target)
            continue
        changes[target] = content

    if incoming:
        review = dest / "MERGE-REVIEW.md"
        packet = (ROOT / "cleanup.md").read_text() + "\n" + "\n\n".join(incoming) + "\n"
        if review.is_symlink() or (review.exists() and not review.is_file()):
            raise SystemExit(f"Conflicting review path: {review}")
        if review.exists() and review.read_text() != packet:
            raise SystemExit("Existing MERGE-REVIEW.md differs. Resolve it before rerunning init.")
        if not review.exists():
            changes[review] = packet

    if not tracked:
        exclude = Path(git("rev-parse", "--path-format=absolute", "--git-path", "info/exclude"))
        exclude.parent.mkdir(parents=True, exist_ok=True)
        if not exclude.exists() or "/.agents/" not in exclude.read_text().splitlines():
            with exclude.open("a") as stream:
                stream.write("\n/.agents/\n")
        git("check-ignore", "-q", ".agents/STATE.json")
    for folder in directories:
        folder.mkdir(exist_ok=True)
    if not tracked and not (dest / ".git").exists():
        git("init", "-q", "-b", "main", str(dest))
    for target, content in changes.items():
        if target.exists():
            with tempfile.NamedTemporaryFile(dir=target.parent, mode="w", delete=False) as stream:
                pending = Path(stream.name)
                stream.write(content)
            try:
                shutil.copymode(target, pending)
                pending.replace(target)
            finally:
                pending.unlink(missing_ok=True)
            print("Merged", target)
        else:
            with target.open("x") as stream:
                stream.write(content)
            print("Created", target)
    print("Handoff ready at", dest)
    if merging:
        print("FIRST STEP after merging: run this from the project root before any task:")
        print("codex --profile parent 'Clean up .agents only. Compare MERGE-REVIEW.md if present. "
              "Deduplicate and condense instructions. Preserve project decisions, history, constraints, "
              "task IDs, progress and evidence references. Reconcile template tasks with existing tasks. "
              "Validate JSON, dependencies and packet paths. Flag conflicts. Show the diff and stop.'")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("install")
    commands.add_parser("init").add_argument("project", type=Path)
    migration = commands.add_parser("migrate")
    migration.add_argument("project", type=Path)
    migration.add_argument("--apply", action="store_true")
    options = parser.parse_args()
    if options.command == "install":
        install()
    elif options.command == "migrate":
        migrate(options.project, options.apply)
    else:
        init(options.project)
