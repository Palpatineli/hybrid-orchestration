"""Check the real Codex Responses wire format against disposable loopback data."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parent


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path != "/v1/responses":
            self.send_error(404)
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.seen.append((body["model"], (body.get("reasoning") or {}).get("effort")))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        item = dict(type="message", id="msg_test", role="assistant", status="completed",
                    content=[dict(type="output_text", text="OK", annotations=[])])
        for event in [dict(type="response.created", response=dict(id="resp_test")),
                      dict(type="response.output_item.done", item=item),
                      dict(type="response.completed", response=dict(id="resp_test", status="completed",
                                                                    output=[item]))]:
            self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())


def main():
    with tempfile.TemporaryDirectory() as directory, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        home = Path(directory)
        env = dict(PATH=os.environ["PATH"], HOME=directory, CODEX_HOME=directory,
                   GIT_CONFIG_NOSYSTEM="1")
        subprocess.run(["git", "init", "-q"], cwd=home, env=env, check=True)
        provider = (ROOT / "shared/strata.toml").read_text().replace(":8080/", f":{server.server_port}/")
        (home / "config.toml").write_text(provider)
        (home / "local.config.toml").write_bytes((ROOT / "shared/local.config.toml").read_bytes())
        threading.Thread(target=server.serve_forever, daemon=True).start()
        failed = False
        for effort in ("none", "low", "medium", "high"):
            server.seen = []
            # Exercise the repository launcher with isolated runtime paths and no Strata load.
            launch = ("import runpy,sys; from pathlib import Path; main=runpy.run_path(sys.argv.pop(1))['main']; "
                      "main.__globals__.update(ensure=lambda target: None, "
                      "runtime_dir=lambda prefix: Path.home()/prefix); main()")
            (home / ".agents/evidence").mkdir(parents=True, exist_ok=True)
            result = subprocess.run([sys.executable, "-c", launch, ROOT / "shared/hybrid",
                                     "local", "--metrics", "--effort", effort, "Reply OK."],
                                    env=env, cwd=home, capture_output=True, text=True, timeout=30)
            print(effort, server.seen, result.returncode)
            if result.returncode or result.stdout.strip() != "OK" or server.seen != [("qwen4-35b-a3b-ud-q4_k_xl", effort)]:
                failed = True
                print(result.stderr[-400:], result.stdout[-400:])
        server.shutdown()
        if failed:
            raise SystemExit("Effort propagation failed.")


if __name__ == "__main__":
    main()
