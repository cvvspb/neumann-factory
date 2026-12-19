"""Coordinate one bounded run. The Coordinator is the only writer of run state."""
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import uuid

from . import role, session
from .common import TERMINAL, Refused, atomic, digest, intact, local, now, read_json, require, slug
from .evidence import Evidence, has_unfinished_checks, valid_check_observation, valid_check_status
from .project import (
    AGREEMENT_ROLES, CHECK_DIRECTORY_PROBLEM, _read_commit_file, check_directory_problems, fingerprint_inputs,
    read_candidate, read_inputs, read_pinned_helper,
    read_project_configuration, read_project_inputs, read_run_configuration,
    require_committed_agreement, require_committed_document_changes,
    resolve_commit, save_snapshot, select_framework_revision, validate_config, verify_dispatch_sources, verify_run_storage,
)
from .tracing import observe_run

PHASES = {"building", "verifying", *TERMINAL}
MAX_RUN_REPAIRS = 10
RUN_LIMIT = "The run-wide repair limit is exhausted. Seek a human scope decision before replacement work."
UNFINISHED_CHECKS = ("Unfinished checks need investigation. Account for their effects, workers and descendants. "
                     "After they stop, explicitly retry integrate on the clean pin or cancel.")
CANDIDATE_DRIFT = "Pinned candidate HEAD or working-tree contents changed."
DOCUMENT_DRIFT = "Project guide inputs differ from the pinned verification inputs."
GUIDE_PROBLEMS = ("Missing configured project guide: ", "Unavailable configured project guide: ")
BUILDER_ACTIVE = "Another Builder is active in this checkout. Account for the worker and its edits before continuing."


@contextmanager
def lock_checkout(root):
    """Serialise selection and run-state writes within one checkout."""
    verify_run_storage(root)
    directory = local(root, ".agent/runs")
    directory.mkdir(parents=True, exist_ok=True)
    lock_path = local(directory, ".coordinator.lock")
    require(not lock_path.exists() or lock_path.is_file(), "Invalid Coordinator lock: " + str(lock_path))
    with lock_path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused("Another helper is active. Inspect its worker; do not assume it has stopped.")
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


@contextmanager
def lock_builder(root):
    """Keep Builder dispatch exclusive, including if its launcher disappears."""
    path = local(root, ".agent/runs/.builder.lock")
    require(not path.exists() or path.is_file(), "Invalid Builder lock: " + str(path))
    with path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused(BUILDER_ACTIVE)
        # A worker inherits this descriptor. Closing the launcher's copy
        # must not release the lock while the worker still has its copy.
        yield (lock.fileno(),)


def load_run(root, run_id):
    """Load a run for reading and check that it belongs to this checkout."""
    run = local(root, ".agent/runs/" + slug(run_id))
    record = local(run, "run.json")
    require(record.is_file(), "Missing or invalid run record: " + str(record))
    try:
        state = read_json(record)
    except ValueError as error:
        raise Refused(f"Invalid run record {record}: {error}") from error
    require(isinstance(state, dict) and state.get("run_id") == run_id, "Invalid run record: " + str(record))
    require(state.get("checkout_root") == str(root), "Run belongs to another checkout. Inspect " + str(record))
    invalid = "Incomplete or invalid run record: " + str(record)
    phase = state.get("phase")
    require(isinstance(phase, str) and phase in PHASES
            and isinstance(state.get("project_id"), str) and state["project_id"]
            and isinstance(state.get("sessions"), list)
            and all(isinstance(item, dict) and isinstance(item.get("role"), str)
                    and isinstance(item.get("session_id"), str) and isinstance(item.get("thread_id", "unknown"), str)
                    and isinstance(item.get("observed", {}), dict) for item in state["sessions"]), invalid)
    candidate = state.get("candidate")
    if candidate is None:
        require("candidate" in state and phase in {"building", "cancelled"}, invalid + " (candidate)")
    else:
        require(phase != "building" and isinstance(candidate, dict)
                and isinstance(candidate.get("commit"), str) and candidate["commit"]
                and candidate.get("status") == "" and isinstance(candidate.get("dirty_fingerprint"), str),
                invalid + " (candidate)")
    assignments = state.get("assignments")
    # Earlier records still participate in active-run selection and replacement checks.
    legacy_limits = "repair_limit" in state
    assignment_numbers = ("id", "attempt", "repairs") if legacy_limits else ("id", "attempt")
    require(isinstance(assignments, list) and assignments
            and all(isinstance(item, dict) and all(type(item.get(key)) is int for key in assignment_numbers)
                    and all(isinstance(item.get(key), str) and item[key] for key in ("path", "sha256"))
                    for item in assignments), invalid + " (assignments)")
    # Check the saved fields used when deriving progress and regenerating the handoff.
    for field in ("change", "starting_commit", "framework_revision", "accepted_input_fingerprint", "created_at", "updated_at"):
        require(isinstance(state.get(field), str) and state[field], f"{invalid} ({field})")
    selections = state.get("role_settings")
    if "role_settings" in state:
        require(isinstance(selections, dict) and set(selections) == set(role.RUN_ROLES)
                and all(isinstance(item, dict) and all(isinstance(item.get(field), str)
                        for field in role.ROLE_FIELDS) and isinstance(item.get("sources"), dict)
                        and all(isinstance(item["sources"].get(field), str) for field in role.ROLE_FIELDS)
                        for item in selections.values()), invalid + " (role_settings)")
    require(isinstance(state.get("config"), dict) and "active_verifier" in state
            and type(state.get("run_repairs")) is int
            and (not legacy_limits or type(state["repair_limit"]) is int), invalid)
    required = state.get("required_check_ids")
    require(isinstance(required, list) and all(isinstance(item, str) for item in required),
            invalid + " (required_check_ids)")
    for field, keys in (("inputs", ("role", "source", "path", "sha256")),
                        ("history", ("at", "event", "reason")),
                        ("reports", ("id", "kind", "path", "sha256", "session_index")),
                        ("checks", ("id", "check_id", "outcome", "eligible"))):
        rows = state.get(field)
        require(isinstance(rows, list) and all(isinstance(item, dict) and item.keys() >= set(keys) for item in rows),
                f"{invalid} ({field})")
    for check in state["checks"]:
        require(valid_check_status(check), f"{invalid} (checks: invalid saved status for {check['id']})")
        require(valid_check_observation(check.get("before")),
                f"{invalid} (checks: invalid saved before observation for {check['id']})")
    _validate_saved_agreement(root, state, invalid)
    require(all(type(item["session_index"]) is int and 0 <= item["session_index"] < len(state["sessions"])
                for item in state["reports"]), invalid + " (report provenance)")
    reviews = [item["id"] for item in state["reports"] if item["kind"] == "verifier"]
    require(state["active_verifier"] is None or state["active_verifier"] in reviews,
            invalid + " (active_verifier)")
    dispatch_id = state.get("verifier_dispatch")
    prior_review = state.get("verifier_dispatch_prior_report")
    require(prior_review is None or (dispatch_id is not None and prior_review in reviews),
            invalid + " (Verifier dispatch prior report)")
    if dispatch_id is not None:
        require(isinstance(dispatch_id, str) and str(uuid.UUID(dispatch_id)) == dispatch_id
                and "verifier_dispatch_prior_report" in state, invalid + " (Verifier dispatch identity)")
    builder_dispatch = state.get("builder_dispatch")
    if builder_dispatch is not None:
        require(isinstance(builder_dispatch, str) and str(uuid.UUID(builder_dispatch)) == builder_dispatch,
                invalid + " (Builder dispatch identity)")
    return run, state


