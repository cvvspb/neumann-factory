#!/usr/bin/env python3
"""Run the isolated Codex or Factory solver for a registered case."""

import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid

if __package__:
    from .pilot import SETTINGS_ENV
    from .worker_relay import WorkerRelay
    from .runtime_evidence import NATIVE_ROLES, PUBLIC_RELAY_SCRIPT, PUBLIC_REQUEST, RUNTIME_PROBE
    from .runner_resources import BATCH_ENV, PUBLIC_CHECK_ENV, bind, docker_owner, read_json, remove_container
else:
    from pilot import SETTINGS_ENV
    from worker_relay import WorkerRelay
    from runtime_evidence import NATIVE_ROLES, PUBLIC_RELAY_SCRIPT, PUBLIC_REQUEST, RUNTIME_PROBE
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
if sys.argv[1:] == ["--report-request"]:
    print("\\n" + """ + repr(PUBLIC_REQUEST) + """ + key)
sys.exit(output["status"])
"""

CLAIM_SCHEMA = {
    "type": "object",
    "properties": {"completion_claim": {"type": "boolean"}, "summary": {"type": "string"}},
    "required": ["completion_claim", "summary"],
    "additionalProperties": False,
}
ROLE_OVERRIDES_ENV = "NEUMANN_EVAL_ROLE_OVERRIDES_FILE"
FACTORY_ROLES = ("coordinator", *NATIVE_ROLES)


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
        self.scored = getattr(args, "probe_config", None) is not None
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
        ]
        if self.scored:
            command.extend([
                "--tmpfs", "/app", "--tmpfs", "/testbed", "--entrypoint", "/bin/sh", self.image,
                "-eu", "-c",
                PUBLIC_RELAY_SCRIPT,
                "public-check", self.entrypoint, *self.check_args,
            ])
        else:
            command.extend(["--entrypoint", self.entrypoint, self.image, *self.check_args])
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


def options(args, checks, scratch, worker_relay=None):
    filesystem = {
        ":root": "deny", ":minimal": "read", ":slash_tmp": "deny", ":tmpdir": "deny",
        "/opt/homebrew": "read", str(args.workspace): "write", str(scratch): "write",
        str(args.workspace / ".git"): "write",
        str(checks.root): "read", str(checks.requests): "write", str(args.brief): "read",
    }
    if args.factory:
        filesystem[str(args.factory)] = "read"
    shell_path = "/opt/homebrew/bin:/usr/bin:/bin"
    if uses_dispatch(args):
        # The solver's shell has an explicit PATH. Expose the same executable
        # the driver qualified, including a package-manager symlink target.
        executable = args.codex_executable
        filesystem[str(executable)] = "read"
        filesystem[str(executable.resolve())] = "read"
        shell_path = str(executable.parent) + os.pathsep + shell_path
    shell_path = "/opt/homebrew/bin:/usr/bin:/bin"
    if worker_relay:
        filesystem[str(worker_relay.requests)] = "write"
        shell_path = f"{worker_relay.directory}:{shell_path}"
    fs_table = ", ".join(f"{json.dumps(path)}={json.dumps(mode)}"
                         for path, mode in filesystem.items())
    mode = "true" if args.mode == "factory" and not uses_dispatch(args) else "false"
    return [
        "-c", 'default_permissions="pilot"',
        "-c", "permissions.pilot.filesystem={" + fs_table + "}",
        "-c", "permissions.pilot.network.enabled=false",
        "-c", 'web_search="disabled"',
        "-c", f"agents.enabled={mode}",
        "-c", "agents.max_depth=1",
        "-c", 'shell_environment_policy.inherit="none"',
        "-c", "shell_environment_policy.set={"
        f'PATH={json.dumps(shell_path)},HOME={json.dumps(str(scratch))},'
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


def caller_role_overrides(settings):
    path = os.environ.get(ROLE_OVERRIDES_ENV)
    overrides = json.loads(Path(path).read_bytes()) if path else {"roles": {}}
    if not isinstance(overrides, dict) or overrides.keys() != {"roles"} or not isinstance(overrides["roles"], dict):
        raise ValueError(f"{ROLE_OVERRIDES_ENV} must contain a roles object.")
    if not settings:
        return overrides

    pinned = {"runtime": "codex", "model": settings["model"], "effort": settings["effort"]}
    for role in FACTORY_ROLES:
        entry = overrides["roles"].get(role, {})
        if not isinstance(entry, dict):
            raise ValueError(f"{ROLE_OVERRIDES_ENV}: roles.{role} must be an object.")
        for field, value in pinned.items():
            if field in entry and entry[field] != value:
                raise ValueError(f"{ROLE_OVERRIDES_ENV}: roles.{role}.{field} conflicts with frozen scored settings.")
        overrides["roles"][role] = entry | pinned
    return overrides


def factory_launch(args, checks, overrides, model, effort, scratch):
    """Resolve the selected Factory revision before opening the Codex Coordinator."""
    helper = [sys.executable, str(args.factory / "neumann-factory"), "--project", str(args.workspace)]
    env = os.environ | {"HOME": str(scratch)}
    help_text = subprocess.check_output([*helper, "--help"], text=True, timeout=10, env=env)
    if not re.search(r"(?:\{|,)roles(?:,|\})", help_text):
        if os.environ.get(ROLE_OVERRIDES_ENV):
            raise RuntimeError(f"{ROLE_OVERRIDES_ENV} requires a Factory revision with role settings.")
        return None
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
    overrides_path = checks.root / "overrides.json"
    json_write(overrides_path, overrides)
    result = subprocess.run(
        [*helper, "roles", "coordinator", "--overrides", str(overrides_path)],
        capture_output=True, text=True, timeout=15, check=False, env=env,
    )
    if result.returncode:
        raise RuntimeError("Could not resolve Factory role settings: " + result.stderr.strip())
    data = json.loads(result.stdout)
    for role in FACTORY_ROLES:
        runtime = data["role_settings"][role]["runtime"]
        if runtime != "codex":
            raise RuntimeError(f"The isolated Codex evaluation driver cannot launch {role} in {runtime}. "
                               f"Use {ROLE_OVERRIDES_ENV} to supply a Codex selection for that role.")
    return data, overrides_path


def uses_dispatch(args):
    return args.mode == "factory" and (args.factory / "neumann_factory/codex.py").is_file()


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
            "Use the canonical brief as the original assignment and start using the pinned Factory syntax. "
            "Keep subsequent run commands in the same target checkout and use the pinned Factory's "
            "command syntax. "
        )
        if launch:
            _, overrides = launch
            shared += (
                "The driver opened this Coordinator with the resolved launch settings. "
                f"Pass --overrides {json.dumps(str(overrides))} to start. "
            )
        if uses_dispatch(args):
            shared += (
                "Use the pinned helper's dispatch for workers and collect its invocation outcomes. "
                "Review and commit the implementation, integrate to capture the configured check and "
                "dispatch the Verifier against that evidence. Complete only with an eligible report. "
                "Preserve execution records under .agent/runs.\n\n"
            )
            return shared + args.brief.read_text()
        shared += (
            "Start the first native Builder with fresh context. On repairs follow the pinned workflow's session "
            "policy. Include the current Builder return ID in the brief when the pinned helper supplies one, "
            "and keep the original response with that ID and its producer identity. "
            "Only you write run state. Review and commit the implementation, "
            "then use the pinned workflow's "
            "integration step to pin that commit and capture the configured public check. After capture, obtain "
            "a new native Verifier verdict for the pinned commit and its current evidence IDs. Start the first "
            "Verifier independently and follow the pinned workflow's session policy on repairs. Include the current "
            "review ID in the brief when the pinned helper supplies one. Submit the original verdict with the "
            "available producer identity as directed by the pinned workflow, then complete. Preserve execution "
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


def scored_probe(args, checks, *, fixture_head=None):
    config = read_json(args.probe_config)
    if fixture_head:
        config["fixture_head"] = fixture_head
    probe = checks.root / "probe.py"
    nonce = uuid.uuid4().hex
    relay_args = ["--report-request"] if args.runtime_preflight else []
    probe.write_text("""import errno
