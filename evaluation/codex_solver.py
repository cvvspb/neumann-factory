#!/usr/bin/env python3
"""Run the isolated Codex or Factory solver for a registered case."""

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
import uuid

if __package__:
    from .runner_resources import BATCH_ENV, PUBLIC_CHECK_ENV, bind, docker_owner, read_json, remove_container
else:
    from runner_resources import BATCH_ENV, PUBLIC_CHECK_ENV, bind, docker_owner, read_json, remove_container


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
ROLE_OVERRIDES_ENV = "NEUMANN_EVAL_ROLE_OVERRIDES_FILE"


def json_write(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


class TargetChecks:
    """Expose only the selected case's public offline command to the solver."""

    def __init__(self, args):
        self.root = args.attempt_root / "test-command"
        self.requests = self.root / "requests"
        self.results = self.root / "results"
        self.requests.mkdir(parents=True)
        self.results.mkdir()
        self.evidence = args.attempt_root / "check-evidence"
        self.evidence.mkdir()
        self.client = self.root / "run.py"
        self.client.write_text(CHECK_CLIENT)
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.container = None
        self.owner = docker_owner(os.environ.get(BATCH_ENV))
        config = read_json(Path(os.environ[PUBLIC_CHECK_ENV]))
        self.entrypoint, *self.check_args = config["argv"]
        self.workspace, self.image, self.platform = args.workspace, args.image, args.platform
        self.thread = threading.Thread(target=self.serve, daemon=True)

    def execute(self, key):
        name = "neumann-delivery-check-" + uuid.uuid4().hex
        command = [
            "docker", "run", "--rm", "--pull=never", "--name", name, "--label", self.owner,
            "--platform", self.platform, "--network", "none", "--read-only",
            "--tmpfs", "/tmp", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--pids-limit", "128", "--memory", "512m",
            *bind(self.workspace, "/workspace"), "-w", "/workspace", "-e", "HOME=/tmp",
            "-e", "PYTHONPATH=/workspace", "-e", "PYTHONDONTWRITEBYTECODE=1",
            "--entrypoint", self.entrypoint, self.image, *self.check_args,
        ]
        with self.lock:
            if self.stop.is_set():
                return
            self.container = name
        evidence = self.evidence / f"{key}.json"
        started = time.monotonic()
        json_write(evidence, {"argv": command, "start_monotonic": started})
        try:
            proc = subprocess.run(command, text=True, errors="replace",
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  timeout=90, check=False)
            value = {"status": proc.returncode, "output": proc.stdout, "timed_out": False}
        except (subprocess.TimeoutExpired, OSError) as exc:
            value = {"status": 1, "output": f"Target check failed to execute: {exc}\n",
                     "timed_out": isinstance(exc, subprocess.TimeoutExpired)}
            remove_container(name)
        finally:
            with self.lock:
                self.container = None
        json_write(evidence, value | {"argv": command, "start_monotonic": started,
                                      "end_monotonic": time.monotonic()})
        json_write(self.results / key, value)

    def serve(self):
        seen = set()
        while not self.stop.wait(0.1):
            for request in sorted(self.requests.iterdir()):
                key = request.name
                if not re.fullmatch(r"[0-9a-f]{32}", key) or key in seen:
                    continue
                seen.add(key)
                self.execute(key)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        with self.lock:
            name = self.container
        if name:
            remove_container(name)
        self.thread.join(timeout=10)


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


def factory_launch(args, checks, model, effort):
    """Resolve the selected Factory revision before opening the Codex Coordinator."""
    helper = [sys.executable, str(args.factory / "neumann-factory"), "--project", str(args.workspace)]
    help_text = subprocess.check_output([*helper, "--help"], text=True, timeout=10)
    user_overrides = os.environ.get(ROLE_OVERRIDES_ENV)
    if not re.search(r"\brole-settings\b", help_text):
        if user_overrides:
            raise RuntimeError(f"{ROLE_OVERRIDES_ENV} requires a Factory revision with role settings.")
        return None
    overrides_path = checks.root / "role-overrides.json"
    overrides = json.loads(Path(user_overrides).read_bytes()) if user_overrides else {"roles": {}}
    if not isinstance(overrides, dict) or overrides.keys() != {"roles"} or not isinstance(overrides["roles"], dict):
        raise ValueError(f"{ROLE_OVERRIDES_ENV} must contain a roles object.")
    coordinator = overrides["roles"].get("coordinator", {})
    if not isinstance(coordinator, dict):
        raise ValueError(f"{ROLE_OVERRIDES_ENV}: roles.coordinator must be an object.")
    for field, value in (("model", model), ("effort", effort)):
        if value:
            if field in coordinator and coordinator[field] != value:
                raise ValueError(f"Coordinator {field} differs between {ROLE_OVERRIDES_ENV} and NEUMANN_EVAL_{field.upper()}.")
            coordinator[field] = value
    if coordinator:
        overrides["roles"]["coordinator"] = coordinator
    json_write(overrides_path, overrides)
    selection_path = checks.root / "role-selection.json"
    result = subprocess.run(
        [*helper, "role-settings", "--role", "coordinator", "--overrides", str(overrides_path)],
        capture_output=True, text=True, timeout=15, check=False,
    )
    if result.returncode:
        raise RuntimeError("Could not resolve Factory role settings: " + result.stderr.strip())
    data = json.loads(result.stdout)
    for role in ("coordinator", "builder", "verifier", "observer"):
        runtime = data["role_settings"][role]["runtime"]
        if runtime != "codex":
            raise RuntimeError(f"The isolated Codex evaluation driver cannot launch {role} in {runtime}. "
                               f"Use {ROLE_OVERRIDES_ENV} to supply a Codex selection for that role.")
    json_write(selection_path, data)
    return data, overrides_path, selection_path


def prompt(args, checks, launch=None):
    shared = (
        "The accepted delivery brief is below. Implement it in the current target checkout. "
        "Use the supplied target without looking up the benchmark or its solution. "
        "The attempt ends when you return, or at the host deadline. "
        f"The supplied public target check is available via python3 {checks.client}. "
        "Return completion_claim=true only if you claim that you delivered the brief.\n\n"
    )
    if args.mode == "factory":
        shared += (
            f"Act as Coordinator using the Factory checkout {args.factory} at its pinned HEAD. "
            "Read its roles/coordinator.md, workflows/change.md, and project instructions. "
            f"The exact starting target revision is {args.baseline}. "
            f"The canonical brief is {args.brief.relative_to(args.workspace)}. "
            "Attach the target checkout with that document and its public check, "
            f"using argv [\"python3\", {json.dumps(str(checks.client))}]. "
            "Commit the brief and attachment separately from delivery using the normal workflow. "
            "Use the committed brief revision as the accepted project revision for start. "
        )
        if launch:
            _, overrides, selection = launch
            shared += (
                "The driver opened this Coordinator with the resolved native launch settings. "
                f"Pass --role-overrides {json.dumps(str(overrides))} "
                f"--coordinator-selection {json.dumps(str(selection))} --runtime codex to start. "
                "Record your runtime's session ID and any observed settings when available. "
                "Use the saved selections for native workers in the current sandbox. "
            )
        shared += (
            "Dispatch one fresh native Builder and a fresh native Verifier as the pinned workflow directs. "
            "Only you write run state. Integrate the candidate, capture the required check with the helper, "
            "obtain the Verifier's report and use the helper's completion gate. Preserve execution "
            "records under .agent/runs and keep the target patch confined to the brief.\n\n"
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
        raise RuntimeError("Install and sign in to Codex CLI before starting an evaluation.")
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
    for name in (BATCH_ENV, PUBLIC_CHECK_ENV):
        if not os.environ.get(name):
            raise RuntimeError(f"Missing {name}; start this driver through delivery.py.")
    checks = TargetChecks(args)
    launch = factory_launch(args, checks, model, effort) if args.factory else None
    if launch:
        selection = launch[0]["role_settings"]["coordinator"]
        metadata.update(requested_model=selection["model"], requested_effort=selection["effort"])
        json_write(args.result, metadata)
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
    if launch:
        cmd.extend(launch[0]["argv"])
    else:
        if model:
            cmd += ["--model", model]
        if effort:
            cmd += ["-c", f"model_reasoning_effort={json.dumps(effort)}"]
    env = os.environ.copy()
    env.pop("CODEX_THREAD_ID", None)
    env.pop(ROLE_OVERRIDES_ENV, None)
    brief = prompt(args, checks, launch)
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
            if launch and isinstance(event.get("reasoning_effort"), str):
                updated["observed_effort"] = event["reasoning_effort"]
            if launch:
                mismatches = metadata.get("settings_mismatch", {})
                for field in ("model", "effort"):
                    value = updated.get(f"observed_{field}")
                    if value and value != "unknown" and value != metadata[f"requested_{field}"]:
                        mismatches[field] = value
                if mismatches:
                    updated["settings_mismatch"] = mismatches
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
    if mismatches := metadata.get("settings_mismatch"):
        changes = ", ".join(f"{field}: requested {metadata[f'requested_{field}']}, observed {value}"
                            for field, value in mismatches.items())
        print("Codex evaluation driver: Coordinator reported a settings mismatch (" + changes + ").",
              file=sys.stderr)
        return status or 2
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
        print(f"Codex evaluation driver: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
