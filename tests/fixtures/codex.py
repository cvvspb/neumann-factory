"""A process fixture for Codex exec and exec resume."""
import json
import os
from pathlib import Path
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
model = args[args.index("--model") + 1]
effort = json.loads(args[args.index("-c") + 1].split("=", 1)[1])
prompt = sys.stdin.read()


def field(prefix):
    return next(line.removeprefix(prefix) for line in prompt.splitlines() if line.startswith(prefix))


report_path = Path(field("Assigned report path: "))
invocation = field("Current invocation ID: ")
role = field("Factory role: ")
print(json.dumps({"type": "thread.started", "thread_id": session, "model": model,
                  "reasoning_effort": os.environ.get("FACTORY_OBSERVED_EFFORT", effort)}), flush=True)
print(json.dumps({"type": "turn.started"}), flush=True)
if role == "builder":
    report = dict(invocation_id=invocation, summary="Builder fixture", changes=[], checks=[],
                  requirement_references=["requirements.md"], unresolved_issues=[])
elif role == "observer":
    report = dict(invocation_id=invocation, observed_discrepancy="Observer fixture",
                  evidence_references=[], suspected_cause="", alternative_explanation="",
                  proposed_bounded_correction="", expected_check="", uncertainty="")
else:
    record = json.loads(Path(field("Run and evidence: ")).read_bytes())
    state = record["run"]
    latest = {check["check_id"]: check["id"] for check in record["evidence"]["checks"]}
    report = dict(verdict="pass", review_id=invocation, candidate_commit=state["candidate"]["commit"],
                  accepted_input_fingerprint=state["accepted_input_fingerprint"],
                  required_check_ids=state["required_check_ids"],
                  evidence_ids=[latest[key] for key in state["required_check_ids"] if key in latest],
                  omissions=[], requirement_references=["requirements.md"], findings="Verifier fixture")
report.update(json.loads(os.environ.get("FACTORY_FIXTURE_REPORT_FIELDS", "{}")))
if not os.environ.get("FACTORY_FIXTURE_MISSING"):
    report_path.write_text(os.environ.get("FACTORY_FIXTURE_RESULT", json.dumps(report)))
if marker := os.environ.get("FACTORY_FIXTURE_PAUSE"):
    marker = Path(marker)
    marker.touch()
    deadline = time.monotonic() + 15
    while marker.exists() and time.monotonic() < deadline:
        time.sleep(.02)
print(json.dumps({"type": "turn.completed"}), flush=True)
sys.exit(int(os.environ.get("FACTORY_FIXTURE_EXIT", 0)))
