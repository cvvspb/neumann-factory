"""Coordinate one bounded run. The Coordinator is the only writer of run state."""
from contextlib import contextmanager, ExitStack
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import sys
import uuid

from . import role, session, tracing
from .common import TERMINAL, Refused, atomic, digest, git, intact, local, now, read_intact, read_json, require, slug
from .evidence import Evidence, has_unfinished_checks, valid_check_observation, valid_check_status
from .project import (
    CHECK_DIRECTORY_PROBLEM, check_directory_problems, fingerprint_inputs,
    read_candidate, read_inputs, read_pinned_helper,
    read_project_configuration, read_project_inputs, read_run_configuration,
    require_committed_document_changes,
    save_snapshot, select_framework_revision, validate_config, verify_dispatch_sources, verify_run_storage,
)
from .tracing import observe_run

PHASES = {"building", "verifying", *TERMINAL}
MAX_RUN_REPAIRS = 10
RUN_LIMIT = "The run-wide repair limit is exhausted. Seek a human scope decision before replacement work."
UNFINISHED_CHECKS = ("Unfinished checks need investigation. Account for their effects, workers and descendants. "
                     "After they stop, explicitly retry integrate on the clean pin or cancel.")
CANDIDATE_DRIFT = "Pinned candidate HEAD or working-tree contents changed."
DOCUMENT_DRIFT = "Project guide inputs differ from the pinned verification inputs."
ORIGINAL_ASSIGNMENT = "assignments/001.md"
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
    for field in ("starting_commit", "framework_revision", "accepted_input_fingerprint", "created_at", "updated_at"):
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
    _validate_input_manifest(state, invalid)
    require(all(type(item["session_index"]) is int and 0 <= item["session_index"] < len(state["sessions"])
                for item in state["reports"]), invalid + " (report provenance)")
    reviews = [item["id"] for item in state["reports"] if item["kind"] == "verifier"]
    require(state["active_verifier"] is None or state["active_verifier"] in reviews,
            invalid + " (active_verifier)")
    invocations = state.get("invocations", [])
    require(isinstance(invocations, list) and all(isinstance(item, dict)
            and isinstance(item.get("id"), str) and str(uuid.UUID(item["id"])) == item["id"]
            and item.get("role") in role.REPORT_ROLES and isinstance(item.get("context"), dict)
            and isinstance(item.get("requested"), dict)
            and (item.get("settlement") is None or isinstance(item["settlement"], dict))
            for item in invocations) and len({item["id"] for item in invocations}) == len(invocations),
            invalid + " (worker invocations)")
    return run, state


def _agreement_identity(original):
    return ("agreement", original["path"], original["sha256"])


def _validate_input_manifest(state, invalid):
    entries = state["inputs"]
    require(all(isinstance(item[key], str) and item[key] for item in entries
                for key in ("role", "source", "path", "sha256")), f"{invalid} (inputs)")
    manifest = [(item["role"], item["source"], item["sha256"]) for item in entries]
    # Older records still participate in checkout-wide run selection.
    if "change" not in state:
        original = state["assignments"][0]
        require(original["id"] == 1 and original["path"] == ORIGINAL_ASSIGNMENT,
                f"{invalid} (original assignment)")
        manifest.append(_agreement_identity(original))
    fingerprint = fingerprint_inputs(state["framework_revision"], manifest)
    require(fingerprint == state["accepted_input_fingerprint"], f"{invalid} (saved input fingerprint)")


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


