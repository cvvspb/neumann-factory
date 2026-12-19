"""Launch and capture workers, record observations and link reports to the producing session."""
import json
from pathlib import Path
import uuid

from . import claude
from .common import FACTORY_ROOT, Refused, digest, intact, local, now, require, runtime_identity, slug
from .role import (
    ROLE_FIELDS, find_setting_mismatches, get_observed_settings, get_requested_settings,
    read_instructions,
)


def _capture_identity(state):
    """Bind both launch and import to the same checkout, run and assignment attempt."""
    assignment = state["assignments"][-1]
    return {
        "project_id": state["project_id"],
        "project_root": state["checkout_root"],
        "run_id": state["run_id"],
        "assignment_id": assignment["id"],
        "attempt": assignment["attempt"],
        "assignment_sha256": assignment["sha256"],
    }


def _verification_context(state):
    """Identify the integration and check results available to a Verifier at launch."""
    latest = {check["check_id"]: check["id"] for check in state["checks"]}
    return {
        "phase": state["phase"],
        "candidate": state["candidate"],
        "accepted_input_fingerprint": state["accepted_input_fingerprint"],
        "integration": sum(entry["event"] == "integrate" for entry in state["history"]),
        "checks": latest,
    }


def dispatch_worker(project, run, state, assignment, worker, brief_path, *, revalidate_review):
    """Launch the selected worker and leave its finished capture for explicit import."""
    role_name, role_settings = worker
    instructions = read_instructions(run, state, role_name)
    prompt = _build_worker_prompt(project, run, state, role_name, instructions, assignment, brief_path)
    return claude.capture(project, run, role_name=role_name, role_settings=role_settings,
                          prompt=prompt, identity=_capture_identity(state), starting_commit=state["starting_commit"],
                          candidate=state["candidate"], revalidate_review=revalidate_review,
                          verification=_verification_context(state) if role_name == "verifier" else None)


def _build_worker_prompt(project, run, state, role_name, instructions, assignment, brief_path):
    context = (
        f"Target checkout: {project}\nFactory checkout: {FACTORY_ROOT}\n"
        f"Pinned Factory revision: {state['framework_revision']}\n"
        f"Factory role: {role_name}\n"
        f"Run and evidence: {run / 'run.json'}\n"
        f"Accepted project inputs: {', '.join([state['change'], *state.get('binding_files', [])])}\n"
    ).encode()
    if brief_path:
        task = brief_path.read_bytes()
        require(task.strip(), "An explicit worker brief must contain a task.")
    else:
        scope = (f"Apply the shared requirements and the duties assigned to your role ({role_name}). "
                 "Treat other roles' duties and skill references as context only.").encode()
        task = scope + b"\n\nCoordinator's saved assignment\n\n" + assignment
    return instructions + b"\n\n" + context + b"\nCurrent task\n\n" + task


def _describe_launch(state, role, session_id, observations, **evidence):
    selection = state.get("role_settings", {}).get(role)
    metadata = {"role": role, "session_id": session_id, "at": now(), **evidence}
    assignment = state["assignments"][-1]
    if selection is not None or role == "builder":
        metadata.update(assignment_id=assignment["id"], attempt=assignment["attempt"])
    if selection is None:
        return {**metadata, "runtime": observations["runtime"], "model": observations["model"]}
    return {**metadata, "requested": get_requested_settings(selection), "observed": observations,
            "mismatches": find_setting_mismatches(selection, observations)}


def _list_attempt_sessions(state, role):
    assignment = state["assignments"][-1]
    return [session for session in state["sessions"] if session["role"] == role and
            (role == "coordinator" or (session.get("assignment_id"), session.get("attempt")) ==
             (assignment["id"], assignment["attempt"]))]


def find_latest_session(state, role):
    sessions = _list_attempt_sessions(state, role)
    return sessions[-1] if sessions else None


def _session_key(session_id):
    """Group UUID spellings for worker provenance, preserving opaque IDs."""
    if session_id is not None:
        try:
            return str(uuid.UUID(session_id.lower()))
        except ValueError:
            pass
    return session_id


def _require_current_builder(state, session_id):
    if not session_id.strip() or session_id == "unknown":
        return
    assignment = state["assignments"][-1]
    current = (assignment["id"], assignment["attempt"])
    # Older observations without a binding could only be current if the run never advanced.
    unbound = current if state["run_repairs"] == 0 else (None, None)
    identity = _session_key(session_id)
    require(not any(item["role"] == "builder" and _session_key(item["session_id"]) == identity
                    and (item.get("assignment_id", unbound[0]), item.get("attempt", unbound[1])) != current
                    for item in state["sessions"]),
            f"Builder session {session_id} was already recorded outside the current assignment attempt. "
            "Use the session ID of the current Builder.")


