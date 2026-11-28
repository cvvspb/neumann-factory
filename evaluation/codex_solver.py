#!/usr/bin/env python3
"""Run the isolated Codex or Factory solver for the Django delivery pilot."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import threading
import time


CHECK_CLIENT = """\
import json
from pathlib import Path
import sys
import time
import uuid

root = Path(__file__).resolve().parent
key = uuid.uuid4().hex
(root / "requests" / key).touch(exist_ok=False)
result = root / "results" / key
deadline = time.monotonic() + 120
while not result.exists() and time.monotonic() < deadline:
    time.sleep(0.1)
if not result.exists():
    sys.exit("Target check did not return.")
output = json.loads(result.read_text())
print(output["output"], end="")
sys.exit(output["status"])
"""

CLAIM_SCHEMA = {
    "type": "object",
    "properties": {"completion_claim": {"type": "boolean"}, "summary": {"type": "string"}},
    "required": ["completion_claim", "summary"],
    "additionalProperties": False,
}


def json_write(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


class TargetChecks:
    """Offer the same fixed, offline regression command to both solver modes."""

    def __init__(self, args):
        self.root = args.attempt_root / "test-command"
        self.requests = self.root / "requests"
        self.results = self.root / "results"
        self.requests.mkdir(parents=True)
        self.results.mkdir()
        self.client = self.root / "run.py"
        self.client.write_text(CHECK_CLIENT)
        self.stop = threading.Event()
        self.container = "nf-django-check-" + os.urandom(8).hex()
        self.command = [
            "docker", "run", "--rm", "--pull=never", "--name", self.container,
            "--platform", args.platform, "--network", "none", "--read-only",
            "--tmpfs", "/tmp", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--pids-limit", "128", "--memory", "512m",
            "--mount", f"type=bind,source={args.workspace},target=/workspace,readonly",
            "-w", "/workspace", "-e", "PYTHONPATH=/workspace",
            args.image, "python3", "-B", "tests/runtests.py", "utils_tests.test_text",
            "--settings=test_sqlite", "--parallel=1",
        ]
        self.thread = threading.Thread(target=self.serve, daemon=True)

    def remove_container(self):
        try:
            subprocess.run(["docker", "rm", "-f", self.container], timeout=8,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            print(f"Could not remove the target-check container: {exc}", file=sys.stderr)

    def serve(self):
        seen = set()
        while not self.stop.wait(0.1):
            for request in sorted(self.requests.iterdir()):
                key = request.name
                if not re.fullmatch(r"[0-9a-f]{32}", key) or key in seen:
                    continue
                if self.stop.is_set():
                    return
                seen.add(key)
                try:
                    proc = subprocess.run(self.command, text=True, errors="replace",
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                          timeout=90, check=False)
                    value = {"status": proc.returncode, "output": proc.stdout}
                except (subprocess.TimeoutExpired, OSError) as exc:
                    value = {"status": 1, "output": f"Target check failed to execute: {exc}\n"}
                    self.remove_container()
                json_write(self.results / key, value)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.remove_container()
        self.thread.join(timeout=10)
        self.remove_container()


def options(args, checks):
    scratch = args.attempt_root / "scratch"
    scratch.mkdir(exist_ok=True)
    filesystem = {
        ":root": "deny", ":minimal": "read", ":slash_tmp": "deny", ":tmpdir": "deny",
        "/opt/homebrew": "read", str(args.workspace): "write", str(scratch): "write",
        str(args.workspace / ".git"): "write",
        str(checks.root): "read", str(checks.requests): "write", str(args.brief): "read",
    }
    if args.factory:
        filesystem[str(args.factory)] = "read"
    fs_table = ", ".join(f"{json.dumps(path)}={json.dumps(mode)}"
                         for path, mode in filesystem.items())
    mode = "true" if args.mode == "factory" else "false"
    return [
        "-c", 'default_permissions="pilot"',
        "-c", "permissions.pilot.filesystem={" + fs_table + "}",
        "-c", "permissions.pilot.network.enabled=false",
        "-c", 'web_search="disabled"',
        "-c", f"agents.enabled={mode}",
        "-c", "agents.max_depth=1",
        "-c", 'shell_environment_policy.inherit="none"',
        "-c", "shell_environment_policy.set={"
        f'PATH="/opt/homebrew/bin:/usr/bin:/bin",HOME={json.dumps(str(scratch))},'
        f'TMPDIR={json.dumps(str(scratch))},GIT_CONFIG_NOSYSTEM="1",'
        'GIT_CONFIG_GLOBAL="/dev/null",PYTHONDONTWRITEBYTECODE="1",'
        'GIT_AUTHOR_NAME="Evaluation Solver",GIT_AUTHOR_EMAIL="solver@localhost",'
        'GIT_COMMITTER_NAME="Evaluation Solver",GIT_COMMITTER_EMAIL="solver@localhost"}',
        "--disable", "multi_agent_v2",
        "--disable", "apps",
        "--disable", "plugins",
        "--disable", "hooks",
        "--disable", "skill_search",
        "--enable", "skip_host_skill_discovery",
    ]


def prompt(args, checks):
    shared = (
        "The accepted delivery brief is below. Implement it in the current Django checkout. "
        "Use the supplied target without looking up the benchmark or its solution. "
        "The attempt ends when you return, or at the host deadline. "
        f"The existing Django text regression suite is available via python3 {checks.client}. "
        "Return completion_claim=true only if you claim that you delivered the brief.\n\n"
    )
    if args.mode == "factory":
        shared += (
            f"Act as Coordinator using the Factory checkout {args.factory} at its pinned HEAD. "
            "Read its roles/coordinator.md, workflows/change.md, and project instructions. "
            f"The exact starting Django revision is {args.baseline}. "
            f"The canonical brief is {args.brief.relative_to(args.workspace)}. "
            "Attach the Django checkout with that document and its existing text regression check, "
            f"using argv [\"python3\", {json.dumps(str(checks.client))}]. "
            "Commit the brief and attachment separately from delivery using the normal workflow. "
            "Use the committed brief revision as the accepted project revision for start. "
            "Dispatch one fresh native Builder and a fresh native Verifier as the pinned workflow directs. "
            "Only you write run state. Integrate the candidate, capture the required check with the helper, "
            "obtain the Verifier's report and use the helper's completion gate. Preserve execution "
            "records under .agent/runs and keep the Django patch confined to the brief.\n\n"
        )
    return shared + args.brief.read_text()


def sandbox_command(codex, args, codex_options):
    return [codex, "sandbox", "-P", "pilot", "-C", str(args.workspace), *codex_options]


def isolation_probe(args, codex_options, codex):
    # Use the same profile and command backend as the solver. Probe an actual sibling
    # file, and the parent's runtime credential and Docker socket paths when they exist.
    marker = args.attempt_root / "isolation-canary"
    marker.write_text("private\n")
    home = Path.home()
    blocked = [marker, home / ".codex" / "auth.json",
               home / ".colima" / "default" / "docker.sock",
               Path("/var/run/docker.sock")]
    script = (
        "import errno,socket,sys\n"
        "from pathlib import Path\n"
        "assert Path(sys.argv[1]).read_bytes()\n"
        "git_canary = Path('.git') / 'evaluation-preflight'\n"
        "with git_canary.open('xb') as file:\n"
        "    file.write(b'git metadata write allowed')\n"
        "git_canary.unlink()\n"
        "for name in sys.argv[2:]:\n"
        "    try:\n"
        "        if name.endswith('.sock'):\n"
        "            with socket.socket(socket.AF_UNIX) as stream:\n"
        "                stream.connect(name)\n"
        "        else:\n"
        "            with open(name, 'rb') as stream:\n"
        "                stream.read(1)\n"
        "    except OSError:\n"
        "        print(f'denied: {name}')\n"
        "    else:\n"
        "        raise SystemExit(f'isolation failed: {name}')\n"
        "with socket.socket() as stream:\n"
        "    stream.settimeout(2)\n"
        "    if stream.connect_ex(('1.1.1.1', 443)) not in (errno.EPERM, errno.EACCES):\n"
        "        raise SystemExit('external network denial was not enforced')\n"
        "print('brief readable; public network and private paths unavailable')\n"
    )
    try:
        # sandbox reads the active Codex config. The pilot profile has a unique name,
        # and the exec call below additionally suppresses user config discovery.
        subprocess.run(
            [*sandbox_command(codex, args, codex_options),
             "python3", "-c", script, str(args.brief), *map(str, blocked)],
            check=True, timeout=20,
        )
    finally:
        marker.unlink()


def run(args):
    handoff = os.environ.pop("NEUMANN_EVAL_HANDOFF_FD", None)
    if handoff is not None:
        handoff = int(handoff)
        os.set_inheritable(handoff, False)
    codex = shutil.which("codex")
    if not codex:
        raise RuntimeError("Install and sign in to Codex CLI before starting the pilot.")
    runtime = subprocess.check_output([codex, "--version"], text=True, timeout=10).strip()
    model = os.environ.get("NEUMANN_EVAL_MODEL")
    effort = os.environ.get("NEUMANN_EVAL_EFFORT")
    metadata = {
        "completion_claim": None, "rescue": False, "runtime": runtime,
        "requested_model": model, "requested_effort": effort,
        "observed_model": None, "usage": None, "cost": None,
    }
    json_write(args.result, metadata)
    schema_file = args.attempt_root / "completion-schema.json"
    schema_file.write_text(json.dumps(CLAIM_SCHEMA))
    final_file = args.attempt_root / "completion.json"
    checks = TargetChecks(args)
    config = options(args, checks)
    isolation_probe(args, config, codex)
    if args.preflight:
        with checks:
            subprocess.run([*sandbox_command(codex, args, config), "python3", str(checks.client)],
                           check=True, timeout=120)
        return 0

    cmd = [
        codex, "-a", "never", "exec", "--ignore-user-config", "--ignore-rules",
        "--ephemeral", "--json", "-C", str(args.workspace),
        "--output-schema", str(schema_file), "--output-last-message", str(final_file),
        *config,
    ]
    if model:
        cmd += ["--model", model]
    if effort:
        cmd += ["-c", f"model_reasoning_effort={json.dumps(effort)}"]
    env = os.environ.copy()
    env.pop("CODEX_THREAD_ID", None)
    brief = prompt(args, checks)
    with checks, subprocess.Popen(
        [*cmd, "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
        errors="replace", env=env,
    ) as proc:
        proc.stdin.write(brief)
        proc.stdin.close()
        if handoff is not None:
            os.write(handoff, time.monotonic_ns().to_bytes(8, "big"))
            os.close(handoff)
        for line in proc.stdout:
            print(line, end="", flush=True)
            try:
                event = json.loads(line)
            except ValueError:
                continue
            updated = {}
            if event.get("type") == "thread.started":
                updated["session_id"] = event.get("thread_id")
            if event.get("type") == "turn.completed":
                updated.update(usage=event.get("usage"), usage_scope="Codex CLI outer session")
            if isinstance(event.get("model"), str):
                updated["observed_model"] = event["model"]
            if updated:
                metadata.update(updated)
                json_write(args.result, metadata)
        status = proc.wait()
    if final_file.is_file():
        try:
            claim = json.loads(final_file.read_text())
        except ValueError:
            claim = None
        if isinstance(claim, dict) and type(claim.get("completion_claim")) is bool:
            metadata["completion_claim"] = claim["completion_claim"]
            metadata["summary"] = claim.get("summary")
            json_write(args.result, metadata)
    return status


def interrupt(*_):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("standalone", "factory"), required=True)
    for name in ("attempt-root", "workspace", "brief", "result"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--factory", type=Path)
    parser.add_argument("--platform", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    if (args.mode == "factory") != bool(args.factory):
        parser.error("--factory is required in Factory mode only.")
    signal.signal(signal.SIGTERM, interrupt)
    try:
        return run(args)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Codex pilot driver: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
