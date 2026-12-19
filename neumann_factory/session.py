"""Launch and capture workers, record observations and link reports to the producing session."""
import json
import uuid

from . import claude
from .common import FACTORY_ROOT, Refused, digest, intact, local, now, require, runtime_identity, slug
from .role import (
    REPORT_ROLES, ROLE_FIELDS, find_setting_mismatches, get_requested_settings,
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


def dispatch_context(state, role, checkout):
    context = {"identity": _capture_identity(state), "phase": state["phase"]}
    if role in {"verifier", "observer"}:
        context.update(verification=_verification_context(state), checkout=checkout)
    if role == "verifier":
        # The active verdict can be cleared. Recorded sessions keep the launch guard monotonic.
        context["active_verifier"] = state["active_verifier"]
        context["verifier_sessions"] = sum(item["role"] == "verifier" for item in state["sessions"])
        context["coordinator_generation"] = len(_native_coordinator_sessions(state))
    return context


def dispatch_worker(project, run, state, assignment, worker, brief_path, *, revalidate, revalidate_return, finalize, context):
    """Launch the selected worker and reconcile its finished capture."""
    role_name, role_settings = worker
    instructions = read_instructions(run, state, role_name)
    prompt = _build_worker_prompt(project, run, state, role_name, instructions, assignment, brief_path)
    return claude.capture(project, run, role_name=role_name, role_settings=role_settings,
                          prompt=prompt, identity=_capture_identity(state), starting_commit=state["starting_commit"],
                          candidate=state["candidate"], revalidate=revalidate, revalidate_return=revalidate_return,
                          finalize=finalize,
                          verification=context.get("verification") if role_name == "verifier" else None, launch_context=context)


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
    if role in REPORT_ROLES or selection is not None:
        metadata.setdefault("assignment_id", assignment["id"])
        metadata.setdefault("attempt", assignment["attempt"])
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


def _native_coordinator_sessions(state):
    return [item for item in _list_attempt_sessions(state, "coordinator") if not item.get("capture")]


def session_identity(value):
    """Group alternate spellings of the same UUID without folding opaque runtime IDs."""
    try:
        return uuid.UUID(value)
    except ValueError:
        return value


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
        identity = session_identity(session_id)
        related = [item for item in state["sessions"] if item["role"] == role
                   and item.get("thread_id", "unknown") == "unknown"
                   and session_identity(item["session_id"]) == identity]
    if session not in related:
        related.append(session)
    for item in related:
        # An interactive Coordinator reports observations. Captured dispatches must match their launch.
        if item.get("mismatches") and (role != "coordinator" or item.get("capture")):
            return f"{label} reported a settings mismatch: " + "; ".join(item["mismatches"])
        if item.get("launch_failure"):
            return f"{label} failed with settings {item.get('requested', 'unknown')}: {item['launch_failure']}"
        if item.get("review_problem"):
            return f"{label} review became invalid: {item['review_problem']}"
        if item.get("return_problem"):
            return f"{label} return was refused: {item['return_problem']}"
        if item.get("capture") and not all(intact(run, artifact) for artifact in
                                           [item["capture"], *item["capture_outputs"]]):
            return f"{label} capture was altered or removed."
    if for_report and role == "verifier":
        current = _verification_context(state)
        for item in related:
            launch = item.get("verification")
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


def require_current_coordinator(state, *, identity=None):
    """Compare native threads first, falling back to independently known sessions."""
    runtime, session_id, thread_id = runtime_identity() if identity is None else identity
    coordinators = _native_coordinator_sessions(state)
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


def require_capture_coordinator(state, capture):
    """Check the owner and ownership generation before registering a Verifier capture."""
    identity = capture.get("coordinator_identity")
    if identity is None and (thread_id := capture.get("coordinator_chat_id")):
        identity = ("codex", None, thread_id)
    if identity is not None:
        try:
            require_current_coordinator(state, identity=identity)
        except Refused as error:
            raise Refused("Capture is stale: it was launched by a different Coordinator.") from error
    require(capture["launch_context"].get("coordinator_generation") == len(_native_coordinator_sessions(state)),
            "Capture is stale: Coordinator ownership changed after launch.")


def record_coordinator(state):
    """Retain available native identity independently of the saved choices."""
    runtime, session_id, thread_id = runtime_identity()
    observations = {"runtime": runtime or "unknown", "model": "unknown", "effort": "unknown"}
    state["sessions"].append(_describe_launch(
        state, "coordinator", session_id or "unknown", observations, thread_id=thread_id or "unknown",
    ))


def claimed_identity(report, supplied):
    """Resolve optional native identity without treating report claims as observations."""
    nested = report.get("session")
    values = [supplied, report.get("session_id"), nested.get("session_id") if isinstance(nested, dict) else None]
    require(supplied is None or supplied != "unknown", "--session-id requires a concrete runtime session ID.")
    claims = [slug(value) for value in values if value not in (None, "unknown")]
    identities = {session_identity(value) for value in claims}
    require(len(identities) <= 1, "Conflicting report session IDs.")
    return claims[0] if claims else None


def capture_path(session_id):
    return f"artifacts/claude-{session_id}/invocation.json"


def read_capture(run, state, session_id):
    """Read a finished capture from its exact identity and validate its saved output."""
    relative = capture_path(session_id)
    raw = local(run, relative).read_bytes()
    capture = json.loads(raw)
    require(capture["claude_session_id"] == session_id and capture.get("finished_at")
            and all(capture.get(key) == state[value] for key, value in
                    (("project_id", "project_id"), ("project_root", "checkout_root"), ("run_id", "run_id"))),
            "Capture must be finished and belong to this checkout and run.")
    require(type(capture.get("attempt")) is int and any(
        capture.get("assignment_id") == assignment["id"]
        and capture.get("assignment_sha256") == assignment["sha256"]
        and 1 <= capture["attempt"] <= assignment["attempt"] for assignment in state["assignments"]
    ), "Capture has invalid assignment provenance.")
    role = capture["worker_role"]
    selection = state.get("role_settings", {}).get(role)
    require((selection is None and "role_settings" not in state and "requested" not in capture)
            or (selection and selection["runtime"] == "claude-code"
                and capture.get("requested") == get_requested_settings(selection)),
            f"{role}: capture does not apply the saved Claude Code selection.")
    values = capture["observed"]
    require(isinstance(values, dict) and values.keys() == set(ROLE_FIELDS) and
            all(isinstance(value, str) and value for value in values.values()),
            f"{role}: capture has invalid observations.")
    outputs = capture["capture_outputs"]
    require({item["path"] for item in outputs} <= {
        f"artifacts/claude-{session_id}/stdout.jsonl", f"artifacts/claude-{session_id}/stderr.log"
    } and all(intact(run, item) for item in outputs), "Capture output altered or missing.")
    evidence = {
        "capture": {"path": relative, "sha256": digest(raw)}, "capture_outputs": outputs,
        "assignment_id": capture["assignment_id"], "attempt": capture["attempt"],
    }
    if role == "verifier":
        evidence["verification"] = capture.get("verification")
    if capture.get("review_problem"):
        evidence["review_problem"] = capture["review_problem"]
    if capture["exit_status"] != 0:
        failure = capture.get("launch_error") or (
            "interrupted" if capture.get("interrupted") else f"exit status {capture['exit_status']}"
        )
        evidence["launch_failure"] = failure + f". See artifacts/claude-{session_id}/stderr.log"
    producer = _describe_launch(state, role, session_id, values, **evidence)
    return producer, capture


def captured_report(run, capture, producer):
    """Require a single final result from the exact reporting worker."""
    session_id = capture["claude_session_id"]
    paths = {artifact["path"] for artifact in producer["capture_outputs"]}
    path = f"artifacts/claude-{session_id}/stdout.jsonl"
    require(path in paths and len(paths) == 2, "Capture is missing worker output.")
    raw = local(run, path).read_bytes()
    require(digest(raw) == next(item["sha256"] for item in producer["capture_outputs"] if item["path"] == path),
            "Capture stdout was altered.")

    def unique_fields(pairs):
        event = dict(pairs)
        require(len(event) == len(pairs), "Duplicate Claude stream field.")
        return event

    events = [json.loads(line, object_pairs_hook=unique_fields) for line in raw.splitlines() if line.strip()]
    require(all(isinstance(event, dict) for event in events), "Invalid Claude stream output.")
    results = [event for event in events if event.get("type") == "result"]
    require(len(results) == 1 and results[0] is events[-1] and results[0].get("session_id") == session_id,
            "Expected a single final result from the captured Claude session.")
    result = results[0]
    require(not result.get("is_error") and result.get("subtype", "success") == "success"
            and isinstance(result.get("result"), str) and result["result"].strip(),
            "Claude did not return a successful nonempty report.")
    require(capture["observed"] == claude.role_observations(events, capture),
            "Capture observations differ from stdout.")
    return result["result"].encode()


def find_session(state, session_id):
    identity = session_identity(session_id)
    return next((item for item in state["sessions"] if session_identity(item["session_id"]) == identity
                 or session_identity(item.get("thread_id", "unknown")) == identity), None)


def pending_capture(run, state, role):
    """Find an unregistered invocation that makes an anonymous return ambiguous."""
    stored = {item["session_id"] for item in state["sessions"]}
    identity = _capture_identity(state)
    for path in local(run, "artifacts").glob("claude-*/invocation.json"):
        session_id = path.parent.name.removeprefix("claude-")
        if session_id in stored:
            continue
        capture = json.loads(local(run, capture_path(session_id)).read_bytes())
        if capture.get("worker_role") == role and all(capture.get(key) == value for key, value in identity.items()):
            return session_id
    return None


def native_producer(state, role, session_id):
    return _describe_launch(
        state, role, session_id or "unknown", {field: "unknown" for field in ROLE_FIELDS},
        **({"verification": _verification_context(state)} if role == "verifier" else {}),
    )


def require_current_producer(run, state, producer, role):
    assignment = state["assignments"][-1]
    require(producer["role"] == role, "Report session belongs to a different role.")
    require((producer.get("assignment_id"), producer.get("attempt")) == (assignment["id"], assignment["attempt"]),
            "Report session belongs to a previous assignment or attempt.")
    problem = _find_session_problem(run, state, producer, for_report=True)
    require(not problem, problem)


def find_producer_problem(run, state, metadata):
    """Recheck the recorded producer, including applicable verification context."""
    producer = state["sessions"][metadata["session_index"]]
    try:
        require_current_producer(run, state, producer, metadata["kind"])
    except Refused as error:
        return str(error)
    return None


def latest_session_problem(run, state, role):
    """Inspect the latest recorded session for this role and assignment attempt."""
    return _find_session_problem(run, state, find_latest_session(state, role))


def attempt_session_problem(run, state, role):
    for item in reversed(_list_attempt_sessions(state, role)):
        problem = _find_session_problem(run, state, item)
        if problem:
            return problem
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