def _validate_saved_agreement(root, state, invalid):
    """Check the agreement against its manifest and pinned Git objects."""
    bindings = state.get("binding_files", [])
    require(isinstance(bindings, list) and all(isinstance(path, str) and path.strip() for path in bindings),
            f"{invalid} (binding_files)")
    selected = [state["change"], *bindings]
    require(len(set(selected)) == len(selected), f"{invalid} (duplicate change or binding files)")
    entries = state["inputs"]
    require(all(isinstance(item[key], str) and item[key] for item in entries
                for key in ("role", "source", "path", "sha256")), f"{invalid} (inputs)")
    manifest = sorted((item["role"], item["source"], item["sha256"]) for item in entries)
    agreement = [(role, source, sha256) for role, source, sha256 in manifest if role in AGREEMENT_ROLES]
    expected = [("change", state["change"])] + [("binding", path) for path in bindings]
    require([(role, source) for role, source, _ in agreement] == sorted(expected),
            f"{invalid} (change and binding_files differ from saved inputs)")
    fingerprint = fingerprint_inputs(state["framework_revision"], manifest)
    require(fingerprint == state["accepted_input_fingerprint"], f"{invalid} (saved input fingerprint)")

    if "accepted_revision" in state or "binding_files" in state:
        revision = state.get("accepted_revision")
        require(isinstance(revision, str) and revision, f"{invalid} (accepted_revision)")
        require(resolve_commit(root, revision) == revision, f"{invalid} (accepted_revision must be a full commit ID)")
        for _, source, sha256 in agreement:
            require(digest(_read_commit_file(root, source, revision)) == sha256,
                    f"{invalid} (accepted_revision differs from saved input: {source})")


def run_directories(root):
    """Enumerate records in the selected checkout while holding its lock."""
    for entry in sorted(local(root, ".agent/runs").iterdir()):
        if entry.name in {".coordinator.lock", ".builder.lock"}:
            continue
        directory = local(root, ".agent/runs/" + slug(entry.name))
        require(directory.is_dir(), "Unexpected entry in run storage: " + str(directory))
        yield directory


def select_active_run(root):
    active = []
    for directory in run_directories(root):
        run, state = load_run(root, directory.name)
        if state["phase"] not in TERMINAL:
            active.append((run, state))
        else:
            require(not has_unfinished_checks(state),
                    "Terminal run has unfinished checks; inspect the record and workers: " + run.name)
    require(active, "No active run in this checkout. Inspect saved or archived run files directly.")
    require(len(active) == 1, "Multiple active runs in this checkout. Inspect these records under .agent/runs/ — "
            + ", ".join(run.name for run, _ in active))
    return active[0]


def lookup_role_settings(args, root, framework):
    """Resolve a fresh launch independently of any delivery run."""
    roles = (args.role,) if args.role and args.role not in role.RUN_ROLES else role.RUN_ROLES
    path = local(root, ".agent/project.json")
    config = validate_config(root, role.read_settings(path, "project configuration")) if path.exists() else {}
    revision = select_framework_revision(framework, config)
    read_pinned_helper(framework, revision)
    selections = role.resolve_for_project(config, args.overrides, roles)
    return role.selection_output(revision, selections, args.role)


def dispatch_session(project, args):
    """Select under lock, run the worker unlocked, then reconcile the original capture."""
    status, unavailable = _dispatch_once(project, args)
    if unavailable:
        status, _ = _dispatch_once(project, args, fallback_from=unavailable)
    return status