@contextmanager
def lock_invocation(run, invocation):
    """Keep the invocation live while its launcher or worker holds the lease."""
    path = local(run, session.capture_directory(invocation) + "/worker.lock")
    with path.open("r+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused(f"Invocation {invocation['id']} is still active. Wait for it to stop.")
        yield lock.fileno()


def _latest_invocation(state, worker):
    return next((item for item in reversed(state["invocations"]) if item["role"] == worker), None)


def _unsettled(state, worker=None):
    return [item for item in state["invocations"] if item.get("settlement") is None
            and (worker is None or item["role"] == worker)]


def _resume_session(run, latest):
    if latest and latest["settlement"]["outcome"] != "abandoned":
        try:
            record, artifact = session.read_terminal(run, latest)
        except (OSError, ValueError, KeyError, TypeError, Refused):
            return None
        if (artifact == latest["settlement"]["capture"] and record["continuable"]
                and record["exit_status"] == 0 and not record["mismatches"] and not record.get("interrupted")
                and not record.get("review_problem")):
            return record["session_id"]
    return None


def dispatch_session(project, args):
    """Reserve one worker or reconcile the selected invocation without starting a worker."""
    if args.recover or args.abandon:
        with lock_checkout(project):
            instance = Run.open(project, None)
            invocation = instance.find_invocation(args.recover or args.abandon)
            result = instance.reconcile(invocation, abandon=bool(args.abandon), recovery=bool(args.recover))
        print(json.dumps(result, indent=2))
        return 0
    brief = _read_assignment(args.brief_path) if args.brief_path is not None else None
    status, fallback = _dispatch_once(project, args.role, brief)
    if fallback:
        status, _ = _dispatch_once(project, args.role, brief, fallback=fallback)
    return status


def _dispatch_once(project, requested_role, brief, *, fallback=None):
    with ExitStack() as leases:
        with lock_checkout(project):
            instance = Run.open(project, None)
            state, run = instance._state, instance.directory
            instance._require_coordinator()
            require(not has_unfinished_checks(state), UNFINISHED_CHECKS)
            worker, selection = role.select_worker(state, requested_role)
            if requested_role is None and state["phase"] == "verifying":
                require(not instance.evidence.outstanding_required_checks(),
                        "Inspect failed or missing checks. Retry integrate or dispatch --role observer for diagnosis.")
            pending = _unsettled(state, worker)
            require(not pending, "Reconcile the unresolved invocation before another " + worker
                    + " launch: " + ", ".join(item["id"] for item in pending))
            checkout = read_candidate(project)
            _, fingerprint = instance._read_checked_inputs(checkout, dispatch=True)
            if worker == "verifier":
                require(state["phase"] == "verifying" and state["candidate"] is not None,
                        "Integrate the candidate before dispatching a delivery Verifier.")
            assignment = _read_saved_assignment(run, state["assignments"][-1])
            role.read_instructions(run, state, worker)
            context = session.dispatch_context(state, worker, checkout)
            latest = _latest_invocation(state, worker)
            if fallback:
                require(fallback["run_id"] == run.name and latest and latest["id"] == fallback["dispatch_id"]
                        and latest["context"] == context, "The dispatch context changed before fresh fallback.")
                terminal, artifact = session.read_terminal(run, latest)
                require(latest["settlement"]["capture"] == artifact and terminal["resume_unavailable"],
                        "The resume refusal cannot support fresh fallback.")
            invocation = {"id": str(uuid.uuid4()), "role": worker, "context": context,
                          "requested": role.get_requested_settings(selection),
                          "resume_session": (_resume_session(run, latest)
                                             if requested_role is None and not fallback and worker != "observer"
                                             else None),
                          "fallback_from": latest["id"] if fallback else None}
            directory = local(run, session.capture_directory(invocation))
            require(git(project, "check-ignore", "-q", "--no-index",
                        str(directory.relative_to(project)) + "/", ok=False).returncode == 0,
                    "The capture directory must be ignored by Git.")
            worker_fds = leases.enter_context(lock_builder(project)) if worker == "builder" else ()
            directory.parent.mkdir(exist_ok=True)
            directory.mkdir()
            (directory / "worker.lock").touch(exist_ok=False)
            worker_fds += (leases.enter_context(lock_invocation(run, invocation)),)
            state["invocations"].append(invocation)
            if worker == "verifier":
                state["active_verifier"] = None
            instance._save(f"{worker}-dispatch", f"Reserved {worker} invocation {invocation['id']}.")

        @contextmanager
        def startup():
            with lock_checkout(project):
                current = Run.open(project, None)
                current._require_coordinator()
                require(current.directory == run, "Active run changed before worker startup.")
                observed = read_candidate(project)
                _, checked = current._read_checked_inputs(observed, dispatch=True)
                require(observed == checkout and checked == fingerprint,
                        "Checkout or accepted inputs changed before worker startup.")
                current._validate_invocation_context(current.find_invocation(invocation["id"]), observed)
                report = directory / "report.json"
                require(not report.exists() and not report.is_symlink(),
                        "The assigned report path already exists before worker startup.")
                yield

        def revalidate_return():
            observed = read_candidate(project)
            _, checked = instance._read_checked_inputs(observed, dispatch=True)
            require(observed == checkout and checked == fingerprint,
                    "Checkout or review inputs changed while the worker was running.")

        record, plugin, trace_env = session.capture_worker(
            project, run, state, assignment, brief, invocation, startup=startup,
            revalidate_return=revalidate_return, worker_fds=worker_fds)
        summary = {"capture_directory": str(directory), **record}
        try:
            with lock_checkout(project):
                current = Run.open(project, None)
                require(current.directory == run, "The originating run is no longer active.")
                saved = current.find_invocation(invocation["id"])
                require(saved["context"]["coordinator_generation"] == session.coordinator_generation(current._state),
                        "Coordinator ownership changed. The current Coordinator can recover this invocation.")
                with current.observe_updates() as receipt:
                    summary.update(current.reconcile(saved))
                summary.update(receipt)
        except (OSError, ValueError, KeyError, TypeError, Refused) as error:
            summary.update(return_problem=str(error), recoverable_capture=True)
        if plugin and tracing.tracing_plugin(project, run) == plugin:
            summary.update(tracing.notify_worker(project, plugin, directory, record, "worker_outcome", trace_env))
        if record["resume_unavailable"] and not summary.get("recoverable_capture") and not record.get("review_problem"):
            print(f"{worker.capitalize()} conversation unavailable. See {directory}.", file=sys.stderr)
            return 2, record
        print(json.dumps(summary, indent=2))
        if summary.get("return_problem"):
            runtime_label = "Claude Code" if selection["runtime"] == "claude-code" else "Codex"
            print(f"{worker} {runtime_label} with model {selection['model']} and effort {selection['effort']}: "
                  f"{summary['return_problem']} See {directory}.", file=sys.stderr)
        if record.get("interrupted"):
            return 130, None
        status = record["exit_status"]
        if status is None or summary.get("return_problem"):
            return (status if type(status) is int and status > 0 else 2), None
        return (status if status >= 0 else 128 - status), None


def _configured_check_ids(config):
    return sorted(check["id"] for check in config["checks"])


def _read_assignment(source):
    path = Path(source)
    require(path.is_file(), f"Expected a readable assignment file: {path}")
    data = path.read_bytes()
    require(data.decode().strip(), "Assignment must be nonempty.")
    return data


def _save_assignment(run, data, number):
    path = f"assignments/{number:03d}.md"
    atomic(local(run, path), data)
    return {"id": number, "path": path, "sha256": digest(data), "attempt": 1}


def _read_saved_assignment(run, assignment):
    saved = read_intact(run, assignment)
    require(saved is not None, "Saved assignment altered or missing: " + assignment["path"])
    return saved


class Run:
    """One loaded run for a single Coordinator command, within the checkout lock."""

    def __init__(self, root, framework, directory, state):
        require("invocations" in state and "change" not in state and "repair_limit" not in state,
                f"Run {state['run_id']} uses its original run format. "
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
        assignment = _read_assignment(args.assignment)
        configuration = read_project_configuration(root)
        config, _ = configuration
        revision = select_framework_revision(framework, config)
        selections = role.resolve_for_project(config, args.overrides)
        _, entries = read_inputs(root, framework, revision, configuration)
        manifest = [(role_name, path, digest(data)) for role_name, path, data in entries]
        current = read_candidate(root)
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
        run = local(root, ".agent/runs/" + run_id)
        run.mkdir()
        original = _save_assignment(run, assignment, 1)
        fingerprint = fingerprint_inputs(revision, [*manifest, _agreement_identity(original)])
        state = {"run_id": run_id, "project_id": config["project_id"],
                 "checkout_root": str(root), "created_at": now(), "updated_at": now(),
                 "framework_revision": revision, "accepted_input_fingerprint": fingerprint,
                 "inputs": save_snapshot(run, entries), "config": config,
                 "required_check_ids": _configured_check_ids(config),
                 "starting_commit": current["commit"], "candidate": None, "phase": "building",
                 "assignments": [original], "sessions": [],
                 "role_settings": selections,
                 "run_repairs": 0,
                 "checks": [], "reports": [], "invocations": [],
                 "active_verifier": None, "history": []}
        session.record_coordinator(state)
        instance = cls(root, framework, run, state)
        instance._save("start", "Saved the original assignment as the accepted agreement.")
        result = {"run_id": run_id, "phase": state["phase"], "handoff": str(run / "handoff.md"),
                  "accepted_input_fingerprint": fingerprint, "original_assignment": original["path"],
                  "next_action": state["next_action"]}
        result.update(observe_run(root, run, state, "run_started"))
        return result

    def find_invocation(self, invocation_id):
        slug(invocation_id)
        saved = next((item for item in self._state["invocations"] if item["id"] == invocation_id), None)
        require(saved is not None, f"Invocation {invocation_id} does not belong to the active run.")
        return saved

    def _validate_invocation_context(self, invocation, checkout):
        state = self._state
        worker = invocation["role"]
        require(not has_unfinished_checks(state), UNFINISHED_CHECKS)
        require(invocation.get("settlement") is None and _latest_invocation(state, worker) is invocation,
                "Invocation is stale: it no longer owns the worker return slot.")
        require(session.dispatch_context(state, worker, checkout) == invocation["context"],
                "Invocation is stale for the current Coordinator, assignment or verification context.")

    def _invocation_status(self, invocation):
        result = {"invocation_id": invocation["id"], "role": invocation["role"]}
        if invocation.get("settlement") is not None:
            return {**result, **invocation["settlement"]}
        try:
            record, _ = session.read_terminal(self.directory, invocation)
        except (OSError, ValueError, KeyError, TypeError, Refused) as error:
            try:
                with lock_invocation(self.directory, invocation):
                    pass
            except Refused:
                return {**result, "outcome": "active", "next_action": "Wait for the worker to stop."}
            except OSError as lock_error:
                error = lock_error
            return {**result, "outcome": "unknown", "capture_problem": str(error),
                    "next_action": f"Confirm the worker stopped and account for its effects, then run "
                                   f"`dispatch --abandon {invocation['id']}`."}
        return {**result, "outcome": "terminal", "exit_status": record["exit_status"],
                "next_action": f"Run `dispatch --recover {invocation['id']}`."}

    def reconcile(self, invocation, *, abandon=False, recovery=False):
        """Settle the exact invocation once without changing a newer decision."""
        state, run = self._state, self.directory
        self._require_coordinator()
        verify_dispatch_sources(state)
        if invocation.get("settlement") is not None:
            require(not abandon, "Invocation is already settled. Use --recover to read its recorded outcome.")
            return {"run_id": run.name, **self._invocation_status(invocation)}
        if abandon:
            # A stopped worker cannot race publication or registration while we hold its lock.
            with lock_invocation(run, invocation):
                observed = self._invocation_status(invocation)
                require(observed["outcome"] != "terminal",
                        f"Invocation has a trustworthy terminal outcome. Run dispatch --recover {invocation['id']}.")
                invocation["settlement"] = {
                    "outcome": "abandoned", "report_id": None,
                    "return_problem": "Coordinator confirmed the worker stopped and accounted for its effects.",
                }
                self._save("dispatch-abandoned", f"Abandoned {invocation['role']} invocation {invocation['id']}.")
            return {"run_id": run.name, **self._invocation_status(invocation)}

        try:
            record, artifact = session.read_terminal(run, invocation)
        except (OSError, ValueError, KeyError, TypeError, Refused) as error:
            guidance = self._invocation_status(invocation)["next_action"]
            raise Refused(f"Invocation {invocation['id']} has no trustworthy terminal outcome. {guidance}") from error
        worker = invocation["role"]
        identity = invocation["context"]["identity"]
        producer = {
            "role": worker, "session_id": record["session_id"], "dispatch_id": invocation["id"], "at": now(),
            "assignment_id": identity["assignment_id"], "attempt": identity["attempt"],
            "requested": record["requested"], "observed": record["observed"], "mismatches": record["mismatches"],
            "capture": artifact, "capture_outputs": record["capture_outputs"],
            "verification": invocation["context"].get("verification"),
        }
        settlement = {"outcome": "failed", "capture": artifact, "report": record.get("report"),
                      "report_id": None, "exit_status": record["exit_status"],
                      "session_id": producer["session_id"]}
        try:
            problem = session.terminal_problem(record)
            require(not problem, problem)
            checkout = read_candidate(self.root) if worker in role.REVIEW_ROLES else None
            self._validate_invocation_context(invocation, checkout)
            self._read_checked_inputs(checkout, dispatch=True)
            worker_identity = session.session_identity(producer["session_id"])
            require(all(worker_identity not in (session.session_identity(item["session_id"]),
                                                 session.session_identity(item.get("thread_id", "unknown")))
                        for item in state["sessions"] if item["role"] != worker)
                    and producer["session_id"] != "unknown", "Worker identity is unknown or shared with another role.")
            report = record.get("report")
            require(report and report["path"] == session.capture_directory(invocation) + "/report.json",
                    "Worker did not write its assigned report.json.")
            data = read_intact(run, report)
            require(data is not None, "Worker report altered or missing after terminal capture.")
            claims = self.evidence.validate_report(worker, data, invocation["id"])
            for claimed in (claims.get("session_id"), claims.get("session", {}).get("session_id")):
                require(claimed in (None, "unknown") or
                        (isinstance(claimed, str) and session.session_identity(claimed) == worker_identity),
                        "Report claims a different worker session.")
            report_id = self.evidence.record_report(worker, report, producer)
            settlement.update(outcome="registered", report_id=report_id)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, Refused) as error:
            producer["return_problem"] = settlement["return_problem"] = str(error)
            state["sessions"].append(producer)
        invocation["settlement"] = settlement
        description = f"Settled {worker} invocation {invocation['id']} as {settlement['outcome']}."
        if settlement.get("return_problem"):
            description += " " + settlement["return_problem"]
        status = self._save("dispatch-recovered" if recovery else "dispatch-return", description)
        return {"run_id": run.name, **self._invocation_status(invocation), "next_action": status["next_action"]}

    def integrate(self):
        """Persist the clean pin, then capture outstanding checks under the checkout lock."""
        state = self._state
        self._require_coordinator()
        # The checkout lock prevents a new dispatch from reserving while integrating.
        with lock_builder(self.root):
            pass
        candidate = read_candidate(self.root)
        entries, fingerprint = self._read_checked_inputs(candidate)
        require(not candidate["status"], "Integration needs a clean committed candidate:\n" + candidate["status"])
        activities = []
        initial = state["phase"] == "building"
        if initial:
            pending = _unsettled(state, "builder")
            require(not pending, "Settle the Builder invocation before integration: "
                    + ", ".join(item["id"] for item in pending) + ". Inspect with resume.")
            latest = _latest_invocation(state, "builder")
            if latest and latest["settlement"]["outcome"] != "registered":
                activities.append(f"Builder handoff {latest['id']} was {latest['settlement']['outcome']}."
                                  f" {latest['settlement']['return_problem']}")
            problems = check_directory_problems(self.root, state["config"]["checks"])
            require(not problems, " ".join(problems))
        if initial and fingerprint != state["accepted_input_fingerprint"]:
            require_committed_document_changes(self.root, candidate["commit"], entries, state["inputs"])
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
        return self._save("takeover", "Recorded explicit Coordinator takeover.")

    def _require_coordinator(self):
        session.require_current_coordinator(self._state)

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
                "`repair FILE` for a materially revised assignment.")

    def _verify_completion(self):
        root, run, state = self.root, self.directory, self._state
        problems = self._find_mismatches(read_candidate(root))
        require(not problems, "; ".join(problems))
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
        return {"run_id": state["run_id"], "phase": state["phase"], "original_assignment": state["assignments"][0]["path"],
                "unresolved_invocations": [self._invocation_status(item) for item in _unsettled(state)],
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
            config, entries = read_project_inputs(self.root, configuration, guide_problems=guide_problems)
            framework_files = [(item["role"], item["source"], item["sha256"])
                               for item in sources if item["role"] == "framework"]
        else:
            config, entries = read_inputs(self.root, self.framework, state["framework_revision"], configuration,
                                             guide_problems=guide_problems)
            framework_files = []
        manifest = [(role, path, digest(data)) for role, path, data in entries] + framework_files
        original = _agreement_identity(state["assignments"][0])
        fingerprint = fingerprint_inputs(state["framework_revision"], [*manifest, original])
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
        original, *execution_briefs = state["assignments"]
        if not intact(run, original):
            problems.append("Original assignment altered or missing: " + original["path"])
        for artifact in state["inputs"] + execution_briefs:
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
        except Refused as error:
            return str(error)
        for item in _unsettled(state):
            observed = self._invocation_status(item)
            return f"{item['role'].capitalize()} invocation {item['id']}: " + observed["next_action"]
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
        if self.evidence.has_current_builder_return():
            return "Review the Builder's changes, commit authorised work and run `integrate`."
        problem = session.latest_session_problem(self.directory, self._state, "builder")
        if problem:
            return (problem + " Review the settled Builder's changes. Commit and integrate suitable work, "
                    "or dispatch a Builder with the saved settings.")
        return "Run `dispatch` for the Builder, or review and integrate work produced by the Coordinator."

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
                "Verifier conversation when usable with `dispatch`.")

    def _render_handoff(self, status):
        checkout = status["checkout"]
        run, state = self.directory, self._state
        assignment = state["assignments"][-1]
        try:
            assignment_text = _read_saved_assignment(run, assignment).decode()
        except (OSError, Refused):
            assignment_text = "Saved assignment unavailable. Restore the original assignment before dispatch."
        original = state["assignments"][0]
        rows = ["# Generated handoff — edits are overwritten", "", "run.json is authoritative operational state.", "",
                "Run: " + state["run_id"] + " · project: " + state["project_id"],
                "Phase: " + state["phase"],
                "Original agreement: " + original["path"],
                "Starting commit: " + state["starting_commit"],
                "Observed checkout: " + (checkout["commit"] + (" (dirty)" if checkout["status"] else " (clean)")
                                         if checkout else "unavailable"),
                "Pinned candidate: " + (state["candidate"]["commit"] if state["candidate"] else "none"),
                "Accepted inputs: " + state["accepted_input_fingerprint"],
                "Framework: " + state["framework_revision"],
                "Required checks: " + ", ".join(state["required_check_ids"]), "",
                "## Current assignment", "", assignment_text,
                *([f"Apply this brief within the original agreement at {original['path']}.", ""]
                  if assignment["id"] != original["id"] else []),
                f"Assignment {assignment['id']}, attempt {assignment['attempt']}",
                f"Repairs used: {state['run_repairs']}/{MAX_RUN_REPAIRS}", "",
                "## Constraints and next action", "",
                *status["constraints"], status["next_action"], "",
                "## Captured checks (not agent claims)", ""]
        rows.extend(self.evidence.describe_results())
        rows += ["", "## Worker invocations", ""]
        for item in state["invocations"]:
            observed = self._invocation_status(item)
            detail = observed.get("return_problem") or observed.get("next_action") or observed.get("report_id")
            rows.append(f"- {item['role']} {item['id']} — {observed['outcome']}. {detail or ''}")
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
