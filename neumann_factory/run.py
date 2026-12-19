"""Coordinate one bounded run. The Coordinator is the only writer of run state."""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import uuid

from . import role, session
from .common import TERMINAL, Refused, atomic, digest, intact, local, now, read_json, require, slug
from .evidence import Evidence, has_unfinished_checks, valid_check_observation, valid_check_status
from .project import (
    AGREEMENT_ROLES, CHECK_DIRECTORY_PROBLEM, MAX_RUN_REPAIRS, _read_commit_file, check_directory_problems, fingerprint_inputs,
    read_candidate, read_inputs, read_pinned_helper,
    read_project_configuration, read_project_inputs, read_run_configuration,
    require_committed_agreement, require_committed_document_changes,
    resolve_commit, save_snapshot, select_framework_revision, validate_config, verify_dispatch_sources, verify_run_storage,
)
from .tracing import observe_run

PHASES = {"building", "verifying", *TERMINAL}
RUN_LIMIT = "The run-wide repair limit is exhausted. Seek a human scope decision before replacement work."
UNFINISHED_CHECKS = ("Unfinished checks need investigation. Account for their effects, workers and descendants. "
                     "After they stop, explicitly retry integrate on the clean pin or cancel.")
CANDIDATE_DRIFT = "Pinned candidate HEAD or working-tree contents changed."
DOCUMENT_DRIFT = "Project guide inputs differ from the pinned verification inputs."
GUIDE_PROBLEMS = ("Missing configured project guide: ", "Unavailable configured project guide: ")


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
    require(isinstance(assignments, list) and assignments
            and all(isinstance(item, dict) and all(type(item.get(key)) is int for key in ("id", "attempt", "repairs"))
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
            and all(type(state.get(key)) is int for key in ("repair_limit", "run_repairs")), invalid)
    required = state.get("required_check_ids")
    require(isinstance(required, list) and all(isinstance(item, str) for item in required),
            invalid + " (required_check_ids)")
    for field, keys in (("inputs", ("role", "source", "path", "sha256")),
                        ("history", ("at", "event", "reason")),
                        ("reports", ("id", "kind", "path", "sha256", "session_index")),
                        ("checks", ("id", "check_id", "outcome", "before", "eligible"))):
        rows = state.get(field)
        require(isinstance(rows, list) and all(isinstance(item, dict) and item.keys() >= set(keys) for item in rows),
                f"{invalid} ({field})")
    for check in state["checks"]:
        require(valid_check_status(check), f"{invalid} (checks: invalid saved status for {check['id']})")
        require(valid_check_observation(check["before"]),
                f"{invalid} (checks: invalid saved before observation for {check['id']})")
    _validate_saved_agreement(root, state, invalid)
    require(all(type(item["session_index"]) is int and 0 <= item["session_index"] < len(state["sessions"])
                for item in state["reports"]), invalid + " (report provenance)")
    require(state["active_verifier"] is None or any(
        item["kind"] == "verifier" and item["id"] == state["active_verifier"] for item in state["reports"]
    ), invalid + " (active_verifier)")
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
        if entry.name == ".coordinator.lock":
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
        checkout = read_candidate(project) if worker[0] in role.REVIEW_ROLES else None
        _, fingerprint = instance._read_checked_inputs(checkout, dispatch=True)
        assignment = _read_saved_assignment(run, state["assignments"][-1])
        context = session.dispatch_context(state, worker[0], checkout)

    def revalidate():
        with lock_checkout(project):
            current = Run.open(project, None)
            require(current.directory == run, "Active run changed during dispatch. Inspect with resume.")
            current._require_coordinator()
            require(not has_unfinished_checks(current._state), UNFINISHED_CHECKS)
            observed = read_candidate(project) if worker[0] in role.REVIEW_ROLES else None
            _, checked = current._read_checked_inputs(observed, dispatch=True)
            require(session.dispatch_context(current._state, worker[0], observed) == context,
                    "Active assignment or review context changed during dispatch. Inspect with resume.")
            if worker[0] in role.REVIEW_ROLES:
                require(checked == fingerprint, "Checkout or review inputs changed during dispatch.")

    def revalidate_return():
        # Observe checkout drift immediately. Reconciliation under the lock separately
        # checks current run ownership and the worker's assignment and evidence.
        observed = read_candidate(project)
        _, checked = instance._read_checked_inputs(observed, dispatch=True)
        require(observed == checkout and checked == fingerprint,
                "Checkout or review inputs changed while the worker was running.")

    def finalize(session_id):
        with lock_checkout(project):
            # A replacement run must never receive an earlier worker's evidence.
            original = Run(project, None, *load_run(project, run.name))
            with original.observe_updates() as receipt:
                result = original.record_dispatch(session_id)
            return {**result, **receipt}

    return session.dispatch_worker(project, run, state, assignment, worker, args.brief_path,
                                   revalidate=revalidate, revalidate_return=revalidate_return, finalize=finalize, context=context)


def _configured_check_ids(config):
    return sorted(check["id"] for check in config["checks"])


def _read_assignment(source):
    data = Path(source).read_bytes()
    require(data.decode().strip(), "Assignment must state outcome, source references, boundaries and next action.")
    return data


def _save_assignment(run, data, number):
    path = f"assignments/{number:03d}.md"
    atomic(local(run, path), data)
    return {"id": number, "path": path, "sha256": digest(data), "attempt": 1, "repairs": 0}


def _read_saved_assignment(run, assignment):
    saved = local(run, assignment["path"]).read_bytes()
    require(digest(saved) == assignment["sha256"], "Saved assignment has changed.")
    return saved


class Run:
    """One loaded run for a single Coordinator command, within the checkout lock."""

    def __init__(self, root, framework, directory, state):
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
                 "repair_limit": config.get("repair_limit", 2), "run_repairs": 0,
                 "checks": [], "reports": [],
                 "active_verifier": None, "history": []}
        session.record_coordinator(state)
        instance = cls(root, framework, run, state)
        instance._save("start", "Bounded assignment accepted from " + args.change[0])
        result = {"run_id": run_id, "phase": state["phase"], "handoff": str(run / "handoff.md"),
                  "accepted_input_fingerprint": fingerprint, "next_action": state["next_action"]}
        result.update(observe_run(root, run, state, "run_started"))
        return result

    def _launch_context(self, worker):
        observed = read_candidate(self.root) if worker in role.REVIEW_ROLES else None
        return session.dispatch_context(self._state, worker, observed)

    def _validate_capture_context(self, capture):
        active, _ = select_active_run(self.root)
        require(active == self.directory, "Capture belongs to a run that is no longer active.")
        require(not has_unfinished_checks(self._state), UNFINISHED_CHECKS)
        observed = read_candidate(self.root) if capture["worker_role"] in role.REVIEW_ROLES else None
        self._read_checked_inputs(observed, dispatch=True)
        require(session.dispatch_context(self._state, capture["worker_role"], observed) == capture["launch_context"],
                "Capture is stale for the current assignment or verification context.")

    def record_dispatch(self, session_id):
        """Register an exact capture once, including failures on the originating run."""
        state = self._state
        producer, capture = session.read_capture(self.directory, state, session_id)
        existing = session.find_session(state, session_id)
        if existing is not None:
            require(existing.get("capture") == producer["capture"], "Capture differs from its recorded invocation.")
            return self._dispatch_result(existing)
        worker = producer["role"]
        # An ownership refusal must leave even the failure history and verdict untouched.
        session.require_current_coordinator(state)
        if worker == "verifier":
            session.require_capture_coordinator(state, capture)
        try:
            self._validate_capture_context(capture)
            session.require_current_producer(self.directory, state, producer, worker)
            if worker in role.REPORT_ROLES:
                data = session.captured_report(self.directory, capture, producer)
                claims = self.evidence.validate_report(worker, data)
                session.claimed_identity(claims, session_id)
                self.evidence.record_report(worker, data, producer)
        except (OSError, ValueError, TypeError, KeyError, Refused) as error:
            # Even recording a refused return can change approval and run history.
            verify_dispatch_sources(state)
            producer["return_problem"] = str(error)
            if (worker == "verifier" and state["phase"] == "verifying"
                    and capture["launch_context"] == self._launch_context(worker)):
                state["active_verifier"] = None
        if not any(item is producer for item in state["sessions"]):
            state["sessions"].append(producer)
        result = self._dispatch_result(producer)
        description = f"Recorded {worker} dispatch {session_id}."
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
        producer = session.find_session(state, identity) if identity else None
        capture_id = str(session.session_identity(identity)) if identity else None
        if identity and producer is None:
            for directory in run_directories(self.root):
                if directory == self.directory:
                    continue
                _, previous = load_run(self.root, directory.name)
                require(not session.find_session(previous, identity)
                        and not local(directory, session.capture_path(capture_id)).parent.exists(),
                        "Report identity belongs to another run in this checkout.")
        capture_path = local(self.directory, session.capture_path(capture_id)) if identity else None
        if capture_path is not None and capture_path.parent.exists():
            captured, invocation = session.read_capture(self.directory, state, capture_id)
            if producer is None:
                if captured["role"] == "verifier":
                    session.require_capture_coordinator(state, invocation)
                self._validate_capture_context(invocation)
                producer = captured
            require(producer.get("capture") == captured["capture"], "Capture differs from its recorded invocation.")
            session.require_current_producer(self.directory, state, producer, worker)
            require(session.captured_report(self.directory, invocation, producer) == data,
                    "Report bytes differ from the captured return.")
        elif producer is None:
            if identity is None:
                problem = session.attempt_session_problem(self.directory, state, worker)
                require(not problem, f"{problem} Supply the concrete identity of the producing worker.")
                pending = session.pending_capture(self.directory, state, worker)
                require(not pending, f"Unregistered {worker} capture {pending}. Supply the producing session ID.")
            producer = session.native_producer(state, worker, identity)
        return self.evidence.record_report(worker, data, producer)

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
        require(assignment is not None or state["phase"] == "verifying"
                or session.latest_session_problem(self.directory, state, "builder"),
                "Repair requires verification or a recorded Builder failure.")
        if self._repair_budget_exhausted(same_assignment=assignment is None):
            raise Refused("Repair budget exhausted. " + self._repair_options())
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
        session.record_coordinator(self._state)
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
            state["assignments"][-1]["repairs"] += 1
            state["assignments"][-1]["attempt"] += 1
        state["run_repairs"] += 1
        state.update(phase="building", candidate=None)
        current = state["assignments"][-1]
        if new_assignment:
            return f"Started new assignment {current['id']} in building."
        return f"Started repair attempt {current['attempt']} for assignment {current['id']} in building."

    def _repair_budget_exhausted(self, *, same_assignment):
        state = self._state
        return (state["run_repairs"] >= MAX_RUN_REPAIRS
                or (same_assignment and state["assignments"][-1]["repairs"] >= state["repair_limit"]))

    def _repair_options(self):
        if self._repair_budget_exhausted(same_assignment=False):
            return RUN_LIMIT
        if self._repair_budget_exhausted(same_assignment=True):
            return ("The current assignment has exhausted its repair budget. If further work is needed, "
                    "seek a human scope decision. Use `repair --assignment FILE` for a materially "
                    "revised assignment approved within the remaining run budget.")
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
        problem = session.latest_session_problem(run, state, "builder")
        if problem:
            return problem + " Inspect the failure and decide how to recover using the saved Builder settings."
        if self.evidence.has_current_builder_return():
            return ("Review and integrate the current Builder return. Commit authorised work and run `integrate` "
                    "to adopt the candidate and start verification.")
        if session.find_latest_session(state, "builder"):
            return "Inspect the recorded Builder session and collect its return before dispatching another Builder."
        builder = (state.get("role_settings") or {}).get("builder", {})
        dispatch = ("Run `dispatch --role builder`." if builder.get("runtime") == "claude-code"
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
        return "Obtain a fresh Verifier review of the current candidate and checks, then collect its recorded return or submit it with report verifier."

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
                "## Current assignment", "", assignment_text,
                "Attempt: " + str(assignment["attempt"]) + "; repairs: " + str(assignment["repairs"]) +
                "/" + str(state["repair_limit"]) + "; total repairs: " + str(state["run_repairs"]) + "/4", "",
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
        if self._repair_budget_exhausted(same_assignment=False):
            constraints.append(RUN_LIMIT)
        elif self._repair_budget_exhausted(same_assignment=True):
            constraints.append("The current assignment has exhausted its repair budget.")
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