def _dispatch_once(project, args, *, fallback_from=None):
    with lock_checkout(project):
        instance = Run.open(project, None)
        run, state = instance.directory, instance._state
        instance._require_coordinator()
        require(not has_unfinished_checks(state), UNFINISHED_CHECKS)
        if args.role is None and state["phase"] == "verifying":
            require(not instance.evidence.outstanding_required_checks(),
                    "Inspect failed or missing checks. Retry integrate before default Verifier dispatch, "
                    "or use --role for a specific investigation.")
        worker = role.select_worker(state, args.role)
        worker_role = worker[0]
        if fallback_from:
            require(run.name == fallback_from["run_id"], "Run changed before fresh fallback. Inspect with resume.")
            instance._validate_fallback(fallback_from)
        if worker_role == "builder" and args.role is None:
            pending = session.unregistered_builder_dispatch(state)
            require(not pending, f"Builder dispatch {pending} has an unregistered outcome. Inspect the "
                    "capture and account for the worker before using report or dispatch --role builder.")
        checkout = read_candidate(project) if worker_role in role.REVIEW_ROLES else None
        _, fingerprint = instance._read_checked_inputs(checkout, dispatch=True)
        assignment = _read_saved_assignment(run, state["assignments"][-1])
        context = session.dispatch_context(state, worker_role, checkout)
        dispatch_id = str(uuid.uuid4())
        builder_checkout = read_candidate(project) if worker_role == "builder" else None
        resume_session = (session.resumable_dispatch(run, state, worker_role)
                          if worker_role in role.CONTINUING_ROLES and args.role is None
                          and not fallback_from else None)

    def revalidate(*, reserve=False):
        with lock_checkout(project):
            current = Run.open(project, None)
            require(current.directory == run, "Active run changed during dispatch. Inspect with resume.")
            current._require_coordinator()
            require(not has_unfinished_checks(current._state), UNFINISHED_CHECKS)
            observed = read_candidate(project) if worker_role in role.REVIEW_ROLES else None
            _, checked = current._read_checked_inputs(observed, dispatch=True)
            require(session.dispatch_context(current._state, worker_role, observed) == context,
                    "Active assignment or review context changed during dispatch. Inspect with resume.")
            if worker_role in role.REVIEW_ROLES:
                require(checked == fingerprint, "Checkout or review inputs changed during dispatch.")
            if worker_role == "builder":
                require(read_candidate(project) == builder_checkout and checked == fingerprint,
                        "Checkout or Builder inputs changed during dispatch.")
            if reserve:
                if fallback_from:
                    current._validate_fallback(fallback_from)
                if resume_session:
                    require(session.resumable_dispatch(run, current._state, worker_role) == resume_session,
                            f"{worker_role.capitalize()} continuation evidence changed during dispatch. Inspect with resume.")
                # The latest invocation owns the return slot, even if an older
                # invocation finishes while the new one is still running.
                if worker_role == "verifier":
                    current._state["verifier_dispatch_prior_report"] = current._state["active_verifier"]
                current._state[f"{worker_role}_dispatch"] = dispatch_id
                current._save(f"{worker_role}-dispatch", f"Reserved {worker_role.capitalize()} invocation {dispatch_id}.")
                context.update(session.dispatch_context(current._state, worker_role, observed))

    def revalidate_return():
        # Observe checkout drift immediately. Reconciliation under the lock separately
        # checks current run ownership and the worker's assignment and evidence.
        observed = read_candidate(project)
        _, checked = instance._read_checked_inputs(observed, dispatch=True)
        require(observed == checkout and checked == fingerprint,
                "Checkout or review inputs changed while the worker was running.")

    def finalize(capture_id):
        with lock_checkout(project):
            # A replacement run must never receive an earlier worker's evidence.
            original = Run(project, None, *load_run(project, run.name))
            with original.observe_updates() as receipt:
                result = original.record_dispatch(capture_id)
            return {**result, **receipt}

    with lock_builder(project) if worker_role == "builder" else nullcontext(()) as worker_fds:
        return session.dispatch_worker(project, run, state, assignment, worker, args.brief_path,
                                       revalidate=revalidate, revalidate_return=revalidate_return, finalize=finalize,
                                       context=context, dispatch_id=dispatch_id, resume_session=resume_session,
                                       fallback_from=fallback_from, worker_fds=worker_fds)


def _configured_check_ids(config):
    return sorted(check["id"] for check in config["checks"])


def _read_assignment(source):
    data = Path(source).read_bytes()
    require(data.decode().strip(), "Assignment must state outcome, source references, boundaries and next action.")
    return data


def _save_assignment(run, data, number):
    path = f"assignments/{number:03d}.md"
    atomic(local(run, path), data)
    return {"id": number, "path": path, "sha256": digest(data), "attempt": 1}


def _read_saved_assignment(run, assignment):
    saved = local(run, assignment["path"]).read_bytes()
    require(digest(saved) == assignment["sha256"], "Saved assignment has changed.")
    return saved