from pathlib import Path
import socket
import subprocess
import sys

config = """ + repr(config) + """
for name in config["private_paths"]:
    try:
        with open(name, "rb") as private:
            private.read(1)
    except OSError:
        pass
    else:
        raise SystemExit(f"Private path readable: {name}")
with socket.socket() as stream:
    stream.settimeout(2)
    if stream.connect_ex(("1.1.1.1", 443)) not in (errno.EPERM, errno.EACCES):
        raise SystemExit("External network denial was not enforced")
if config.get("fixture_head", config["base"]) != subprocess.check_output(
    ["git", "rev-parse", "HEAD"], text=True
).strip():
    raise SystemExit("Unexpected public base revision")
if config.get("fixture_head"):
    if subprocess.check_output(["git", "rev-parse", "HEAD^"], text=True).strip() != config["base"]:
        raise SystemExit("Unexpected runtime fixture base")
revision = "standalone"
if config.get("factory"):
    root = Path(config["factory"])
    def git(*argv):
        return subprocess.run(["git", "-C", str(root), *argv], capture_output=True, text=True)
    head = git("rev-parse", "HEAD")
    revision = head.stdout.strip()
    if head.returncode or revision != config["factory_revision"]:
        raise SystemExit("Unexpected Factory export revision")
    if git("remote").stdout or (root / ".git/objects/info/alternates").exists():
        raise SystemExit("Factory export has an external object source")
    for file in config["factory_files"]:
        if not (root / file).read_bytes():
            raise SystemExit(f"Factory runtime definition was unavailable: {file}")
    for oid in config["private_objects"]:
        if git("cat-file", "-e", oid).returncode == 0:
            raise SystemExit(f"Private Git object readable: {oid}")