def _find_session_problem(run, state, session, *, for_report=False):
    if session is None:
        return None
    role, session_id = session["role"], session["session_id"]
    thread_id = session.get("thread_id", "unknown")
    label = f"{role} session {session_id}"
    related = [session]
    if thread_id != "unknown":
        label = f"{role} thread {thread_id}"
        related = [item for item in state["sessions"] if item["role"] == role and item.get("thread_id") == thread_id]
    elif session_id != "unknown":
        identity = _session_key(session_id)
        related = [item for item in state["sessions"] if item["role"] == role
                   and item.get("thread_id", "unknown") == "unknown"
                   and _session_key(item["session_id"]) == identity]
    for item in related:
        # An interactive Coordinator reports observations. Captured dispatches must match their launch.
        if item.get("mismatches") and (role != "coordinator" or item.get("capture")):
            return f"{label} reported a settings mismatch: " + "; ".join(item["mismatches"])
        if item.get("launch_failure"):
            return f"{label} failed with settings {item['requested']}: {item['launch_failure']}"
        if item.get("review_problem"):
            return f"{label} review became invalid: {item['review_problem']}"
        if item.get("capture") and not intact(run, item["capture"]):
            return f"{label} capture was altered or removed."
    if for_report and role == "verifier":
        current = _verification_context(state)
        for item in related:
            launch = item.get("verification")
            if launch is None and not item.get("capture"):
                continue
            if (launch != current or current["phase"] != "verifying" or current["candidate"] is None
                    or item.get("assignment_id") != state["assignments"][-1]["id"]
                    or item.get("attempt") != state["assignments"][-1]["attempt"]):
                return (f"{label} does not match the current integrated candidate, inputs and check results "
                        "at verification launch. Obtain a fresh Verifier review.")
    return None


def require_coordinator_session(run, state):
    """Refuse a state change if the latest Coordinator session has an unresolved problem."""
    problem = latest_session_problem(run, state, "coordinator")
    if problem:
        raise Refused(problem + " Record a fresh Coordinator using the saved settings.")


def require_current_coordinator(state):
    """Compare native threads first, falling back to independently known sessions."""
    runtime, session_id, thread_id = runtime_identity()
    current = find_latest_session(state, "coordinator")
    if runtime is None or current is None:
        return
    saved_thread = current.get("thread_id", "unknown")
    saved_runtime = (current.get("observed") or current).get("runtime")
    try:
        saved_session = str(uuid.UUID(current["session_id"]))
    except ValueError:
        saved_session = None
    if saved_runtime in {"codex", "claude-code"} and runtime != saved_runtime and (
        saved_thread != "unknown" or saved_session
    ):
        different = True
    elif thread_id and saved_thread != "unknown":
        different = thread_id != saved_thread
    elif session_id and saved_session:
        different = saved_session not in (session_id, thread_id)
    else:
        return
    require(not different, f"Active run {state['run_id']} records a different Coordinator. "
            "Inspect the handoff with resume, then explicitly take over with "
            "checkpoint --session-role coordinator.")


def _import_session(run, state, args):
    path = args.session_capture
    if path:
        require(not args.session_role and not args.launch_failure and args.session_id == "unknown" and
                all(value == "unknown" for value in get_observed_settings(args).values()),
                "A captured session supplies its own role, session ID and observations.")
        require(path.absolute().is_relative_to(run), "Capture must be in this run's artifacts.")
        relative = str(path.absolute().relative_to(run))
        raw = local(run, relative).read_bytes()
        capture = json.loads(raw)
        session_id = slug(capture["claude_session_id"])
        require(relative == f"artifacts/claude-{session_id}/invocation.json",
                "Use a Claude invocation.json from this run's artifacts.")
        require(capture.get("finished_at") and
                all(capture.get(key) == value for key, value in _capture_identity(state).items()),
                "Capture must be finished and belong to the current run, assignment and attempt.")
        role = capture["worker_role"]
        selection = state.get("role_settings", {}).get(role)
        require(selection is not None and selection["runtime"] == "claude-code"
                and capture.get("requested") == get_requested_settings(selection),
                f"{role}: capture does not apply the saved Claude Code selection.")
        values = capture["observed"]
        require(isinstance(values, dict) and values.keys() == set(ROLE_FIELDS) and
                all(isinstance(value, str) and value for value in values.values()),
                f"{role}: capture has invalid observations.")
        evidence = {"capture": {"path": relative, "sha256": digest(raw)}}
        if role == "verifier":
            evidence["verification"] = capture.get("verification")
        if capture.get("review_problem"):
            evidence["review_problem"] = capture["review_problem"]
        if capture["exit_status"] != 0:
            failure = capture.get("launch_error") or (
                "interrupted" if capture.get("interrupted") else f"exit status {capture['exit_status']}"
            )
            evidence["launch_failure"] = failure + ". See " + str(Path(relative).with_name("stderr.log"))
        return _describe_launch(state, role, session_id, values, **evidence)
    if args.session_role:
        evidence = {"launch_failure": args.launch_failure} if args.launch_failure and state.get("role_settings") else {}
        observed = get_observed_settings(args)
        observed_id = args.session_id
        if args.session_role == "verifier":
            evidence["verification"] = _verification_context(state)
        if args.session_role == "coordinator":
            runtime, session_id, thread_id = runtime_identity()
            if runtime and args.runtime in ("unknown", runtime) and args.session_id.lower() in (
                "unknown", session_id, thread_id,
            ):
                observed["runtime"] = runtime
                if observed_id.lower() == "unknown":
                    observed_id = session_id or observed_id
                if thread_id:
                    evidence["thread_id"] = thread_id
        return _describe_launch(state, args.session_role, observed_id, observed, **evidence)
    require(not args.launch_failure, "--launch-failure requires --session-role.")
    return None


