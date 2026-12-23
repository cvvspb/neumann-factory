"""A process fixture for Codex exec and exec resume."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

assert not {"CODEX_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID"} & os.environ.keys()
args = sys.argv[1:]
assert args[0] == "exec" and args[-1] == "-" and "--json" in args
assert "--dangerously-bypass-approvals-and-sandbox" not in args
resumed = args[1] == "resume"
session = args[2] if resumed else str(uuid.uuid4())
session_record = Path.home() / ("fixture-codex-" + session)
if resumed and (not session_record.exists() or os.environ.get("FACTORY_FIXTURE_UNAVAILABLE")):
    sys.exit(f"Error: thread/resume: thread/resume failed: no rollout found for thread id {session} (code -32600)")
if not resumed:
    session_record.touch(exist_ok=False)
with session_record.open("a") as turns:
    turns.write(".")
model = os.environ.get("FACTORY_OBSERVED_MODEL", args[args.index("--model") + 1])
effort = json.loads(args[args.index("-c") + 1].split("=", 1)[1])
prompt = sys.stdin.read()


def field(prefix):
    return next(line.removeprefix(prefix) for line in prompt.splitlines() if line.startswith(prefix))


report_path = Path(field("Assigned report path: "))
invocation = field("Current invocation ID: ")
role = field("Factory role: ")
print(json.dumps({"type": "thread.started", "thread_id": session, **({"model": model} if model else {}),
                  "reasoning_effort": os.environ.get("FACTORY_OBSERVED_EFFORT", effort)}), flush=True)
print(json.dumps({"type": "turn.started"}), flush=True)
if role == "builder":
    report = dict(summary="Builder fixture")
else:
    report = dict(verdict="pass", omissions=[], findings="Verifier fixture")
report.update(json.loads(os.environ.get("FACTORY_FIXTURE_REPORT_FIELDS", "{}")))
if not os.environ.get("FACTORY_FIXTURE_MISSING"):
    report_path.write_text(os.environ.get("FACTORY_FIXTURE_RESULT", json.dumps(report)))
if marker := os.environ.get("FACTORY_FIXTURE_PAUSE"):
    marker = Path(marker)
    marker.touch()
    deadline = time.monotonic() + 15
    while marker.exists() and time.monotonic() < deadline:
        time.sleep(.02)
# Codex prints the counts of the whole conversation, not of this turn.
print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 7 * session_record.stat().st_size}}), flush=True)
if os.environ.get("FACTORY_HOLD_LOCK"):
    # Keep the checkout lock held until the test releases it, so that the launcher cannot record this return.
    code = ("import fcntl, os, sys, time; lock = open('.agent/runs/.coordinator.lock', 'a'); "
            "fcntl.flock(lock, fcntl.LOCK_EX); print('locked', flush=True); deadline = time.monotonic() + 15\n"
            "while not os.path.exists(sys.argv[1]) and time.monotonic() < deadline: time.sleep(.01)")
    locker = subprocess.Popen([sys.executable, "-c", code, str(Path(__file__).with_name("release-lock"))],
                              stdout=subprocess.PIPE)
    assert locker.stdout.readline() == b"locked\n"
sys.exit(int(os.environ.get("FACTORY_FIXTURE_EXIT", 0)))