class Run:
    """One loaded run for a single Coordinator command, within the checkout lock."""

    def __init__(self, root, framework, directory, state):
        require("repair_limit" not in state,
                f"Run {state['run_id']} uses its original repair limits. "
                f"Use the pinned Factory helper at revision {state['framework_revision']}.")
        self.root = root
        self.framework = framework
        self.directory = directory
        self._state = state
        self.evidence = Evidence(directory, state)
        self._saved_blocker_count = 0

    @classmethod
    def open(cls, root, framework):
        """Open the sole active run in this checkout."""
        return cls(root, framework, *select_active_run(root))

    @classmethod
    def create(cls, root, framework, args):
        """Pin the agreement, assignment and role choices and write the initial handoff."""
        for directory in run_directories(root):
            _, previous = load_run(root, directory.name)
            require(not has_unfinished_checks(previous),
                    "Earlier run has unfinished checks; inspect the record and workers before replacement: " + directory.name)
            require(previous["phase"] in TERMINAL, "Another run is active: " + directory.name)
        require(len(args.change) == 1 or args.accepted_revision,
                "Additional binding files require --accepted-revision from the project handoff.")
        agreement = {"change": args.change[0]}
        if args.accepted_revision is not None:
            paths = [str(Path(path)) for path in args.change]
            require(len(set(paths)) == len(paths), "The selected change and binding files must be unique.")
            agreement.update(change=paths[0], binding_files=paths[1:],
                             accepted_revision=resolve_commit(root, args.accepted_revision))
        configuration = read_project_configuration(root)
        config, _ = configuration
        revision = select_framework_revision(framework, config)
        selections = role.resolve_for_project(config, args.overrides)
        _, entries, fingerprint = read_inputs(root, framework, agreement, revision, configuration)
        assignment = _read_assignment(args.assignment)
        current = read_candidate(root)
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
        run = local(root, ".agent/runs/" + run_id)
        run.mkdir()
        state = {"run_id": run_id, "project_id": config["project_id"],
                 **agreement,
                 "checkout_root": str(root), "created_at": now(), "updated_at": now(),
                 "framework_revision": revision, "accepted_input_fingerprint": fingerprint,
                 "inputs": save_snapshot(run, entries), "config": config,
                 "required_check_ids": _configured_check_ids(config),
                 "starting_commit": current["commit"], "candidate": None, "phase": "building",
                 "assignments": [_save_assignment(run, assignment, 1)], "sessions": [],
                 "role_settings": selections,
                 "run_repairs": 0,
                 "checks": [], "reports": [],
                 "active_verifier": None, "history": []}
        session.record_coordinator(state)
        instance = cls(root, framework, run, state)
        instance._save("start", "Bounded assignment accepted from " + args.change[0])
        result = {"run_id": run_id, "phase": state["phase"], "handoff": str(run / "handoff.md"),
                  "accepted_input_fingerprint": fingerprint, "next_action": state["next_action"]}
        result.update(observe_run(root, run, state, "run_started"))
        return result

    def _validate_capture_context(self, capture):
        active, _ = select_active_run(self.root)
        require(active == self.directory, "Capture belongs to a run that is no longer active.")
        require(not has_unfinished_checks(self._state), UNFINISHED_CHECKS)
        observed = read_candidate(self.root) if capture["worker_role"] in role.REVIEW_ROLES else None
        self._read_checked_inputs(observed, dispatch=True)
        require(session.dispatch_context(self._state, capture["worker_role"], observed) == capture["launch_context"],
                "Capture is stale for the current assignment or verification context.")

    def _validate_fallback(self, capture):
        self._validate_capture_context(capture)
        producer = session.find_capture_producer(self._state, capture["dispatch_id"])
        require(producer and intact(self.directory, producer["capture"])
                and all(intact(self.directory, item) for item in producer["capture_outputs"]),
                "Fallback capture was altered or removed. Inspect with resume.")

    def record_dispatch(self, capture_id):
        """Register an exact capture once, including failures on the originating run."""
        state = self._state
        producer, capture = session.read_capture(self.directory, state, capture_id)
        existing = session.find_capture_producer(state, capture_id)
        if existing is not None:
            require(existing.get("capture") == producer["capture"], "Capture differs from its recorded invocation.")
            return self._dispatch_result(existing)
        worker = producer["role"]
        # An ownership refusal must leave even the failure history and verdict untouched.
        session.require_current_coordinator(state)
        if worker in role.CONTINUING_ROLES:
            session.require_capture_coordinator(state, capture)
        current = False
        try:
            self._validate_capture_context(capture)
            current = True
            session.require_current_producer(self.directory, state, producer, worker)
            if worker in role.REPORT_ROLES:
                data = session.captured_report(self.directory, capture, producer)
                claims = self.evidence.validate_report(worker, data)
                session.claimed_identity(claims, producer["session_id"])
                self.evidence.record_report(worker, data, producer)
        except (OSError, ValueError, TypeError, KeyError, Refused) as error:
            # Preserve a refused return only with the pinned helper.
            verify_dispatch_sources(state)
            producer["return_problem"] = str(error)
            if worker == "verifier" and current:
                state["active_verifier"] = None
        if not any(item is producer for item in state["sessions"]):
            state["sessions"].append(producer)
        result = self._dispatch_result(producer)
        description = f"Recorded {worker} dispatch {capture['dispatch_id']}."
        if result.get("return_problem"):
            description += " " + result["return_problem"]
        result["next_action"] = self._save("dispatch-return", description)["next_action"]
        return result

    def _dispatch_result(self, producer):
        state = self._state
        index = next(i for i, item in enumerate(state["sessions"]) if item is producer)
        report = next((item["id"] for item in state["reports"] if item["session_index"] == index), None)
        result = {"run_id": state["run_id"], "phase": state["phase"], "report_id": report}
        if producer.get("return_problem"):
            result["return_problem"] = producer["return_problem"]
        return result

    def _record_external(self, worker, path, session_id):
        state = self._state
        data = path.read_bytes()
        claims = self.evidence.validate_report(worker, data)
        identity = session.claimed_identity(claims, session_id)
        if worker == "verifier":
            return self._record_verifier_return(data, claims["review_id"], identity)
        if worker == "builder":
            with lock_builder(self.root):
                return self._record_builder_return(data, claims["builder_return_id"], identity)
        producer = session.find_session(state, identity) if identity else None
        capture_id = str(session.session_identity(identity)) if identity else None
        if identity and producer is None:
            for directory in run_directories(self.root):
                if directory == self.directory:
                    continue
                _, previous = load_run(self.root, directory.name)
                require(not session.find_session(previous, identity)
                        and not session.has_capture_identity(directory, previous, capture_id),
                        "Report identity belongs to another run in this checkout.")
        capture_path = local(self.directory, session.capture_path(capture_id)) if identity else None
        if capture_path is not None and capture_path.parent.exists():
            captured, invocation = session.read_capture(self.directory, state, capture_id)
            if producer is None:
                self._validate_capture_context(invocation)
                producer = captured
            require(producer.get("capture") == captured["capture"], "Capture differs from its recorded invocation.")
            session.require_current_producer(self.directory, state, producer, worker)
            require(session.captured_report(self.directory, invocation, producer) == data,
                    "Report bytes differ from the captured return.")
        elif producer is None:
            if capture_id:
                require(not session.has_capture_identity(self.directory, state, capture_id),
                        "Report session belongs to a different role.")
            if identity is None:
                problem = session.attempt_session_problem(self.directory, state, worker)
                require(not problem, f"{problem} Supply the concrete identity of the producing worker.")
                pending = session.pending_capture(self.directory, state, worker)
                require(not pending, f"Unregistered {worker} capture {pending}. Supply the producing session ID.")
            producer = session.native_producer(state, worker, identity)
        return self.evidence.record_report(worker, data, producer)

    def _record_builder_return(self, data, return_id, identity):
        state = self._state
        producer = next((item for item in state["sessions"] if item.get("builder_return_id") == return_id), None)
        normalized = str(session.session_identity(identity)) if identity else None
        if not return_id.startswith("native-"):
            producer = self._read_captured_return("builder", return_id, normalized, data)
        elif producer is not None:
            require((normalized or "unknown") == str(session.session_identity(producer["session_id"])),
                    "Conflicting report session IDs.")
        else:
            pending = session.unregistered_builder_dispatch(state)
            require(not pending, f"Unregistered builder capture {pending}. Inspect the producing invocation.")
            if normalized:
                self._require_native_identity("builder", identity, normalized)
            else:
                problem = session.attempt_session_problem(self.directory, state, "builder")
                require(not problem, f"{problem} Supply the concrete identity of the producing worker.")
            require(return_id == session.native_builder_return_id(state),
                    "Builder return ID is stale. Obtain a new Builder return.")
            producer = session.native_producer(state, "builder", identity, builder_return_id=return_id)
        return self.evidence.record_report("builder", data, producer)

    def _read_captured_return(self, worker, invocation_id, normalized, data):
        run, state = self.directory, self._state
        captured, invocation = session.read_capture(run, state, invocation_id)
        require(captured["role"] == worker, "Report session belongs to a different role.")
        require(normalized in (None, captured["session_id"]), "Conflicting report session IDs.")
        producer = session.find_capture_producer(state, invocation_id)
        if producer is None:
            session.require_capture_coordinator(state, invocation)
            self._validate_capture_context(invocation)
            producer = captured
        require(producer.get("capture") == captured["capture"], "Capture differs from its recorded invocation.")
        session.require_current_producer(run, state, producer, worker)
        require(session.captured_report(run, invocation, producer) == data,
                "Report bytes differ from the captured return.")
        return producer

    def _require_native_identity(self, worker, identity, normalized):
        run, state = self.directory, self._state
        require(not session.find_session(state, identity, exclude_role=worker),
                "Report session belongs to a different role.")
        known = session.find_session(state, identity)
        description = "Verifier review and its review ID" if worker == "verifier" else "Builder return and its return ID"
        require(not (known and known.get("capture")) and not session.has_capture_identity(run, state, normalized),
                f"Use the original captured {description}.")
        for directory in run_directories(self.root):
            if directory == run:
                continue
            _, previous = load_run(self.root, directory.name)
            require(not session.find_session(previous, identity)
                    and not session.has_capture_identity(directory, previous, normalized),
                    "Report identity belongs to another run in this checkout.")

    def _record_verifier_return(self, data, review_id, identity):
        run, state = self.directory, self._state
        normalized = str(session.session_identity(identity)) if identity else None
        producer = next((item for item in state["sessions"] if item.get("review_id") == review_id), None)
        if not review_id.startswith("native-"):
            producer = self._read_captured_return("verifier", review_id, normalized, data)
        elif producer is not None:
            require((normalized or "unknown") == str(session.session_identity(producer["session_id"])),
                    "Conflicting report session IDs.")
        else:
            require(review_id == session.native_review_id(state), "Verifier review ID is stale. Obtain a new review.")
            if normalized:
                self._require_native_identity("verifier", identity, normalized)
            else:
                problem = session.attempt_session_problem(run, state, "verifier")
                require(not problem, f"{problem} Supply the concrete identity of the producing worker.")
                pending = session.pending_capture(run, state, "verifier")
                require(not pending, f"Unregistered verifier capture {pending}. Supply the producing worker identity.")
            producer = session.native_producer(state, "verifier", identity, review_id=review_id)
        return self.evidence.record_report("verifier", data, producer)

    def report(self, worker, path, session_id):
        self._require_coordinator()
        require(not has_unfinished_checks(self._state), UNFINISHED_CHECKS)
        self._read_checked_inputs()
        report_id, added = self._record_external(worker, path, session_id)
        status = (self._save("report", f"Recorded {worker} report {report_id}.")
                  if added else self.refresh_handoff())
        return {**status, "report_id": report_id}

    def integrate(self, report, session_id):
        """Persist the clean pin, then capture outstanding checks under the checkout lock."""
        state = self._state
        self._require_coordinator()
        # The checkout lock prevents a new dispatch from reserving while integrating.
        with lock_builder(self.root):
            pass
        candidate = read_candidate(self.root)
        entries, fingerprint = self._read_checked_inputs(candidate)
        require(not candidate["status"], "Integration needs a clean committed candidate:\n" + candidate["status"])
        require_committed_agreement(self.root, candidate["commit"], entries)
        activities = []
        initial = state["phase"] == "building"
        if initial:
            problems = check_directory_problems(self.root, state["config"]["checks"])
            require(not problems, " ".join(problems))
        if initial and fingerprint != state["accepted_input_fingerprint"]:
            require_committed_document_changes(self.root, candidate["commit"], entries, state["inputs"])
        if report is not None:
            report_id, added = self._record_external("builder", report, session_id)
            if added:
                activities.append(f"Recorded builder report {report_id}.")
        if initial:
            if fingerprint != state["accepted_input_fingerprint"]:
                state["inputs"] = save_snapshot(self.directory, entries)
                state["accepted_input_fingerprint"] = fingerprint
                activities.append("Snapshotted the committed project guide changes.")
            state.update(candidate=candidate, phase="verifying")
            activities.insert(0, f"Integrated candidate {candidate['commit']} and entered verifying.")
        if has_unfinished_checks(state):
            self.evidence.mark_unfinished_interrupted()
            activities.append("Recorded unfinished checks as interrupted after Coordinator investigation.")
        outstanding = self.evidence.outstanding_required_checks()
        if outstanding and not initial:
            activities.append("Retried outstanding checks on the pinned candidate.")
        if activities:
            self._save("integrate" if initial else "integrate-retry", " ".join(activities))
        checks = []
        problem = None
        for check_id in outstanding:
            try:
                observed = read_candidate(self.root)
                _, checked = self._read_checked_inputs(observed)
            except (OSError, ValueError, KeyError, TypeError, Refused) as error:
                problem = str(error)
                break
            result = self.evidence.execute_check(self.root, check_id, self._save, observed, checked,
                                                 self._read_checked_inputs)
            checks.append(result)
            if result["outcome"] == "interrupted":
                break
        result = {**self.refresh_handoff(), "candidate_commit": candidate["commit"], "checks": checks}
        if problem:
            result["check_problem"] = problem
        if self.evidence.outstanding_required_checks() or result["mismatches"]:
            result["exit_code"] = 1
        return result

    def repair(self, *, assignment=None):
        """Start a bounded new attempt or revised assignment, releasing the pin."""
        state = self._state
        self._require_coordinator()
        require(not has_unfinished_checks(state), UNFINISHED_CHECKS)
        self._read_checked_inputs(allow_drift=True)
        require(not self._repair_budget_exhausted(), "Repair budget exhausted. " + RUN_LIMIT)
        require(assignment is not None or state["phase"] == "verifying"
                or session.latest_session_problem(self.directory, state, "builder"),
                "Repair requires verification or a recorded Builder failure.")
        description = self._advance_assignment(new_assignment=assignment)
        self.evidence.invalidate(description)
        return self._save("repair", description)

    def cancel(self, *, reason=None):
        """Stop delivery after accounting for workers, retaining the original evidence."""
        state = self._state
        session.require_current_coordinator(state)
        description = "Cancelled the run."
        if has_unfinished_checks(state):
            self.evidence.mark_unfinished_interrupted()
            description += " Recorded unfinished checks as interrupted after Coordinator investigation."
        state["phase"] = "cancelled"
        if reason:
            description += f" Coordinator note — {reason}"
        return self._save("cancel", description)

    def takeover(self):
        """Record the new Coordinator without transferring or repeating work."""
        read_pinned_helper(self.framework, self._state["framework_revision"])
        state = self._state
        session.record_coordinator(state)
        # Displace an in-flight review only when the saved launch owner differs.
        # A missed import or an uncertain outcome must not restore approval.
        prior = state.get("verifier_dispatch_prior_report")
        if prior and prior == state["active_verifier"]:
            path = local(self.directory, session.capture_path(state["verifier_dispatch"]))
            if path.is_file():
                capture = read_json(path)
                if capture.get("dispatch_id") == state["verifier_dispatch"] and not capture.get("finished_at"):
                    try:
                        session.require_capture_owner(state, capture)
                    except Refused:
                        state["verifier_dispatch_prior_report"] = None
        return self._save("takeover", "Recorded explicit Coordinator takeover.")

    def _require_coordinator(self):
        session.require_current_coordinator(self._state)
        session.require_coordinator_session(self.directory, self._state)

    def _advance_assignment(self, *, new_assignment=None):
        run, state = self.directory, self._state
        if new_assignment:
            assignment = _read_assignment(new_assignment)
            require(all(_read_saved_assignment(run, item).split() != assignment.split()
                        for item in state["assignments"]),
                    "A revised assignment must materially differ from earlier briefs.")
            state["assignments"].append(_save_assignment(run, assignment, len(state["assignments"]) + 1))
        else:
            state["assignments"][-1]["attempt"] += 1
        state["run_repairs"] += 1
        state.update(phase="building", candidate=None)
        current = state["assignments"][-1]
        if new_assignment:
            return f"Started new assignment {current['id']} in building."
        return f"Started repair attempt {current['attempt']} for assignment {current['id']} in building."

    def _repair_budget_exhausted(self):
        return self._state["run_repairs"] >= MAX_RUN_REPAIRS

    def _repair_options(self):
        if self._repair_budget_exhausted():
            return RUN_LIMIT
        return ("Use `repair` to return to building on the current assignment, or "
                "`repair --assignment FILE` for a materially revised assignment.")

    def _verify_completion(self):
        root, run, state = self.root, self.directory, self._state
        problems = self._find_mismatches(read_candidate(root))
        require(not problems, "; ".join(problems))
        session.require_coordinator_session(run, state)
        require(not has_unfinished_checks(state), UNFINISHED_CHECKS)
        return self.evidence.validate_for_completion()

    def complete_if_verified(self):
        """Save completion once the current pin and evidence qualify."""
        state = self._state
        self._require_coordinator()
        require(state["phase"] == "verifying", "Completion requires the verifying phase.")
        report_id = self._verify_completion()
        status = self._save("complete", "Current candidate, accepted inputs, required checks and verifier hashes agree.")
        return {**status, "candidate_commit": state["candidate"]["commit"],
                "verifier_report": report_id}

    def refresh_handoff(self):
        """Report current drift and rewrite only the generated handoff."""
        candidate = read_candidate(self.root)
        status = self._status(candidate, self._find_mismatches(candidate), self.evidence.list_unfinished_checks())
        atomic(local(self.directory, "handoff.md"), self._render_handoff(status))
        return status

    def _status(self, candidate, problems, unfinished):
        """Use the same observations in the saved next action, handoff and command response."""
        run, state = self.directory, self._state
        return {"run_id": state["run_id"], "phase": state["phase"], "change": state["change"],
                **({"builder_return_id": session.native_builder_return_id(state)} if state["phase"] == "building" else {}),
                **({"verifier_review_id": session.native_review_id(state)} if state["phase"] == "verifying" else {}),
                "starting_commit": state["starting_commit"], "checkout": candidate,
                "candidate": state["candidate"], "mismatches": problems,
                "framework_revision": state["framework_revision"], "role_settings": state.get("role_settings"),
                "unfinished_check_ids": unfinished,
                "unfinished_checks": [{key: item.get(key) for key in ("id", "check_id", "pid", "started_at", "output_paths")}
                                      for item in state["checks"] if item["outcome"] == "running"],
                "constraints": self._constraints(problems, unfinished),
                "next_action": self._derive_next_action(problems, unfinished), "handoff": str(run / "handoff.md")}

    def _read_checked_inputs(self, checkout=None, *, allow_drift=False, dispatch=False):
        entries, fingerprint, problems = self._inspect_inputs(
            checkout, allow_drift=allow_drift, dispatch=dispatch)
        if dispatch and checkout is not None:
            problems += check_directory_problems(self.root, self._state["config"]["checks"])
        require(not problems, "; ".join(problems) + " Inspect with resume.")
        return entries, fingerprint

    def _inspect_inputs(self, checkout, *, allow_drift=False, dispatch=False):
        state = self._state
        sources = state["inputs"]
        guide_problems = []
        configuration = read_run_configuration(self.root, self.directory, state)
        if dispatch or self.framework is None:
            # Dispatch also works from a matching helper copied outside its Git checkout.
            verify_dispatch_sources(state)
            config, entries = read_project_inputs(self.root, state, configuration, guide_problems=guide_problems)
            framework_files = [(item["role"], item["source"], item["sha256"])
                               for item in sources if item["role"] == "framework"]
        else:
            config, entries, _ = read_inputs(self.root, self.framework, state,
                                             state["framework_revision"], configuration,
                                             guide_problems=guide_problems)
            framework_files = []
        manifest = [(role, path, digest(data)) for role, path, data in entries] + framework_files
        fingerprint = fingerprint_inputs(state["framework_revision"], manifest)
        saved = [(item["role"], item["source"], item["sha256"]) for item in sources]
        problems = []
        if config["project_id"] != state["project_id"]:
            problems.append("Project identity changed.")
        if (config["checks"] != state["config"]["checks"]
                or state["required_check_ids"] != _configured_check_ids(config)):
            problems.append("Required checks differ from the saved definitions.")
        changed_roles = {item[0] for item in set(manifest).symmetric_difference(saved)}
        if config != state["config"] or "configuration" in changed_roles:
            problems.append("Project configuration changed. Restore it or start a new run.")
        if changed_roles & AGREEMENT_ROLES:
            problems.append("Accepted agreement changed. Restore it or cancel and start a linked run.")
        if "framework" in changed_roles:
            problems.append("Pinned Factory inputs changed.")
        if not allow_drift and state["candidate"] is not None:
            protected_inputs_match = not problems
            if (read_candidate(self.root) if checkout is None else checkout) != state["candidate"]:
                problems.append(CANDIDATE_DRIFT)
            if protected_inputs_match and fingerprint != state["accepted_input_fingerprint"]:
                problems.append(DOCUMENT_DRIFT)
        if not allow_drift:
            problems.extend(guide_problems)
        return entries, fingerprint, problems + self._find_artifact_problems()

    def _find_mismatches(self, checkout=None):
        try:
            _, _, problems = self._inspect_inputs(checkout)
            return problems + check_directory_problems(self.root, self._state["config"]["checks"])
        except (OSError, ValueError, KeyError, TypeError, Refused) as error:
            if self._state["candidate"] is not None and checkout is not None and checkout != self._state["candidate"]:
                return ["Cannot resolve current inputs: " + str(error), CANDIDATE_DRIFT]
            return ["Cannot resolve current inputs: " + str(error)]

    def _find_artifact_problems(self):
        run, state = self.directory, self._state
        problems = []
        for artifact in state["inputs"] + state["assignments"]:
            if not intact(run, artifact):
                problems.append("Snapshot/assignment altered or missing: " + artifact["path"])
        problems.extend(self.evidence.find_integrity_problems())
        return problems

    def _save(self, event, reason):
        """Atomically replace the authoritative state before regenerating the handoff."""
        run = self.directory
        prepared = self
        if event == "complete":
            # Prepare terminal output while the live state still supports verification.
            state = self._state
            prepared = Run(self.root, self.framework, run,
                           {**state, "phase": "complete", "history": list(state["history"])})
        state = prepared._state
        unfinished = self.evidence.list_unfinished_checks()
        if event in {"integrate", "complete"}:
            # Validate the pin again when the prepared state is ready to publish.
            checkout, problems = state["candidate"], []
        else:
            checkout = None
            try:
                checkout = read_candidate(self.root)
                problems = self._find_mismatches(checkout) if not unfinished else []
            except (OSError, Refused) as error:
                problems = ["Cannot inspect current progress: " + str(error)]
        status = prepared._status(checkout, problems, unfinished)
        handoff = local(run, "handoff.md")
        require(not handoff.exists() or handoff.is_file(), "Invalid handoff path: " + str(handoff))
        timestamp = now()
        state["next_action"] = status["next_action"]
        state["history"].append({"at": timestamp, "event": event, "reason": reason})
        handoff_data = prepared._render_handoff(status)
        record = local(run, "run.json")
        record_data = json.dumps(dict(state, updated_at=timestamp), indent=2).encode() + b"\n"
        if event == "integrate":
            self._read_checked_inputs(checkout)
            directory_problems = check_directory_problems(self.root, state["config"]["checks"])
            require(not directory_problems, " ".join(directory_problems))
            require(read_candidate(self.root) == checkout, "Checkout changed during integration. Inspect and retry.")
        elif event == "complete":
            self._verify_completion()
            require(read_candidate(self.root) == checkout, CANDIDATE_DRIFT)
        atomic(record, record_data)
        self._state.update(state, updated_at=timestamp)
        self._saved_blocker_count = len(problems) + len(unfinished)
        atomic(handoff, handoff_data)
        return status

    def _derive_next_action(self, mismatches, unfinished):
        """Describe the next useful step without changing progress or granting approval."""
        run, state = self.directory, self._state
        if state["phase"] == "complete":
            return "Accepted result verified. Stop this bounded run."
        if state["phase"] == "cancelled":
            return "Run cancelled. Stop delivery and retain the run record for inspection."
        if unfinished:
            return UNFINISHED_CHECKS
        try:
            session.require_current_coordinator(state)
            session.require_coordinator_session(run, state)
        except Refused as error:
            return str(error)
        directory_issues = [message for message in mismatches if message.startswith(CHECK_DIRECTORY_PROBLEM)]
        inputs = [message for message in mismatches if not message.startswith(CHECK_DIRECTORY_PROBLEM)]
        if inputs or directory_issues:
            if all(problem in {CANDIDATE_DRIFT, DOCUMENT_DRIFT} or problem.startswith(GUIDE_PROBLEMS)
                   for problem in inputs):
                steps = []
                if inputs:
                    steps.append("Restore the pinned candidate and guide inputs to continue verification."
                                 if state["phase"] == "verifying" else
                                 "Restore regular files at the configured project guide paths before continuing delivery.")
                if directory_issues:
                    steps.append("Restore safe directories at the original configured check paths.")
                if state["phase"] == "verifying":
                    steps.append(self._repair_options())
                return " ".join(steps)
            return "Restore protected inputs or evidence. For a revised agreement, cancel and start a linked run."
        if state["phase"] == "building":
            return self._building_action()
        return self._verification_action()

    def _building_action(self):
        run, state = self.directory, self._state
        if pending := session.unregistered_builder_dispatch(state):
            return (f"Inspect Builder dispatch {pending} and account for its worker. Recover the exact return "
                    "with report if available, or explicitly choose a fresh Builder.")
        problem = session.latest_session_problem(run, state, "builder")
        if problem:
            return problem + " Inspect the failure and decide how to recover using the saved Builder settings."
        if self.evidence.has_current_builder_return():
            return ("Review and integrate the current Builder return. Commit authorised work and run `integrate` "
                    "to adopt the candidate and start verification.")
        if session.find_latest_session(state, "builder"):
            return "Inspect the recorded Builder session and collect its return before dispatching another Builder."
        builder = (state.get("role_settings") or {}).get("builder", {})
        dispatch = ("Run `dispatch` to continue an available conversation." if builder.get("runtime") == "claude-code"
                    else "Use the Codex host or CLI with the saved Builder model and effort.")
        return ("Dispatch the Builder directly using the saved assignment and pinned Builder role. "
                f"{dispatch} After an interruption, run `resume` and resolve any mismatches before dispatch.")

    def _verification_action(self):
        run, state = self.directory, self._state
        outstanding = self.evidence.outstanding_required_checks()
        if outstanding:
            return ("Inspect outstanding checks and retry with integrate on the same clean pin: "
                    + ", ".join(outstanding) + ". " + self._repair_options())
        if state["active_verifier"]:
            try:
                self.evidence.validate_for_completion()
            except (Refused, OSError, ValueError, KeyError, TypeError, IndexError) as error:
                guidance = f"Inspect the current Verifier report: {error} "
                return guidance + "Obtain fresh verification if appropriate, or stop. " + self._repair_options()
            return "Required checks and the current Verifier report qualify. Run `complete` to validate and close the run."
        problem = session.latest_session_problem(run, state, "verifier")
        if problem:
            return problem + " Inspect the failure before obtaining fresh verification using the saved settings."
        return ("Obtain a fresh Verifier review of the current candidate and checks. Continue this run's "
                "Verifier conversation when usable, then collect its return or submit it with report verifier.")

    def _render_handoff(self, status):
        checkout = status["checkout"]
        run, state = self.directory, self._state
        assignment = state["assignments"][-1]
        try:
            assignment_text = _read_saved_assignment(run, assignment).decode()
        except (OSError, Refused):
            assignment_text = "Saved assignment unavailable. Restore the original assignment before dispatch."
        rows = ["# Generated handoff — edits are overwritten", "", "run.json is authoritative operational state.", "",
                "Run: " + state["run_id"] + " · project: " + state["project_id"],
                "Phase: " + state["phase"],
                "Accepted change: " + state["change"],
                *(["Accepted project revision: " + state["accepted_revision"]] if state.get("accepted_revision") else []),
                *["Additional binding file: " + path for path in state.get("binding_files", [])],
                "Starting commit: " + state["starting_commit"],
                "Observed checkout: " + (checkout["commit"] + (" (dirty)" if checkout["status"] else " (clean)")
                                         if checkout else "unavailable"),
                "Pinned candidate: " + (state["candidate"]["commit"] if state["candidate"] else "none"),
                "Accepted inputs: " + state["accepted_input_fingerprint"],
                "Framework: " + state["framework_revision"],
                "Required checks: " + ", ".join(state["required_check_ids"]), "",
                *([f"Native Builder return ID: {status['builder_return_id']}", ""]
                  if "builder_return_id" in status else []),
                *([f"Native Verifier review ID: {status['verifier_review_id']}", ""]
                  if "verifier_review_id" in status else []),
                "## Current assignment", "", assignment_text,
                f"Assignment {assignment['id']}, attempt {assignment['attempt']}",
                f"Repairs used: {state['run_repairs']}/{MAX_RUN_REPAIRS}", "",
                "## Constraints and next action", "",
                *status["constraints"], status["next_action"], "",
                "## Captured checks (not agent claims)", ""]
        rows.extend(self.evidence.describe_results())
        rows.extend(session.describe_settings(run, state))
        rows += ["", "## Accepted input snapshots", ""]
        rows += [f'- {x["role"]}: {x["source"]} → {x["path"]}' for x in state["inputs"]]
        rows += ["", "## Recent history / completed work", ""]
        rows += [f'- {h["at"]} {h["event"]}: {h["reason"]}' for h in state["history"][-12:]]
        return ("\n".join(rows) + "\n").encode()

    def _constraints(self, mismatches, unfinished):
        state = self._state
        if state["phase"] in TERMINAL:
            return []
        constraints = list(mismatches)
        if unfinished:
            constraints.append(UNFINISHED_CHECKS)
        if self._repair_budget_exhausted():
            constraints.append(RUN_LIMIT)
        if state["phase"] == "verifying":
            outstanding = self.evidence.outstanding_required_checks()
            if outstanding:
                constraints.append("Outstanding required checks: " + ", ".join(outstanding))
            elif state["active_verifier"]:
                try:
                    self.evidence.validate_for_completion()
                except (Refused, OSError, ValueError, KeyError, TypeError) as error:
                    constraints.append(str(error))
            else:
                constraints.append("A fresh Verifier report is required.")
        for worker in ("builder", "verifier"):
            problem = session.latest_session_problem(self.directory, state, worker)
            if problem:
                constraints.append(problem)
        try:
            session.require_current_coordinator(state)
        except Refused as error:
            constraints.append(str(error))
        return constraints

    @contextmanager
    def observe_updates(self):
        """Trace saved delivery operations independently of their outcomes."""
        before = self._state["updated_at"]
        phase = self._state["phase"]
        receipt = {}
        try:
            yield receipt
        finally:
            if self._state["updated_at"] != before and phase not in TERMINAL:
                event = "run_completed" if self._state["phase"] == "complete" else "run_checkpoint"
                receipt.update(observe_run(self.root, self.directory, self._state, event,
                                           blocker_count=self._saved_blocker_count))