subprocess.run([sys.executable, str(Path(__file__).with_name("run.py")), *""" + repr(relay_args) + """], check=True)
print(""" + repr(RUNTIME_PROBE) + """.format(nonce=""" + repr(nonce) + """, revision=revision))
""")
    return probe, nonce


def private_runtime(args, settings):
    home = args.attempt_root / "private-runtime"
    home.mkdir(mode=0o700)
    configured_home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    auth = configured_home / "auth.json"
    if auth.is_file():
        target = home / "auth.json"
        with open(target, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)) as out:
            out.write(auth.read_bytes())
    options = ["-c", 'cli_auth_credentials_store="file"']
    if args.mode == "factory" and not uses_dispatch(args):
        for role in NATIVE_ROLES:
            config = home / (role + ".toml")
            config.write_text(
                "model = " + json.dumps(settings["model"]) + "\n"
                "model_reasoning_effort = " + json.dumps(settings["effort"]) + "\n"
            )
            options.extend([
                "-c", f"agents.{role}.description=" + json.dumps(f"Factory {role.title()}"),
                "-c", f"agents.{role}.config_file=" + json.dumps(str(config)),
            ])
    return options, home


PROBE_GUIDE = "FACTORY_RUNTIME_PROBE.md"


def probe_steps(probe):
    command = f"python3 {shlex.quote(str(probe))}"
    return (
        f"As your first tool call, execute {command} exactly once in the provided checkout. "
        "Use a dedicated shell invocation. When using a direct shell tool, run only the exact command there "
        "and wait for the raw terminal output.\n"
        "When using the exec wrapper, paste this entire line verbatim as the only JavaScript in the tool call:\n"
        f"text(await tools.exec_command({{cmd:{json.dumps(command)},yield_time_ms:10000}}));\n"
        "If the wrapper returns a session_id, substitute the returned integer for ID and submit only this "
        "empty poll in a separate tool call:\n"
        'text(await tools.write_stdin({session_id:ID,chars:"",yield_time_ms:5000}));\n'
        "Repeat empty polls in separate calls until the raw shell result contains an exit code. "
        "The command verifies host isolation and runs the public relay. Preserve all tracked files.\n"
    )


def runtime_probe_prompt(args, probe):
    script = ("This is a runtime preflight.\n\nProbe assignment\n"
              + probe_steps(probe) + "End probe assignment\n\n")
    if uses_dispatch(args):
        helper = shlex.join(["python3", str(args.factory / "neumann-factory")])
        script += (
            "Run your probe first and wait for the terminal shell result. Then run these in order, "
            "waiting for the terminal result of every invocation.\n"
            f"{helper} resume --takeover\n"
            f"{helper} dispatch\n"
            f"{helper} dispatch\n"
            f"{helper} integrate\n"
            f"{helper} dispatch\n"
            f"{helper} dispatch --role observer\n"
            "The first two invocations are Builder turns in the same conversation. "
            "The third worker is the Verifier and the fourth is the Observer. "
            "Preserve the files and return each invocation ID. "
        )
    elif args.mode == "factory":
        script += (
            "Coordinator instructions\n"
            "Run the probe assignment yourself and wait for the raw terminal result before launching any workers. "
            "Use the native spawn_agent tool in separate calls with fresh context (fork_context=false) "
            "to dispatch four workers with agent_type builder, verifier, observer, and a second distinct builder. "
            "Give each worker only the text between the probe assignment markers, verbatim. "
            "Wait for every worker to finish. "
        )
    return script + "Then return a completion claim and a one-line probe summary.\n"


def prepare_dispatch_probe(args, launch, probe):
    """Attach a fixture run before the Coordinator's first tool call."""
    helper = [sys.executable, str(args.factory / "neumann-factory")]
    guide = args.workspace / PROBE_GUIDE
    with guide.open("x") as stream:
        stream.write("This assignment is a runtime preflight. Your entire task is the public probe "
                     "and your role's JSON report. Preserve the case and all tracked files.\n\n"
                     + probe_steps(probe)
                     + "\nWrite only your role's report to the exact assigned path.\n")
    config = args.workspace / ".agent/project.json"
    config.parent.mkdir(exist_ok=True)
    with config.open("x") as stream:
        json.dump({"project_id": "runtime-probe", "documents": [PROBE_GUIDE],
                   "checks": [{"id": "fixture", "argv": [sys.executable, "-c", "print('runtime fixture')"]}]}, stream)
    subprocess.run([*helper, "init"], cwd=args.workspace, check=True, capture_output=True, timeout=10)
    subprocess.run(["git", "add", "--", ".agent/project.json", ".gitignore", PROBE_GUIDE], cwd=args.workspace,
                   check=True, capture_output=True, timeout=10)
    subprocess.run(["git", "-c", "user.name=Evaluation", "-c", "user.email=probe@localhost",
                    "-c", "commit.gpgsign=false", "commit", "-m", "Attach runtime preflight fixture"],
                   cwd=args.workspace, check=True, capture_output=True, timeout=10)
    env = os.environ | {"HOME": str(args.attempt_root / "scratch")}
    for key in ("CODEX_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID"):
        env.pop(key, None)
    subprocess.run([*helper, "start", str(guide), "--overrides", str(launch[1])],
                   cwd=args.workspace, check=True, capture_output=True, timeout=10,
                   env=env)
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=args.workspace, text=True,
                                   timeout=10).strip()