def _resolve_producer(state, role, imported, session_id, report):
    if not state.get("role_settings"):
        require(session_id is None, "--report-session-id requires saved role settings.")
        return None
    supplied = report.get("session")
    nested_id = supplied.get("session_id") if isinstance(supplied, dict) else None
    claims = [claim for claim in (report.get("session_id"), nested_id) if claim not in (None, "unknown")]
    require(all(isinstance(claim, str) and claim for claim in claims),
            "Verifier report session IDs must be concrete IDs or unknown.")
    require(len(set(claims)) <= 1, "Verifier report contains conflicting session IDs.")
    claimed_id = claims[0] if claims else None
    require(session_id is None or session_id and session_id != "unknown",
            "--report-session-id requires a concrete runtime session ID.")
    require(session_id is None or claimed_id is None or claimed_id == session_id,
            "Verifier report session ID differs from --report-session-id.")
    producer_id = session_id or claimed_id
    producer_key = _session_key(producer_id)
    sessions = _list_attempt_sessions(state, role)
    prior_mismatch = any(entry.get("mismatches") for entry in sessions[:-1])
    if imported is not None:
        imported_id = imported["session_id"]
        require(producer_id is None or producer_key == _session_key(imported_id),
                "Report session ID differs from the imported session.")
        require(not prior_mismatch or imported_id.strip() and imported_id != "unknown",
                f"A {role} session reported a settings mismatch in this assignment attempt. "
                "Import the report with a concrete --session-id or a capture from the producing session.")
        return imported
    if producer_id is not None:
        producer = next((entry for entry in reversed(sessions)
                         if _session_key(entry["session_id"]) == producer_key), None)
        require(producer is not None,
                f"Report session {producer_id} has no recorded {role} session in this assignment attempt.")
        return producer
    latest = sessions[-1] if sessions else None
    if latest is not None and not latest.get("mismatches"):
        require(not prior_mismatch,
                f"A {role} session reported a settings mismatch in this assignment attempt. "
                "Supply --report-session-id for the producing session or import its evidence with the report.")
    return latest


def record_coordinator(state):
    """Retain the initial Coordinator's native identity and any settings mismatch."""
    runtime, session_id, thread_id = runtime_identity()
    observations = {"runtime": runtime or "unknown", "model": "unknown", "effort": "unknown"}
    state["sessions"].append(_describe_launch(
        state, "coordinator", session_id or "unknown", observations, thread_id=thread_id or "unknown",
    ))


def record_launch(run, state, request, *, expected_role=None):
    """Append a native observation or finished capture before evaluating that session."""
    session = _import_session(run, state, request)
    if session:
        require(expected_role is None or session["role"] == expected_role,
                f"This operation requires a {expected_role} session.")
        if session["role"] == "builder":
            _require_current_builder(state, session["session_id"])
        state["sessions"].append(session)
    return session, _find_session_problem(run, state, session)


def identify_producer(run, state, role, imported, session_id, report):
    """Return the session reference to store with a report and any reason to refuse it."""
    session = _resolve_producer(state, role, imported, session_id, report)
    if session is None:
        return None, None
    if role == "builder" and session is not imported:
        _require_current_builder(state, session["session_id"])
    index = next(i for i, item in enumerate(state["sessions"]) if item is session)
    problem = _find_session_problem(run, state, session, for_report=True)
    if not problem and role == "verifier" and session.get("verification"):
        launch = session["verification"]
        if (report["candidate_commit"] != launch["candidate"]["commit"]
                or report["accepted_input_fingerprint"] != launch["accepted_input_fingerprint"]):
            problem = "Verifier report candidate or accepted inputs differ from its launch."
    return index, problem


def find_producer_problem(run, state, metadata):
    """Recheck the recorded producer, including related launches and capture integrity."""
    if "session_index" in metadata:
        return _find_session_problem(run, state, state["sessions"][metadata["session_index"]], for_report=True)
    return None


def latest_session_problem(run, state, role):
    """Inspect the latest recorded session for this role and assignment attempt."""
    return _find_session_problem(run, state, find_latest_session(state, role))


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
