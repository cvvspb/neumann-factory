"""Coordinate one bounded run. The Coordinator is the only writer of run state."""
from contextlib import contextmanager, ExitStack
import copy
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import sys
import uuid

from . import role, tracing
from .common import (TERMINAL, Progress, Refused, RunFacts, atomic, digest, intact, local, now, read_intact,
                     read_json, require, require_record, slug)
from .evidence import Evidence
from .project import (
    CHECK_DIRECTORY_PROBLEM, check_directory_problems, fingerprint_inputs,
    read_candidate, read_inputs, read_pinned_helper,
    read_project_configuration, read_project_inputs, read_run_configuration,
    require_committed_document_changes,
    save_snapshot, select_framework_revision, validate_config, verify_run_sources, verify_run_storage,
)
from .session import Sessions
from .tracing import observe_run

PHASES = {"building", "verifying", *TERMINAL}
MAX_RUN_REPAIRS = 10
RUN_LIMIT = "The run-wide repair limit is exhausted. Seek a human scope decision before replacement work."
UNFINISHED_CHECKS = ("Unfinished checks need investigation. Account for their effects, workers and descendants. "
                     "After they stop, explicitly retry integrate on the clean pin or cancel.")
CANDIDATE_DRIFT = "Pinned candidate HEAD or working-tree contents changed."
DOCUMENT_DRIFT = "Project guide inputs differ from the pinned verification inputs."
ORIGINAL_ASSIGNMENT = "assignments/001.md"
SECTIONS = {"run", "evidence", "sessions"}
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


def _read_record(directory):
    """Read a saved record without interpreting its sections."""
    path = local(directory, "run.json")
    require(path.is_file(), "Missing or invalid run record: " + str(path))
    try:
        record = read_json(path)
    except ValueError as error:
        raise Refused(f"Invalid run record {path}: {error}") from error
    require(isinstance(record, dict), "Invalid run record: " + str(path))
    return record


def _finished_earlier_format(record):
    """Recognise a finished run from a helper that predates the sectioned record.

    Those records kept `phase` at the top level and had a `sessions` list of their own.
    """
    return record.get("phase") in TERMINAL and not record.keys() & {"run", "evidence"}


def _validate_state(root, directory, state):
    """Check the run section before using it to derive progress or a handoff."""
    path = str(directory / "run.json")

    def valid(condition, field):
        require_record(condition, directory, field)

    require(isinstance(state, dict) and state.get("run_id") == directory.name, "Invalid run record: " + path)
    require(state.get("checkout_root") == str(root), "Run belongs to another checkout. Inspect " + path)
    phase, candidate = state.get("phase"), state.get("candidate")
    valid(isinstance(phase, str) and phase in PHASES, "phase")
    for field in ("project_id", "starting_commit", "framework_revision", "accepted_input_fingerprint",
                  "created_at", "updated_at"):
        valid(isinstance(state.get(field), str) and state[field], field)
    if candidate is None:
        valid("candidate" in state and phase in {"building", "cancelled"}, "candidate")
    else:
        valid(phase != "building" and isinstance(candidate, dict)
              and isinstance(candidate.get("commit"), str) and candidate["commit"]
              and candidate.get("status") == "" and isinstance(candidate.get("dirty_fingerprint"), str), "candidate")
    assignments = state.get("assignments")
    valid(isinstance(assignments, list) and assignments
          and all(isinstance(item, dict) and all(type(item.get(key)) is int for key in ("id", "attempt"))
                  and all(isinstance(item.get(key), str) and item[key] for key in ("path", "sha256"))
                  for item in assignments), "assignments")
    selections = state.get("role_settings")
    valid(isinstance(selections, dict) and set(selections) == set(role.RUN_ROLES)
          and all(isinstance(item, dict) and all(isinstance(item.get(field), str) for field in role.ROLE_FIELDS)
                  and isinstance(item.get("sources"), dict)
                  and all(isinstance(item["sources"].get(field), str) for field in role.ROLE_FIELDS)
                  for item in selections.values()), "role_settings")
    valid(isinstance(state.get("config"), dict), "config")
    valid(type(state.get("run_repairs")) is int, "run_repairs")
    required = state.get("required_check_ids")
    valid(isinstance(required, list) and all(isinstance(item, str) for item in required), "required_check_ids")
    for field, keys in (("inputs", ("role", "source", "path", "sha256")), ("history", ("at", "event", "reason"))):
        rows = state.get(field)
        valid(isinstance(rows, list) and all(isinstance(item, dict) and item.keys() >= set(keys)
                                             and all(isinstance(item[key], str) and item[key] for key in keys)
                                             for item in rows), field)
    original = assignments[0]
    valid(original["id"] == 1 and original["path"] == ORIGINAL_ASSIGNMENT, "original assignment")
    manifest = [(item["role"], item["source"], item["sha256"]) for item in state["inputs"]]
    fingerprint = fingerprint_inputs(state["framework_revision"], [*manifest, _agreement_identity(original)])
    valid(fingerprint == state["accepted_input_fingerprint"], "saved input fingerprint")