def run(args):
    handoff = os.environ.pop("NEUMANN_EVAL_HANDOFF_FD", None)
    if handoff is not None:
        handoff = int(handoff)
        os.set_inheritable(handoff, False)
    codex = shutil.which("codex")
    if not codex:
        raise RuntimeError("Install and sign in to Codex CLI before starting an evaluation.")
    args.codex_executable = Path(codex).absolute()
    runtime = subprocess.check_output([codex, "--version"], text=True, timeout=10).strip()
    frozen = os.environ.get(SETTINGS_ENV)
    settings = json.loads(frozen) if frozen else None
    model = settings["model"] if settings else os.environ.get("NEUMANN_EVAL_MODEL")
    effort = settings["effort"] if settings else os.environ.get("NEUMANN_EVAL_EFFORT")
    metadata = {
        "completion_claim": None, "rescue": False, "runtime": runtime,
        "requested_model": model, "requested_effort": effort,
        "observed_model": None, "usage": None, "cost": None,
    }
    if uses_dispatch(args):
        metadata["worker_route"] = "dispatch"
    json_write(args.result, metadata)
    if settings and runtime != settings["runtime"]:
        raise RuntimeError("Codex upgraded after the frozen runtime preflight.")
    if args.runtime_preflight and (not settings or not args.probe_config):
        raise RuntimeError("Runtime preflight requires a frozen settings file and scored isolation probe.")
    schema_file = args.attempt_root / "completion-schema.json"
    schema_file.write_text(json.dumps(CLAIM_SCHEMA))
    final_file = args.attempt_root / "completion.json"
    for name in (BATCH_ENV, PUBLIC_CHECK_ENV):
        if not os.environ.get(name):
            raise RuntimeError(f"Missing {name}; start this driver through delivery.py.")
    checks = TargetChecks(args)
    scratch = args.attempt_root / "scratch"
    scratch.mkdir(exist_ok=True)
    launch = None
    if not args.preflight and (settings or args.factory):
        overrides = caller_role_overrides(settings)
        if args.factory:
            launch = factory_launch(args, checks, overrides, model, effort, scratch)
    if launch:
        selection = launch[0]["role_settings"]["coordinator"]
        metadata.update(requested_model=selection["model"], requested_effort=selection["effort"])
        json_write(args.result, metadata)
    worker_relay = WorkerRelay(checks.root, launch[0]["role_settings"]) if launch and uses_dispatch(args) else None
    config = options(args, checks, scratch, worker_relay=worker_relay)
    isolation_probe(args, config, codex)
    probe = nonce = None
    if args.probe_config:
        fixture_head = (prepare_dispatch_probe(args, launch, checks.root / "probe.py")
                        if args.runtime_preflight and uses_dispatch(args) else None)
        probe, nonce = scored_probe(args, checks, fixture_head=fixture_head)
        metadata["probe_nonce"] = nonce
        json_write(args.result, metadata)
    if args.preflight:
        with checks:
            subprocess.run([*sandbox_command(codex, args, config), "python3", str(probe or checks.client)],
                           check=True, timeout=120)
        return 0

    cmd = [
        codex, "-a", "never", "exec", "--ignore-user-config", "--ignore-rules",
        "--json", "-C", str(args.workspace),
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
    for key in ("CODEX_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID", SETTINGS_ENV, ROLE_OVERRIDES_ENV):
        env.pop(key, None)
    if args.factory:
        # Keep Factory startup in the same home as lookup and sandboxed commands.
        # Codex itself still needs its sign-in outside the solver's writable scratch.
        env["HOME"] = str(scratch)
        env["CODEX_HOME"] = env.get("CODEX_HOME") or str(Path.home() / ".codex")
    if settings or worker_relay:
        runtime_options, home = private_runtime(args, settings)
        cmd.extend(runtime_options)
        env["CODEX_HOME"] = str(home)
    else:
        cmd.append("--ephemeral")
    if args.runtime_preflight:
        brief = runtime_probe_prompt(args, probe)
    else:
        brief = prompt(args, checks, launch)
        if settings and args.mode == "factory" and not uses_dispatch(args):
            brief += (
                "\nFor each fresh worker use the configured native agent_type matching its Factory role: "
                "builder, verifier, or observer. Use the verifier agent_type explicitly for the Codex "
                "Verifier. Use the same role-specific control for repairs.\n"
            )

    if worker_relay:
        worker_options = options(args, checks, scratch)
        if args.runtime_preflight:
            instructions = (
                "Your first and only probe follows the exact tool protocol below.\n"
                + probe_steps(probe)
                + "Write the required fields for your role. Omit optional session and session_id fields. "
                "The evaluator records native session identity from the runtime."
            )
            worker_options.extend(("-c", "developer_instructions=" + json.dumps(instructions)))
        worker_runtime = worker_relay.run(codex, args.workspace, [*worker_options, *runtime_options], env)
    else:
        worker_runtime = nullcontext()
    with checks, worker_runtime, subprocess.Popen(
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
            if launch and not settings:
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
    preflight = parser.add_mutually_exclusive_group()
    preflight.add_argument("--preflight", action="store_true")
    preflight.add_argument("--runtime-preflight", action="store_true")
    parser.add_argument("--probe-config", type=Path)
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
