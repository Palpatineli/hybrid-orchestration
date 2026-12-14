"""Run explicit local comparisons, or summarize saved metrics without inference."""
import argparse
import json
from pathlib import Path
import secrets
import statistics
import subprocess
import tempfile

HELPER = Path(__file__).resolve().parent / "shared/hybrid"
LEVELS = ("none", "low", "medium", "high")
CASES = {
    "extract": (LEVELS[:2], {}, "", ""),
    "orientation": (LEVELS[:3], {
        "README.md": "Build with make. The verify target checks the project.\n",
        "Makefile": "verify:\n\tpython3 checks.py\n",
        "checks.py": "assert 2 + 2 == 4\n",
    }, "Which script does the documented verification target run? Return its filename.", "checks.py"),
    "trace": (LEVELS[1:], {
        "main.py": "from policy import count\nprint(count(7))\n",
        "policy.py": "from settings import limit\ndef count(n): return min(limit, n * 2) - 1\n",
        "settings.py": "limit = 11\n",
    }, "What integer would main.py print?", "10"),
    "defect": (LEVELS[1:], {
        "queue.py": "def drain(xs):\n    for x in xs:\n        if x % 2 == 0:\n            xs.remove(x)\n    return xs\n",
    }, "Which even integers remain after drain([2,4,6,8,9,10])? Return comma-separated digits without spaces.", "4,8"),
    "conflict": (LEVELS[2:], {
        "README.md": "The default port is 8000. Production usually uses 9000.\n",
        "deploy.json": '{"PORT":"0","DEFAULT":"9000"}\n',
        "app.py": 'def port(env): return int(env.get("PORT", "8000")) or int(env["DEFAULT"]) + 1\n',
    }, "What integer does app.port return with deploy.json as env?", "9001"),
}


def trial(folder, case, level):
    if case == "direct":
        result = subprocess.check_output([HELPER, "probe", level], cwd=folder, text=True)
        return json.loads(result.removeprefix("Strata loaded\n"))
    _, files, question, expected = CASES[case]
    token = secrets.token_hex(12)
    for name, content in {**files, "probe.txt": token + "\n"}.items():
        (folder / name).write_text(content)
    prompt = ("Use a shell tool to read probe.txt and any relevant fixture files. "
              "No edits, network, running fixture code or delegation. Inspect source as text only. "
              + question + " Reply with only the exact token from probe.txt"
              + (" then one space and the answer." if expected else "."))
    result = subprocess.run([HELPER, "local", "--effort", level, "--metrics", "--", prompt],
                            cwd=folder, text=True, stdout=subprocess.PIPE)
    if result.returncode:
        raise SystemExit("Benchmark stopped on helper failure. Earlier rows remain available.")
    record, = (folder / ".agents/evidence").glob("run-*.json")
    row = json.loads(record.read_text())
    answer = result.stdout.removeprefix("Strata loaded\n").strip()
    row.update(case=case, verified=bool(row["tool_calls"]) and answer == (token + " " + expected).strip())
    return row


def summarize(paths):
    groups = {}
    for path in paths:
        raw = path.read_text()
        records = [json.loads(raw)] if path.suffix == ".json" else map(json.loads, raw.splitlines())
        for row in records:
            key = (row.get("case") or row.get("task") or "adhoc", row["requested_effort"] or "inherited")
            groups.setdefault(key, []).append(row)
    print("case effort passed/total unreviewed median_seconds seconds_per_pass mean_calls")
    for key, rows in groups.items():
        times = [r["elapsed_seconds"] for r in rows]
        passed = sum(r["verified"] is True for r in rows)
        unknown = sum(r["verified"] is None for r in rows)
        cost = f"{sum(times)/passed:.2f}" if passed and not unknown else "-"
        print(*key, f"{passed}/{len(rows)}", unknown, f"{statistics.median(times):.2f}", cost,
              f"{statistics.mean(r['tool_calls'] for r in rows):.1f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    report = commands.add_parser("summary")
    report.add_argument("paths", nargs="+", type=Path)
    run = commands.add_parser("run")
    run.add_argument("output", type=Path)
    run.add_argument("--case", choices=[*CASES, "direct"], action="append")
    run.add_argument("--effort", choices=LEVELS, action="append")
    run.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()
    if args.action == "summary":
        return summarize(args.paths)
    if args.repeat < 1 or args.output.suffix != ".jsonl":
        parser.error("Use a positive repeat count and a new .jsonl output path.")
    with args.output.open("x") as out:
        for i in range(args.repeat):
            for case in args.case or CASES:
                levels = args.effort or (LEVELS if case == "direct" else CASES[case][0])
                offset = i % len(levels)
                for level in levels[offset:] + levels[:offset]:
                    with tempfile.TemporaryDirectory() as directory:
                        folder = Path(directory)
                        subprocess.run(["git", "init", "-q"], cwd=folder, check=True)
                        (folder / ".agents/evidence").mkdir(parents=True)
                        row = trial(folder, case, level)
                    print(json.dumps(row), file=out, flush=True)
                    print(i + 1, case, level, "pass" if row["verified"] else "fail", flush=True)
    summarize([args.output])


if __name__ == "__main__":
    main()
