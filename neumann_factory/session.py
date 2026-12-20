"""Prepare worker openings and preserve a local invocation's terminal capture."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

from . import claude, codex, tracing
from .common import (FACTORY_ROOT, FEEDBACK_CHAT_ENV, RUNTIME_IDENTITY_ENV, Refused,
                     atomic, digest, git, intact, local, now, read_intact, require, runtime_identity)
from .role import REVIEW_ROLES, ROLE_FIELDS, find_setting_mismatches, get_requested_settings, read_instructions

RUNTIMES = {"codex": codex, "claude-code": claude}


def assignment_identity(state):
    """Bind both launch and import to the same checkout, run and assignment attempt."""
    assignment = state["assignments"][-1]
    return {
        "project_id": state["project_id"],
        "project_root": state["checkout_root"],
        "run_id": state["run_id"],
        "assignment_id": assignment["id"],
        "attempt": assignment["attempt"],
        "assignment_sha256": assignment["sha256"],
        "original_assignment_sha256": state["assignments"][0]["sha256"],
    }


def verification_context(state):
    """Identify the integration and check results available to a Verifier at launch."""
    latest = {check["check_id"]: check["id"] for check in state["checks"]}
    return {
        "phase": state["phase"],
        "candidate": state["candidate"],
        "accepted_input_fingerprint": state["accepted_input_fingerprint"],
        "integration": sum(entry["event"] == "integrate" for entry in state["history"]),
        "checks": latest,
    }


def _last_report(state, role):
    return next((item for item in reversed(state["reports"]) if item["kind"] == role), {})



def coordinator_generation(state):
    return len(_coordinator_sessions(state))


def dispatch_context(state, role, checkout):
    context = {"identity": assignment_identity(state), "phase": state["phase"],
               "coordinator_generation": coordinator_generation(state)}
    if role in REVIEW_ROLES:
        context.update(verification=verification_context(state), checkout=checkout)
    return context


def capture_directory(invocation):
    return f"artifacts/{invocation['role']}-{invocation['id']}"


def capture_path(invocation):
    return capture_directory(invocation) + "/invocation.json"


def _coordinator_sessions(state):
    return [item for item in state["sessions"] if item["role"] == "coordinator"]


def session_identity(value):
    """Group alternate spellings of the same UUID without folding opaque runtime IDs."""
    try:
        return uuid.UUID(value)
    except ValueError:
        return value


def require_current_coordinator(state, *, identity=None):
    """Compare native threads first, falling back to independently known sessions."""
    runtime, session_id, thread_id = runtime_identity() if identity is None else identity
    coordinators = _coordinator_sessions(state)
    if runtime is None or not coordinators:
        return

    def relation(item):
        saved_thread = item.get("thread_id", "unknown")
        saved_session = session_identity(item["session_id"])
        saved_runtime = (item.get("observed") or item).get("runtime")
        if saved_runtime in {"codex", "claude-code"} and runtime != saved_runtime:
            return False
        if thread_id and saved_thread != "unknown":
            return thread_id == saved_thread
        if session_id and isinstance(saved_session, uuid.UUID):
            return str(saved_session) == session_id
        return None

    current = relation(coordinators[-1])
    displaced = any(relation(item) is True for item in coordinators[:-1])
    require(current is not False and not (current is None and displaced),
            f"Active run {state['run_id']} records a different Coordinator. "
            "Inspect with resume, then explicitly take over with resume --takeover.")


def record_coordinator(state):
    """Retain available native identity independently of the saved choices."""
    runtime, session_id, thread_id = runtime_identity()
    observations = {"runtime": runtime or "unknown", "model": "unknown", "effort": "unknown"}
    state["sessions"].append(_describe_launch(
        state, "coordinator", session_id or "unknown", observations, thread_id=thread_id or "unknown",
    ))


def _describe_launch(state, role, session_id, observations, **evidence):
    selection = state.get("role_settings", {}).get(role)
    metadata = {"role": role, "session_id": session_id, "at": now(), **evidence}
    assignment = state["assignments"][-1]
    if selection is not None:
        metadata.setdefault("assignment_id", assignment["id"])
        metadata.setdefault("attempt", assignment["attempt"])
    if selection is None:
        return {**metadata, "runtime": observations["runtime"], "model": observations["model"]}
    return {**metadata, "requested": get_requested_settings(selection), "observed": observations,
            "mismatches": find_setting_mismatches(selection, observations)}



def latest_session_problem(run, state, role):
    context = assignment_identity(state)
    producer = next((item for item in reversed(state["sessions"]) if item["role"] == role
                     and item.get("assignment_id") == context["assignment_id"]
                     and item.get("attempt") == context["attempt"]), None)
    return producer.get("return_problem") if producer else None


def find_producer_problem(run, state, metadata):
    producer = state["sessions"][metadata["session_index"]]
    identity = assignment_identity(state)
    if (producer["role"] != metadata["kind"]
            or any(producer.get(key) != identity[key] for key in ("assignment_id", "attempt"))):
        return "Report belongs to a previous assignment or attempt."
    if producer["role"] == "verifier" and producer["verification"] != verification_context(state):
        return "Verifier report does not match the current integrated candidate, inputs and checks."
    if not all(intact(run, item) for item in [producer["capture"], *producer["capture_outputs"]]):
        return f"Worker capture was altered or removed for {metadata['id']}."
    return None


def describe_settings(run, state):
    """Summarise the pinned roles and any current session problems for a handoff."""
    rows = []
    if state.get("role_settings"):
        rows += ["", "## Saved role settings", ""]
        for role, settings in state["role_settings"].items():
            values = ", ".join(f"{field} {settings[field]} ({settings['sources'][field]})" for field in ROLE_FIELDS)
            rows.append(f"- {role}: {values}")
            problem = latest_session_problem(run, state, role)
            if problem:
                rows.append(f"  - {problem}")
    return rows


def _build_worker_prompt(project, run, state, role_name, instructions, assignment, brief, reservation):
    dispatch_id = reservation["id"]
    report = local(run, capture_directory(reservation) + "/report.json")
    context = (
        f"Target checkout: {project}\nFactory checkout: {FACTORY_ROOT}\n"
        f"Pinned Factory revision: {state['framework_revision']}\n"
        f"Factory role: {role_name}\n"
        f"Run and evidence: {run / 'run.json'}\n"
        f"Original agreement: {run / state['assignments'][0]['path']}\n"
        f"Current execution brief: {run / state['assignments'][-1]['path']}\n"
        f"Current invocation ID: {dispatch_id}\n"
        f"Assigned report path: {report}\n"
        "Write your single JSON report at that exact path before ending this turn. "
        "The report is a claim. Keep your final chat response to a short status. "
        "Leave the Factory run state untouched.\n"
        "Read the original agreement and reconcile its authoritative references before acting. "
        "Follow the current assignment and any focused task within that agreement.\n"
    ).encode()
    if role_name == "verifier":
        assignment_record = state["assignments"][-1]
        verification = verification_context(state)
        checks = {name: verification["checks"].get(name) for name in state["required_check_ids"]}
        citations = {
            "required_check_ids": list(checks),
            "evidence_ids": [execution_id for execution_id in checks.values() if execution_id is not None],
        }
        outputs = {c["id"]: [str(run / path) for path in c["output_paths"]]
                   for c in state["checks"] if c["id"] in citations["evidence_ids"]}
        context += (
            f"Current review ID: {dispatch_id}\n"
            f"Assignment {assignment_record['id']}, attempt {assignment_record['attempt']}\n"
            f"Accepted input fingerprint: {verification['accepted_input_fingerprint']}\n"
            "Copy these two arrays into the matching fields of report.json. "
            "The first lists configured check IDs. The second lists the latest captured execution IDs.\n"
            f"Report check citations: {json.dumps(citations)}\n"
            f"Current required check results: {json.dumps(checks)}\n"
            f"Check capture paths: {json.dumps(outputs)}\n"
        ).encode()
        context += (b"Follow the recheck scenario procedure.\n" if reservation["resume_session"]
                    else b"Follow the initial independent review procedure.\n")
        previous = _last_report(state, "verifier")
        if previous:
            context += (f"Prior Verifier findings: {run / previous['path']}\n"
                        "On an initial review, consult earlier findings after deriving scenarios.\n").encode()
    elif role_name == "builder":
        current = state["assignments"][-1]
        context += (
            f"Assignment {current['id']}, attempt {current['attempt']}\n"
            "Inspect Git HEAD, status and relevant changes in this checkout before editing. "
            "Preserve work integrated since your last turn.\n"
        ).encode()
        previous = _last_report(state, "verifier")
        if previous:
            context += f"Prior Verifier findings: {run / previous['path']}\n".encode()
        if state["phase"] == "verifying":
            context += b"Preserve the pinned candidate. Use this invocation for investigation.\n"
    if brief is not None:
        task = brief
        if role_name == "builder":
            context += b"\nCoordinator's saved assignment\n\n" + assignment + b"\n"
    else:
        scope = (f"Apply the shared requirements and the duties assigned to your role ({role_name}). "
                 "Treat other roles' duties and skill references as context only.").encode()
        task = scope + b"\n\nCoordinator's saved assignment\n\n" + assignment
    return instructions + b"\n\n" + context + b"\nCurrent task\n\n" + task


def _review_diff(project, starting_commit, candidate_commit):
    require(isinstance(starting_commit, str) and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", starting_commit),
            "Invalid starting commit for the review diff.")
    diff = ("--no-optional-locks", "-c", "core.fsmonitor=false", "diff", "--no-ext-diff", "--no-textconv",
            "--no-color", "--submodule=short", "--ignore-submodules=none")
    if candidate_commit is not None:
        heading = f"Committed changes from run start {starting_commit} to pinned candidate {candidate_commit}\n\n"
        committed = git(project, *diff, starting_commit, candidate_commit, "--").stdout
        return heading.encode() + committed
    head = git(project, "rev-parse", "--verify", "HEAD").stdout.decode().strip()
    committed = git(project, *diff, starting_commit, head, "--").stdout
    working_tree = git(project, *diff, head, "--").stdout
    return (f"Committed changes from run start {starting_commit} to dispatch HEAD {head}\n\n".encode()
            + committed + b"\nTracked working-tree changes relative to dispatch HEAD\n\n" + working_tree)



def _worker_environment(runtime):
    env = os.environ.copy()
    for key in (*RUNTIME_IDENTITY_ENV, FEEDBACK_CHAT_ENV):
        env.pop(key, None)
    if runtime == "claude-code":
        for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                    "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK",
                    "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY"):
            env.pop(key, None)
        env["TRACE_TO_LANGSMITH"] = "false"
    return env


def _unique_fields(pairs):
    fields = dict(pairs)
    require(len(fields) == len(pairs), "Duplicate runtime stream field.")
    return fields


def _runtime_outcome(record, stdout, stderr):
    runtime = RUNTIMES[record["requested"]["runtime"]]
    try:
        events = [json.loads(line, object_pairs_hook=_unique_fields)
                  for line in stdout.splitlines() if line.strip()]
        if not all(isinstance(event, dict) for event in events):
            events = None
    except (ValueError, Refused):
        events = None
    return runtime.outcome(record, events, stderr)


def _artifact(run, path):
    relative = str(path.relative_to(run))
    path = local(run, relative)
    require(path.is_file(), f"Missing or invalid invocation file: {relative}")
    return {"path": relative, "sha256": digest(path.read_bytes())}


def _write_event(stream, identity, kind, timestamp, **details):
    stream.write(json.dumps({"event": kind, "timestamp": timestamp, **identity, **details}) + "\n")
    stream.flush()
    os.fsync(stream.fileno())


def capture_worker(project, run, state, assignment, brief, invocation, *,
                   startup, revalidate_return, worker_fds):
    """Run a reserved invocation and persist the terminal record before registration."""
    directory = local(run, capture_directory(invocation))
    role = invocation["role"]
    requested = invocation["requested"]
    runtime = requested["runtime"]
    resumed = invocation["resume_session"]
    worker_session = (resumed or str(uuid.uuid4())) if runtime == "claude-code" else resumed
    context = codex.coordinator_context()
    originator = context.pop("originator", None)
    identity = {**invocation["context"]["identity"], **context, "dispatch_id": invocation["id"],
                "capture_id": invocation["id"], "worker_role": role, "resumed": bool(resumed)}
    if runtime == "claude-code":
        identity["claude_session_id"] = worker_session
    record = {**identity, "requested": requested, "launch_context": invocation["context"],
              "resume_session": resumed, "started_at": now(), "finished_at": None, "exit_status": None,
              "stdout": "stdout.jsonl", "stderr": "stderr.log", "prompt": "prompt.md",
              "events": "events.jsonl"}
    if invocation["fallback_from"]:
        record["fallback_from"] = invocation["fallback_from"]
    instructions = read_instructions(run, state, role)
    prompt = _build_worker_prompt(project, run, state, role, instructions, assignment, brief, invocation)
    if role in REVIEW_ROLES:
        candidate = state["candidate"]
        commit = candidate["commit"] if candidate else None
        review = directory / "review.diff"
        atomic(review, _review_diff(project, state["starting_commit"], commit))
        heading = f"Pinned candidate: {commit}\n" if commit else ""
        prompt = f"{heading}Git changes captured at dispatch: {review}\n\n".encode() + prompt
    atomic(directory / "prompt.md", prompt)
    atomic(directory / "invocation.json", json.dumps(record, indent=2).encode() + b"\n")

    env = _worker_environment(runtime)
    command = (claude.command(requested, worker_session, bool(resumed)) if runtime == "claude-code"
               else codex.command(requested, resumed))
    plugin = tracing.tracing_plugin(project, run)
    trace_env = None
    if plugin == "langsmith":
        try:
            options, trace_env, env, trace_record, trace_identity = tracing.prepare_langsmith(
                project, directory, record, env, originator)
            command.extend(options)
            identity.update(trace_identity)
            record.update(trace_record, **trace_identity)
        except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired, Refused) as error:
            print(f"LangSmith tracing unavailable for this dispatch: {error}", file=sys.stderr)
            plugin = None

    started = time.monotonic()
    with (directory / "events.jsonl").open("x", encoding="utf-8") as events:
        _write_event(events, identity, "worker_dispatched", record["started_at"], launcher_cwd=str(Path.cwd()))
        if plugin:
            tracing.notify_worker(project, plugin, directory, record, "worker_dispatched", trace_env)
        with (directory / "stdout.jsonl").open("xb") as out, (directory / "stderr.log").open("xb") as err:
            try:
                if runtime == "claude-code":
                    description = f"{role} Claude Code with model {requested['model']} and effort {requested['effort']}"
                    claude.prepare(project, env, description)
                with startup():
                    process = subprocess.Popen(command, cwd=project, env=env, stdin=subprocess.PIPE,
                                               stdout=out, stderr=err, pass_fds=worker_fds)
                with process:
                    process.communicate(prompt)
                record["exit_status"] = process.returncode
            except (OSError, Refused, subprocess.TimeoutExpired, ValueError) as error:
                record["launch_error"] = str(error)
            except KeyboardInterrupt:
                record["interrupted"] = True
                # Popen's context does not wait to completion on KeyboardInterrupt.
                if "process" in locals():
                    process.kill()
                    process.wait()
        if role in REVIEW_ROLES:
            try:
                revalidate_return()
            except (OSError, ValueError, TypeError, KeyError, Refused) as error:
                record["review_problem"] = str(error) or "Review revalidation was incomplete."
        record.update(finished_at=now(), duration_ms=round((time.monotonic() - started) * 1000))
        stdout, stderr = ((directory / name).read_bytes() for name in ("stdout.jsonl", "stderr.log"))
        record.update(_runtime_outcome(record, stdout, stderr))
        record["mismatches"] = find_setting_mismatches(requested, record["observed"])
        report_path = directory / "report.json"
        if report_path.exists() or report_path.is_symlink():
            try:
                record["report"] = _artifact(run, report_path)
            except (OSError, Refused) as error:
                record["report_problem"] = str(error)
        outcome = {key: record[key] for key in ("exit_status", "duration_ms", "launch_error",
                                               "interrupted", "review_problem") if key in record}
        _write_event(events, identity, "worker_outcome", record["finished_at"],
                     invocation_record=capture_path(invocation), **outcome)

    names = ["prompt.md", "events.jsonl", "stdout.jsonl", "stderr.log"]
    if role in REVIEW_ROLES:
        names.append("review.diff")
    record["capture_outputs"] = [_artifact(run, directory / name) for name in names]
    atomic(directory / "invocation.json", json.dumps(record, indent=2).encode() + b"\n")
    return record, plugin, trace_env


def read_terminal(run, invocation):
    """Validate a finished invocation against its reservation and original capture."""
    relative = capture_path(invocation)
    raw = local(run, relative).read_bytes()
    record = json.loads(raw, object_pairs_hook=_unique_fields)
    expected = {**invocation["context"]["identity"], "dispatch_id": invocation["id"],
                "capture_id": invocation["id"], "worker_role": invocation["role"],
                "requested": invocation["requested"], "launch_context": invocation["context"],
                "resume_session": invocation["resume_session"],
                "resumed": bool(invocation["resume_session"])}
    status = record.get("exit_status")
    require(all(record.get(key) == value for key, value in expected.items())
            and isinstance(record.get("finished_at"), str) and record["finished_at"]
            and (type(status) is int or (status is None and (record.get("launch_error") or record.get("interrupted")))),
            "No trustworthy terminal outcome for this reservation.")
    directory = capture_directory(invocation)
    names = ["prompt.md", "events.jsonl", "stdout.jsonl", "stderr.log"]
    if invocation["role"] in REVIEW_ROLES:
        names.append("review.diff")
    artifacts = record["capture_outputs"]
    require([item["path"] for item in artifacts] == [directory + "/" + name for name in names],
            "Terminal capture has unexpected output paths.")
    outputs = dict(zip(names, (read_intact(run, item) for item in artifacts)))
    require(all(data is not None for data in outputs.values()), "Capture output altered or missing.")
    first, last = map(json.loads, outputs["events.jsonl"].splitlines())
    identity = (*invocation["context"]["identity"], "dispatch_id", "capture_id", "worker_role", "resumed",
                "claude_session_id", "coordinator_chat_id", "coordinator_turn_id")
    require(first["event"] == "worker_dispatched" and last["event"] == "worker_outcome"
            and all(event.get(key) == record.get(key) for event in (first, last) for key in identity)
            and first.get("timestamp") == record["started_at"]
            and last.get("invocation_record") == relative and last.get("timestamp") == record["finished_at"]
            and all(last.get(key) == record.get(key) for key in
                    ("exit_status", "duration_ms", "launch_error", "interrupted", "review_problem")),
            "Capture lifecycle disagrees with its terminal record.")
    observed = _runtime_outcome(record, outputs["stdout.jsonl"], outputs["stderr.log"])
    require(all(record.get(key) == value for key, value in observed.items())
            and record.get("mismatches") == find_setting_mismatches(record["requested"], observed["observed"]),
            "Capture observations disagree with the runtime output.")
    return record, {"path": relative, "sha256": digest(raw)}


def terminal_problem(record):
    if record.get("launch_error"):
        return record["launch_error"]
    if record.get("interrupted"):
        return "Worker execution was interrupted."
    if record["exit_status"] != 0:
        return f"Worker returned exit status {record['exit_status']}."
    if record["mismatches"]:
        return "Worker reported a settings mismatch: " + ", ".join(record["mismatches"])
    if record.get("review_problem"):
        return record["review_problem"]
    if not record["runtime_success"]:
        return "Expected one successful terminal turn from the addressed worker."
    return record.get("report_problem")