def _agreement_identity(original):
    return ("agreement", original["path"], original["sha256"])


def _saved_runs(root):
    """Load every run in the selected checkout while holding its lock."""
    for entry in sorted(local(root, ".agent/runs").iterdir()):
        if entry.name in {".coordinator.lock", ".builder.lock"}:
            continue
        directory = local(root, ".agent/runs/" + slug(entry.name))
        require(directory.is_dir(), "Unexpected entry in run storage: " + str(directory))
        if not _finished_earlier_format(_read_record(directory)):
            yield Run.read(root, directory.name)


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
    """Reserve one worker or reconcile the selected invocation without starting a worker."""
    if args.recover or args.abandon:
        with lock_checkout(project):
            instance = Run.open(project, None)
            invocation_id = slug(args.recover or args.abandon)
            result = (instance.abandon(invocation_id) if args.abandon
                      else instance.settle(invocation_id, recovery=True))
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
            run = instance.directory
            worker, checkout, fingerprint = instance.prepare_dispatch(requested_role)
            assignment = _read_saved_assignment(run, instance.progress.assignment)
            instructions = role.read_instructions(run, instance.inputs, worker)
            worker_fds = leases.enter_context(lock_builder(project)) if worker == "builder" else ()
            dispatch = instance.reserve(worker, checkout, fresh=requested_role is not None, fallback=fallback)
            worker_fds += (leases.enter_context(dispatch.lease()),)
            instance._save(f"{worker}-dispatch", f"Reserved {worker} invocation {dispatch.id}.")
        directory, selection = dispatch.directory, instance.facts.role_settings[worker]

        def observe(current):
            observed = read_candidate(project)
            _, checked = current._read_checked_inputs(observed, dispatch=True)
            return observed == checkout and checked == fingerprint

        @contextmanager
        def startup():
            with lock_checkout(project):
                current = Run.open(project, None)
                current.sessions.require_current_coordinator()
                require(current.directory == run, "Active run changed before worker startup.")
                require(observe(current), "Checkout or accepted inputs changed before worker startup.")
                current.require_current_invocation(dispatch.id, checkout)
                report = directory / "report.json"
                require(not report.exists() and not report.is_symlink(),
                        "The assigned report path already exists before worker startup.")
                yield

        def revalidate_return():
            require(observe(instance), "Checkout or review inputs changed while the worker was running.")

        record, plugin, trace_env = dispatch.launch(instructions, assignment, brief, startup=startup,
                                                    revalidate_return=revalidate_return, worker_fds=worker_fds)
        summary = {"capture_directory": str(directory), **record}
        try:
            with lock_checkout(project):
                current = Run.open(project, None)
                require(current.directory == run, "The originating run is no longer active.")
                require(dispatch.generation == current.sessions.summary().generation,
                        "Coordinator ownership changed. The current Coordinator can recover this invocation.")
                with current.observe_updates() as receipt:
                    summary.update(current.settle(dispatch.id))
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
    """One loaded run. The Coordinator's commands change it within the checkout lock.

    Run owns the `run` section and sequences Evidence and Sessions, which own the rest.
    """

    def __init__(self, root, framework, directory, state, evidence=None, sessions=None):
        self.root = root
        self.framework = framework
        self.directory = directory
        self._state = state
        self.facts = RunFacts(
            run_id=state["run_id"], project_id=state["project_id"], checkout_root=state["checkout_root"],
            created_at=state["created_at"], framework_revision=state["framework_revision"],
            starting_commit=state["starting_commit"], config=state["config"],
            required_check_ids=tuple(state["required_check_ids"]), role_settings=state["role_settings"],
            original_assignment=dict(state["assignments"][0]))
        self.evidence = Evidence.load(directory, evidence, self.facts)
        self.sessions = Sessions.load(directory, sessions, self.facts)
        self._saved_blocker_count = 0

    @classmethod
    def read(cls, root, run_id, framework=None):
        """Load any run of this checkout."""
        return cls._load(root, local(root, ".agent/runs/" + slug(run_id)), framework)

    @classmethod
    def inspect(cls, directory):
        """Load a run's records from a copy kept outside its checkout, for reading only."""
        directory = Path(directory).resolve()
        section = _read_record(directory).get("run")
        root = section.get("checkout_root") if isinstance(section, dict) else None
        return cls._load(Path(root) if isinstance(root, str) else None, directory, None)

    @classmethod
    def _load(cls, root, directory, framework):
        record = _read_record(directory)
        require(record.keys() == SECTIONS and all(record.values()),
                f"Run {directory.name} does not use the sectioned run format: {directory / 'run.json'}. Use the pinned "
                f"Factory helper at revision {record.get('framework_revision', 'unknown')}.")
        _validate_state(root, directory, record["run"])
        run = cls(root, framework, directory, record["run"], record["evidence"], record["sessions"])
        require_record(run.evidence.producers() == run.sessions.producers(), directory, "report producers")
        return run

    @classmethod
    def open(cls, root, framework):
        """Open the sole active run in this checkout."""
        active = []
        for saved in _saved_runs(root):
            if saved.progress.phase not in TERMINAL:
                active.append(saved)
            else:
                require(not saved.captured.unfinished,
                        "Terminal run has unfinished checks; inspect the record and workers: " + saved.facts.run_id)
        require(active, "No active run in this checkout. Inspect saved or archived run files directly.")
        require(len(active) == 1, "Multiple active runs in this checkout. Inspect these records under .agent/runs/ — "
                + ", ".join(saved.facts.run_id for saved in active))
        active[0].framework = framework
        return active[0]

    @classmethod
    def create(cls, root, framework, args):
        """Pin the agreement, assignment and role choices and write the initial handoff."""
        for previous in _saved_runs(root):
            run_id = previous.facts.run_id
            require(not previous.captured.unfinished,
                    "Earlier run has unfinished checks; inspect the record and workers before replacement: " + run_id)
            require(previous.progress.phase in TERMINAL, "Another run is active: " + run_id)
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
                 "assignments": [original], "role_settings": selections,
                 "run_repairs": 0, "history": []}
        instance = cls(root, framework, run, state)
        instance.sessions.take_over(instance.progress)
        instance._save("start", "Saved the original assignment as the accepted agreement.")
        result = {"run_id": run_id, "phase": state["phase"], "handoff": str(run / "handoff.md"),
                  "accepted_input_fingerprint": fingerprint, "original_assignment": original["path"],
                  "next_action": state["next_action"]}
        result.update(observe_run(instance, "run_started"))
        return result

    @property
    def progress(self):
        state = self._state
        return Progress(phase=state["phase"], candidate=state["candidate"],
                        accepted_input_fingerprint=state["accepted_input_fingerprint"],
                        assignment=dict(state["assignments"][-1]),
                        integration=sum(entry["event"] == "integrate" for entry in state["history"]))

    @property
    def captured(self):
        """Summarise the evidence as it bears on the present progress."""
        return self.evidence.summary(self.progress)

    @property
    def assignments(self):
        return tuple(dict(item) for item in self._state["assignments"])

    @property
    def inputs(self):
        return tuple(dict(item) for item in self._state["inputs"])

    @property
    def updated_at(self):
        return self._state["updated_at"]

    def read_agreement(self):
        """Return the original assignment after checking its saved hash."""
        return _read_saved_assignment(self.directory, self.facts.original_assignment)

    def prepare_dispatch(self, requested_role):
        """Select the worker and observe the checkout and inputs it will use."""
        self.sessions.require_current_coordinator()
        captured, progress = self.captured, self.progress
        require(not captured.unfinished, UNFINISHED_CHECKS)
        worker, _ = role.select_worker(progress.phase, self.facts.role_settings, requested_role)
        if requested_role is None and progress.phase == "verifying":
            require(not captured.outstanding,
                    "Inspect failed or missing checks. Retry integrate or dispatch --role observer for diagnosis.")
        checkout = read_candidate(self.root)
        _, fingerprint = self._read_checked_inputs(checkout, dispatch=True)
        if worker == "verifier":
            require(progress.phase == "verifying" and progress.candidate is not None,
                    "Integrate the candidate before dispatching a delivery Verifier.")
        return worker, checkout, fingerprint

    def reserve(self, worker, checkout, *, fresh, fallback):
        """Reserve the worker's slot. A new review withdraws the previous one."""
        dispatch = self.sessions.begin_dispatch(worker, self.progress, self.captured, checkout,
                                                fresh=fresh, fallback=fallback)
        if worker == "verifier":
            self.evidence.begin_review(dispatch.id)
        return dispatch

    def require_current_invocation(self, invocation_id, checkout):
        captured = self.captured
        require(not captured.unfinished, UNFINISHED_CHECKS)
        self.sessions.require_current(invocation_id, self.progress, captured, checkout)

    def abandon(self, invocation_id):
        """Close an invocation whose worker stopped without a trustworthy outcome."""
        invocation = self._settling(invocation_id)
        require(not invocation["settled"], "Invocation is already settled. Use --recover to read its recorded outcome.")
        self.sessions.abandon(invocation_id)
        self.evidence.end_review(invocation_id)
        self._save("dispatch-abandoned", f"Abandoned {invocation['role']} invocation {invocation_id}.")
        return {"run_id": self.facts.run_id, **self.sessions.status(invocation_id)}

    def settle(self, invocation_id, *, recovery=False):
        """Settle a finished invocation once without changing a newer decision."""
        if self._settling(invocation_id)["settled"]:
            return {"run_id": self.facts.run_id, **self.sessions.status(invocation_id)}

        def revalidate():
            checkout = read_candidate(self.root)
            self.require_current_invocation(invocation_id, checkout)
            self._read_checked_inputs(checkout, dispatch=True)

        producer = self.sessions.accept_capture(invocation_id, revalidate)
        outcome = self.evidence.accept_return(producer, self.progress)
        self.sessions.settle(producer, outcome, recovery=recovery)
        description = (f"Settled {producer.role} invocation {invocation_id} as "
                       + (f"failed. {outcome.problem}" if outcome.problem else "registered."))
        status = self._save("dispatch-recovered" if recovery else "dispatch-return", description)
        return {"run_id": self.facts.run_id, **self.sessions.status(invocation_id),
                "next_action": status["next_action"]}

    def _settling(self, invocation_id):
        self.sessions.require_current_coordinator()
        verify_run_sources(self.facts.framework_revision, self._state["inputs"])
        invocation = next((item for item in self.sessions.summary().invocations
                           if item["invocation_id"] == invocation_id), None)
        require(invocation, f"Invocation {invocation_id} does not belong to the active run.")
        return invocation

    def integrate(self):
        """Persist the clean pin, then capture outstanding checks under the checkout lock."""
        state = self._state
        self.sessions.require_current_coordinator()
        # The checkout lock prevents a new dispatch from reserving while integrating.
        with lock_builder(self.root):
            pass
        candidate = read_candidate(self.root)
        entries, fingerprint = self._read_checked_inputs(candidate)
        require(not candidate["status"], "Integration needs a clean committed candidate:\n" + candidate["status"])
        activities = []
        initial = state["phase"] == "building"
        if initial:
            latest = self.sessions.summary().latest("builder")
            require(not latest or latest["settled"], "Settle the Builder invocation before integration: "
                    + (latest or {}).get("invocation_id", "") + ". Inspect with resume.")
            if latest and latest["outcome"] != "registered":
                activities.append(f"Builder handoff {latest['invocation_id']} was {latest['outcome']}."
                                  f" {latest['return_problem']}")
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
        if self.captured.unfinished:
            self.evidence.interrupt_unfinished()
            activities.append("Recorded unfinished checks as interrupted after Coordinator investigation.")
        outstanding = self.captured.outstanding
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
            result = self.evidence.run_check(check_id, self.progress, observed, checked, self._save,
                                             self._read_checked_inputs)
            checks.append(result)
            if result["outcome"] == "interrupted":
                break
        result = {**self.refresh_handoff(), "candidate_commit": candidate["commit"], "checks": checks}
        if problem:
            result["check_problem"] = problem
        if self.captured.outstanding or result["mismatches"]:
            result["exit_code"] = 1
        return result

    def repair(self, *, assignment=None):
        """Start a bounded new attempt or revised assignment, releasing the pin."""
        state = self._state
        self.sessions.require_current_coordinator()
        require(not self.captured.unfinished, UNFINISHED_CHECKS)
        self._read_checked_inputs(allow_drift=True)
        require(not self._repair_budget_exhausted(), "Repair budget exhausted. " + RUN_LIMIT)
        require(assignment is not None or state["phase"] == "verifying"
                or self.sessions.problem("builder", self.progress),
                "Repair requires verification or a recorded Builder failure.")
        description = self._advance_assignment(new_assignment=assignment)
        self.evidence.invalidate(description)
        return self._save("repair", description)

    def cancel(self, *, reason=None):
        """Stop delivery after accounting for workers, retaining the original evidence."""
        state = self._state
        self.sessions.require_current_coordinator()
        description = "Cancelled the run."
        if self.captured.unfinished:
            self.evidence.interrupt_unfinished()
            description += " Recorded unfinished checks as interrupted after Coordinator investigation."
        state["phase"] = "cancelled"
        if reason:
            description += f" Coordinator note — {reason}"
        return self._save("cancel", description)

    def takeover(self):
        """Record the new Coordinator without transferring or repeating work."""
        read_pinned_helper(self.framework, self.facts.framework_revision)
        self.sessions.take_over(self.progress)
        return self._save("takeover", "Recorded explicit Coordinator takeover.")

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
        problems = self._find_mismatches(read_candidate(self.root))
        require(not problems, "; ".join(problems))
        require(not self.captured.unfinished, UNFINISHED_CHECKS)
        problems = self.evidence.completion_problems(self.progress)
        require(not problems, "; ".join(problems))

    def complete_if_verified(self):
        """Save completion once the current pin and evidence qualify."""
        state = self._state
        self.sessions.require_current_coordinator()
        require(state["phase"] == "verifying", "Completion requires the verifying phase.")
        self._verify_completion()
        status = self._save("complete", "Current candidate, accepted inputs, required checks and verifier hashes agree.")
        return {**status, "candidate_commit": state["candidate"]["commit"],
                "verifier_report": self.captured.review_report}

    def refresh_handoff(self):
        """Report current drift and rewrite only the generated handoff."""
        candidate = read_candidate(self.root)
        status = self._status(candidate, self._find_mismatches(candidate))
        atomic(local(self.directory, "handoff.md"), self._render_handoff(status))
        return status

    def _status(self, candidate, problems):
        """Use the same observations in the saved next action, handoff and command response."""
        run, state, captured, sessions = self.directory, self._state, self.captured, self.sessions.summary()
        return {"run_id": state["run_id"], "phase": state["phase"], "original_assignment": state["assignments"][0]["path"],
                "unresolved_invocations": [{key: value for key, value in item.items() if key not in {"settled", "recovered"}}
                                           for item in sessions.unsettled],
                "starting_commit": state["starting_commit"], "checkout": candidate,
                "candidate": state["candidate"], "mismatches": problems,
                "framework_revision": state["framework_revision"], "role_settings": state["role_settings"],
                "unfinished_check_ids": [item["id"] for item in captured.unfinished],
                "unfinished_checks": list(captured.unfinished),
                "constraints": self._constraints(problems, captured),
                "next_action": self._derive_next_action(problems, captured, sessions),
                "handoff": str(run / "handoff.md")}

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
        configuration = read_run_configuration(self.root, self.directory, state["config"], sources)
        if dispatch or self.framework is None:
            # Dispatch also works from a matching helper copied outside its Git checkout.
            verify_run_sources(state["framework_revision"], sources)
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
        problems.extend(self.evidence.integrity_problems())
        return problems

    def _save(self, event, reason):
        """Atomically replace the authoritative state before regenerating the handoff."""
        run = self.directory
        prepared = self
        if event == "complete":
            # Prepare terminal output while the live state still supports verification.
            prepared = copy.copy(self)
            prepared._state = {**self._state, "phase": "complete", "history": list(self._state["history"])}
        state = prepared._state
        unfinished = self.captured.unfinished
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
        status = prepared._status(checkout, problems)
        handoff = local(run, "handoff.md")
        require(not handoff.exists() or handoff.is_file(), "Invalid handoff path: " + str(handoff))
        timestamp = now()
        state["next_action"] = status["next_action"]
        state["history"].append({"at": timestamp, "event": event, "reason": reason})
        handoff_data = prepared._render_handoff(status)
        record = local(run, "run.json")
        record_data = json.dumps({"run": dict(state, updated_at=timestamp), "evidence": self.evidence.to_record(),
                                  "sessions": self.sessions.to_record()}, indent=2).encode() + b"\n"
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

    def _derive_next_action(self, mismatches, captured, sessions):
        """Describe the next useful step without changing progress or granting approval."""
        state = self._state
        if state["phase"] == "complete":
            return "Accepted result verified. Stop this bounded run."
        if state["phase"] == "cancelled":
            return "Run cancelled. Stop delivery and retain the run record for inspection."
        if captured.unfinished:
            return UNFINISHED_CHECKS
        try:
            self.sessions.require_current_coordinator()
        except Refused as error:
            return str(error)
        for item in sessions.unsettled:
            return f"{item['role'].capitalize()} invocation {item['invocation_id']}: " + item["next_action"]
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
            return self._building_action(captured)
        return self._verification_action(captured)

    def _building_action(self, captured):
        if captured.builder_returned:
            return "Review the Builder's changes, commit authorised work and run `integrate`."
        problem = self.sessions.problem("builder", self.progress)
        if problem:
            return (problem + " Review the settled Builder's changes. Commit and integrate suitable work, "
                    "or dispatch a Builder with the saved settings.")
        return "Run `dispatch` for the Builder, or review and integrate work produced by the Coordinator."

    def _verification_action(self, captured):
        if captured.outstanding:
            return ("Inspect outstanding checks and retry with integrate on the same clean pin: "
                    + ", ".join(captured.outstanding) + ". " + self._repair_options())
        if captured.review_report:
            problems = self.evidence.completion_problems(self.progress)
            if problems:
                return (f"Inspect the current Verifier report: {'; '.join(problems)} "
                        "Obtain fresh verification if appropriate, or stop. " + self._repair_options())
            return "Required checks and the current Verifier report qualify. Run `complete` to validate and close the run."
        problem = self.sessions.problem("verifier", self.progress)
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
        rows.extend(self.captured.lines)
        rows += ["", "## Worker invocations", ""]
        for item in self.sessions.summary().invocations:
            detail = item.get("return_problem") or item.get("next_action") or item.get("report_id")
            rows.append(f"- {item['role']} {item['invocation_id']} — {item['outcome']}. {detail or ''}")
        rows += ["", "## Saved role settings", ""]
        for name, settings in state["role_settings"].items():
            values = ", ".join(f"{field} {settings[field]} ({settings['sources'][field]})"
                               for field in role.ROLE_FIELDS)
            rows.append(f"- {name}: {values}")
            problem = self.sessions.problem(name, self.progress)
            if problem:
                rows.append(f"  - {problem}")
        rows += ["", "## Accepted input snapshots", ""]
        rows += [f'- {x["role"]}: {x["source"]} → {x["path"]}' for x in state["inputs"]]
        rows += ["", "## Recent history / completed work", ""]
        rows += [f'- {h["at"]} {h["event"]}: {h["reason"]}' for h in state["history"][-12:]]
        return ("\n".join(rows) + "\n").encode()

    def _constraints(self, mismatches, captured):
        state = self._state
        if state["phase"] in TERMINAL:
            return []
        constraints = list(mismatches)
        if captured.unfinished:
            constraints.append(UNFINISHED_CHECKS)
        if self._repair_budget_exhausted():
            constraints.append(RUN_LIMIT)
        if state["phase"] == "verifying":
            if captured.outstanding:
                constraints.append("Outstanding required checks: " + ", ".join(captured.outstanding))
            elif captured.review_report:
                constraints.extend(self.evidence.completion_problems(self.progress))
            else:
                constraints.append("A fresh Verifier report is required.")
        for worker in ("builder", "verifier"):
            problem = self.sessions.problem(worker, self.progress)
            if problem:
                constraints.append(problem)
        try:
            self.sessions.require_current_coordinator()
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
                receipt.update(observe_run(self, event, blocker_count=self._saved_blocker_count))
