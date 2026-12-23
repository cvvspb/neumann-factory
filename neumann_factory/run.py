"""Coordinate one bounded run. The Coordinator is the only writer of run state."""
from contextlib import contextmanager, ExitStack
import copy
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import sys
import uuid

from . import role, tracing
from .agents import RUNTIMES
from .common import (TERMINAL, Progress, Refused, RunFacts, atomic, digest, encoded, hold_lock, intact, local, now,
                     read_intact, read_json, require, require_record, slug)
from .evidence import Evidence
from .project import (
    check_directory_problems, describe_configuration_changes, fingerprint_inputs,
    read_candidate, read_inputs, read_pinned_helper, read_project_configuration, read_project_inputs,
    require_committed_input_changes, running_revision,
    save_snapshot, select_framework_revision, validate_config, verify_run_storage,
)
from .session import Sessions
from .tracing import observe_run

PHASES = {"building", "verifying", *TERMINAL}
REPAIR_ALLOWANCE = 10       # repairs per run, and per approval once they are used
CANDIDATE_DRIFT = "Pinned candidate HEAD or working-tree contents changed."
INPUT_DRIFT = "Project guides or configuration differ from the pinned verification inputs."
ORIGINAL_ASSIGNMENT = "assignments/001.md"
SECTIONS = {"run", "evidence", "sessions"}
# History entries that also carry a decision or fact the run reports.
REPAIR_APPROVAL = "repairs-approved"
AMENDMENT = "agreement-amended"
CONFIGURATION = "configuration-changed"
UNREPORTED = "unreported-changes"
FACTORY_VERSION = "factory-version"
BUILDER_ACTIVE = "Another Builder is active in this checkout."


@dataclass(frozen=True)
class _Inputs:
    """The project's present inputs and how they compare with what the run accepted."""
    config: dict
    entries: list
    fingerprint: str
    changed: list       # problems with what the run protects
    drift: list         # problems that new work can resolve
    altered: list       # altered check outputs, which integration replaces by running the check again


class CheckoutBusy(Refused):
    """Another command holds the checkout."""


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
            raise CheckoutBusy("Another command is running in this checkout.",
                               "Wait for it. Meanwhile, resume shows the last saved state.")
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


@contextmanager
def lock_builder(root):
    """Keep Builder dispatch exclusive, including if its launcher disappears."""
    path = local(root, ".agent/runs/.builder.lock")
    require(not path.exists() or path.is_file(), "Invalid Builder lock: " + str(path))
    with hold_lock(path, BUILDER_ACTIVE) as descriptor:
        yield (descriptor,)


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


def _encode_record(sections):
    """Return the record to save, with a hash of its whole content that only `_decode_record` reads."""
    return json.dumps({**sections, "sha256": digest(encoded(sections))}, indent=2).encode() + b"\n"


def _decode_record(directory, record):
    """Return the sections of a record that is still as the Factory saved it."""
    path = directory / "run.json"
    sections = {key: value for key, value in record.items() if key != "sha256"}
    state = sections.get("run", sections)
    state = state if isinstance(state, dict) else {}
    require("sha256" in record or "integration" in state,
            f"Run {directory.name} does not use the sectioned run format with an integration number: {path}. "
            f"Use the pinned Factory helper at revision {state.get('framework_revision', 'unknown')}.")
    require(record.get("sha256") == digest(encoded(sections)), f"The run record was edited outside the Factory: {path}.",
            "Restore the file. If you cannot, set the phase of an unfinished run to cancelled and start again.")
    require_record(sections.keys() == SECTIONS and all(sections.values()) and "integration" in state, directory, "sections")
    return sections


def _has_finished(record):
    """Say if a record ends its run. Earlier formats kept `phase` at the top level."""
    section = record.get("run", record)
    phase = section.get("phase") if isinstance(section, dict) else None
    return isinstance(phase, str) and phase in TERMINAL


def _validate_state(root, directory, state):
    """Check the run section before using it to derive progress or a handoff."""
    path = str(directory / "run.json")

    def valid(condition, field):
        require_record(condition, directory, field)

    try:
        slug(directory.name)
    except Refused as error:
        raise Refused(f"Invalid run record {path}: {error}") from error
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
    integration = state["integration"]
    valid(isinstance(integration, dict) and type(integration.get("number")) is int
          and isinstance(integration.get("commit"), str), "integration")
    assignments = state.get("assignments")
    valid(isinstance(assignments, list) and assignments
          and all(isinstance(item, dict) and all(type(item.get(key)) is int for key in ("id", "attempt"))
                  and all(isinstance(item.get(key), str) and item[key] for key in ("path", "sha256"))
                  for item in assignments), "assignments")
    selections = state.get("role_settings")
    valid(isinstance(selections, dict) and selections.keys() >= set(role.RUN_ROLES)
          and all(isinstance(item, dict) and all(isinstance(item.get(field), str) for field in role.ROLE_FIELDS)
                  and isinstance(item.get("sources"), dict)
                  and all(isinstance(item["sources"].get(field), str) for field in role.ROLE_FIELDS)
                  for item in selections.values()), "role_settings")
    valid(isinstance(state.get("config"), dict) and isinstance(state["config"].get("checks"), list), "config")
    valid(type(state.get("run_repairs")) is int, "run_repairs")
    for field, keys in (("inputs", ("role", "source", "path", "sha256")), ("history", ("at", "event", "reason"))):
        rows = state.get(field)
        valid(isinstance(rows, list) and all(isinstance(item, dict) and item.keys() >= set(keys)
                                             and all(isinstance(item[key], str) and item[key] for key in keys)
                                             for item in rows), field)
    original = assignments[0]
    valid(original["id"] == 1 and original["path"] == ORIGINAL_ASSIGNMENT, "original assignment")
    valid(all(isinstance(item.get(key), str) and item[key] for item in state["history"]
              if item["event"] == AMENDMENT for key in ("path", "sha256")), "amendments")
    fingerprint = _accepted_fingerprint(state, map(_input_identity, state["inputs"]))
    valid(fingerprint == state["accepted_input_fingerprint"], "saved input fingerprint")


def _input_identity(item):
    return item["role"], item["source"], item["sha256"]


def _agreement(state):
    """Return the original assignment, then each amendment with the user's words."""
    return (dict(state["assignments"][0]),
            *({"path": item["path"], "sha256": item["sha256"], "approval": item["reason"]}
              for item in state["history"] if item["event"] == AMENDMENT))


def _accepted_fingerprint(state, manifest):
    agreement = [("agreement", item["path"], item["sha256"]) for item in _agreement(state)]
    return fingerprint_inputs(state["framework_revision"], [*manifest, *agreement])


def _active_runs(root):
    """Load every unfinished run in the selected checkout. Only a folder can hold a run."""
    active = []
    for entry in sorted(local(root, ".agent/runs").iterdir()):
        if entry.is_dir():
            directory = local(root, ".agent/runs/" + entry.name)
            record = _read_record(directory)
            if not _has_finished(record):
                active.append(Run._load(root, directory, record))
    return active


def report_active_run(root):
    """Report the active run and regenerate its handoff.

    While another command holds the checkout, report the last saved state and write nothing.
    """
    try:
        with lock_checkout(root):
            return Run.open(root).refresh_handoff()
    except CheckoutBusy as busy:
        try:
            return Run.open(root).read_status(str(busy))
        except Refused as error:    # The other command can be starting or ending the run.
            raise Refused(f"{busy} {error}", error.remedy) from error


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
    """Run one worker turn."""
    choices = {field: getattr(args, field) for field in role.ROLE_FIELDS if getattr(args, field) is not None}
    brief = _read_assignment(args.brief_path) if args.brief_path is not None else None
    status, fallback = _dispatch_once(project, args.role, choices, brief)
    if fallback:
        status, _ = _dispatch_once(project, args.role, choices, brief, fallback=fallback)
    return status


def _dispatch_once(project, requested_role, choices, brief, *, fallback=None):
    with ExitStack() as leases:
        with lock_checkout(project):
            instance = Run.open(project)
            run = instance.directory
            worker, selection, checkout, inputs = instance.prepare_dispatch(requested_role, choices)
            problems = inputs.drift + inputs.altered
            assignment = _read_saved_assignment(run, instance.progress.assignment)
            instructions = role.read_instructions(run, instance.inputs, worker)
            worker_fds = leases.enter_context(lock_builder(project)) if worker == "builder" else ()
            dispatch = instance.reserve(worker, checkout, problems, requested=selection, fresh=requested_role is not None,
                                        fallback=fallback)
            worker_fds += (leases.enter_context(dispatch.lease()),)
            instance._save(f"{worker}-dispatch", " ".join([f"Reserved {worker} invocation {dispatch.id}.", *problems]))
        directory = dispatch.directory

        def observe(current):
            observed = read_candidate(project)
            checked = current.read_worker_inputs(worker, observed)      # names any problem it refuses
            return observed == checkout and checked.fingerprint == inputs.fingerprint

        @contextmanager
        def startup():
            with lock_checkout(project):
                current = Run.open(project)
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
        summary = {"capture_directory": str(directory), "known_problems": problems, "recorded": True, **record}
        try:
            with lock_checkout(project):
                current = Run.open(project)
                require(current.directory == run, "The originating run is no longer active.")
                with current.observe_updates() as receipt:
                    summary.update(current.settle(dispatch.id))
                    summary["run"] = current.refresh_handoff()
                summary.update(receipt)
        except (OSError, ValueError, KeyError, TypeError, Refused) as error:
            summary.update(return_problem=str(error), recorded=False)
        if plugin and tracing.tracing_plugin(project, run) == plugin:
            summary.update(tracing.notify_worker(project, plugin, directory, record, "worker_outcome", trace_env))
        if record["resume_unavailable"] and summary["recorded"] and not record.get("review_problem"):
            print(f"{worker.capitalize()} conversation unavailable. See {directory}.", file=sys.stderr)
            return 2, record
        print(json.dumps(summary, indent=2))
        if summary.get("return_problem"):
            print(f"{worker} {RUNTIMES[selection['runtime']]} with model {selection['model']} and effort {selection['effort']}: "
                  f"{summary['return_problem']} See {directory}.", file=sys.stderr)
        if record.get("interrupted"):
            return 130, None
        status = record["exit_status"]
        if status is None or summary.get("return_problem"):
            return (status if type(status) is int and status > 0 else 2), None
        return (status if status >= 0 else 128 - status), None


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

    def __init__(self, root, directory, state, evidence=None, sessions=None):
        self.root = root
        self.directory = directory
        self._state = state
        self.facts = RunFacts(
            run_id=state["run_id"], project_id=state["project_id"], checkout_root=state["checkout_root"],
            created_at=state["created_at"], framework_revision=state["framework_revision"],
            starting_commit=state["starting_commit"], role_settings=state["role_settings"])
        self.evidence = Evidence.load(directory, evidence, self.facts)
        self.sessions = Sessions.load(directory, sessions, self.facts)
        self._saved_blocker_count = 0

    @classmethod
    def read(cls, root, run_id):
        """Load any run of this checkout."""
        directory = local(root, ".agent/runs/" + slug(run_id))
        return cls._load(root, directory, _read_record(directory))

    @classmethod
    def inspect(cls, directory):
        """Load a run's records from a copy kept outside its checkout, for reading only."""
        directory = Path(directory).resolve()
        record = _read_record(directory)
        section = record.get("run")
        root = section.get("checkout_root") if isinstance(section, dict) else None
        return cls._load(Path(root) if isinstance(root, str) else None, directory, record)

    @classmethod
    def _load(cls, root, directory, record):
        sections = _decode_record(directory, record)
        _validate_state(root, directory, sections["run"])
        return cls(root, directory, sections["run"], sections["evidence"], sections["sessions"])

    @classmethod
    def open(cls, root):
        """Open the sole active run in this checkout."""
        active = _active_runs(root)
        require(active, "No active run in this checkout. Inspect saved or archived run files directly.")
        require(len(active) == 1, "Multiple active runs in this checkout. Inspect these records under .agent/runs/ — "
                + ", ".join(saved.facts.run_id for saved in active))
        return active[0]

    @classmethod
    def create(cls, root, framework, args):
        """Pin the agreement, assignment and role choices and write the initial handoff."""
        active = _active_runs(root)
        require(not active, "Another run is active: " + ", ".join(saved.facts.run_id for saved in active))
        assignment = _read_assignment(args.assignment)
        configuration = read_project_configuration(root)
        config, _ = configuration
        revision = select_framework_revision(framework, config)
        selections = role.resolve_for_project(config, args.overrides)
        _, entries = read_inputs(root, framework, revision, configuration)
        running_revision(revision, [{"role": kind, "source": path, "sha256": digest(data)} for kind, path, data in entries])
        current = read_candidate(root)
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
        run = local(root, ".agent/runs/" + run_id)
        run.mkdir()
        original = _save_assignment(run, assignment, 1)
        state = {"run_id": run_id, "project_id": config["project_id"],
                 "checkout_root": str(root), "created_at": now(), "updated_at": now(),
                 "framework_revision": revision,
                 "inputs": save_snapshot(run, entries), "config": config,
                 "starting_commit": current["commit"], "candidate": None, "phase": "building",
                 "integration": {"number": 0, "commit": current["commit"]},     # the last one, or the start
                 "assignments": [original], "role_settings": selections,
                 "run_repairs": 0, "history": []}
        fingerprint = _accepted_fingerprint(state, map(_input_identity, state["inputs"]))
        state["accepted_input_fingerprint"] = fingerprint
        instance = cls(root, run, state)
        instance.sessions.take_over(instance.progress)
        status = instance._save("start", "Saved the original assignment as the accepted agreement.")
        result = {**status, "accepted_input_fingerprint": fingerprint}
        result.update(observe_run(instance, "run_started"))
        return result

    @property
    def progress(self):
        state = self._state
        return Progress(phase=state["phase"], candidate=state["candidate"],
                        integration=state["integration"]["number"] if state["candidate"] else None,
                        assignment=dict(state["assignments"][-1]),
                        config=state["config"], configuration_changes=tuple(self._reported(CONFIGURATION)),
                        agreement=_agreement(state))

    def _reported(self, event):
        return [entry["reason"] for entry in self._state["history"] if entry["event"] == event]

    @property
    def factory_versions(self):
        """Return each Factory version that changed this run, in order."""
        return [self.facts.framework_revision, *self._reported(FACTORY_VERSION)]

    @property
    def captured(self):
        """Summarise the evidence as it bears on the present progress."""
        return self.evidence.summary(self.progress, self._latest_review())

    @property
    def completion(self):
        """Say what blocks completion, or name the saved files that it rests on."""
        return self.evidence.judge_completion(self.progress, self._latest_review())

    def _latest_review(self):
        return self.sessions.summary().latest("verifier")

    @property
    def assignments(self):
        return tuple(dict(item) for item in self._state["assignments"])

    @property
    def inputs(self):
        return tuple(dict(item) for item in self._state["inputs"])

    @property
    def updated_at(self):
        return self._state["updated_at"]

    @property
    def timeline(self):
        """Return what happened in the run, in order, with the time and the reason."""
        return tuple({key: entry[key] for key in ("at", "event", "reason")} for entry in self._state["history"])

    @property
    def repairs(self):
        approvals = self._reported(REPAIR_APPROVAL)
        return {"used": self._state["run_repairs"], "allowed": REPAIR_ALLOWANCE * (1 + len(approvals)),
                "approvals": approvals}

    def read_agreement(self):
        """Return the text of the original assignment and each amendment after checking their hashes."""
        return [_read_saved_assignment(self.directory, item).decode() for item in self.progress.agreement]

    def _begin(self):
        """Check ownership and record what interrupted commands left behind.

        Refuse while a check still runs. A worker that still runs keeps its invocation.
        """
        self.sessions.require_current_coordinator()
        self._running_revision()
        self._interrupt_stopped_checks()
        for item in self.sessions.summary().unsettled:
            if item["outcome"] == "finished":
                self.settle(item["invocation_id"], recovery=True)
            elif item["outcome"] == "stopped":
                self.sessions.settle_lost(item["invocation_id"])
                self._save("dispatch-lost", f"The {item['role']} of invocation {item['invocation_id']} stopped "
                                            "without a usable result.")

    def _interrupt_stopped_checks(self):
        stopped = self.evidence.interrupt_stopped()
        if stopped:
            self._save("checks-interrupted", "Recorded interrupted checks: " + ", ".join(stopped) + ".")

    def prepare_dispatch(self, requested_role, choices):
        """Select the worker and its settings and observe the checkout and the inputs it will use."""
        worker, selection = role.select_worker(self.progress.phase, self.facts.role_settings, requested_role, choices)
        self._begin()
        progress = self.progress
        checkout = read_candidate(self.root)
        inputs = self.read_worker_inputs(worker, checkout)
        if worker == "verifier":
            require(progress.phase == "verifying" and progress.candidate is not None,
                    "Integrate the candidate before dispatching a delivery Verifier.")
        return worker, selection, checkout, inputs

    def read_worker_inputs(self, worker, checkout):
        """Read a worker's inputs. Only a Builder can work in a drifted checkout."""
        return self._read_protected_inputs(checkout) if worker == "builder" else self._read_checked_inputs(checkout)

    def reserve(self, worker, checkout, problems, *, requested, fresh, fallback):
        """Reserve the worker's slot. From then on, no earlier review counts."""
        return self.sessions.begin_dispatch(worker, self.progress, self.captured, checkout,
                                            integration=self._state["integration"]["number"], requested=requested,
                                            fresh=fresh, problems=problems, fallback=fallback)

    def require_current_invocation(self, invocation_id, checkout):
        self.sessions.require_current(invocation_id, self.progress, self.captured, checkout)

    def settle(self, invocation_id, *, recovery=False):
        """Settle a finished invocation once without changing a newer decision."""
        self._running_revision()
        invocation = next((item for item in self.sessions.summary().invocations
                           if item["invocation_id"] == invocation_id), None)
        require(invocation, f"Invocation {invocation_id} does not belong to the active run.")
        if invocation["settled"]:
            return {"run_id": self.facts.run_id, **self.sessions.status(invocation_id)}

        def revalidate():
            checkout = read_candidate(self.root)
            self.require_current_invocation(invocation_id, checkout)
            if invocation["role"] != "builder":
                self._read_checked_inputs(checkout)

        problem = self.sessions.settle(invocation_id, revalidate, recovery=recovery)
        self._save("dispatch-recovered" if recovery else "dispatch-return",
                   f"Settled {invocation['role']} invocation {invocation_id} as "
                   + (f"failed. {problem}" if problem else "registered."))
        return {"run_id": self.facts.run_id, **self.sessions.status(invocation_id)}

    def integrate(self):
        """Persist the clean pin, then capture outstanding checks under the checkout lock."""
        state = self._state
        self._begin()
        # The checkout lock prevents a new dispatch from reserving while integrating.
        with lock_builder(self.root):
            pass
        candidate = read_candidate(self.root)
        inputs = self._read_integration_inputs(candidate)
        require(not candidate["status"], "Integration needs a clean committed candidate:\n" + candidate["status"])
        activities = []
        initial = state["phase"] == "building"
        if initial:
            latest = self.sessions.summary().latest("builder")
            require(not latest or latest["settled"], BUILDER_ACTIVE)
            if latest and latest["outcome"] != "registered":
                activities.append(f"Builder handoff {latest['invocation_id']} was {latest['outcome']}."
                                  f" {latest['return_problem']}")
            if inputs.fingerprint != state["accepted_input_fingerprint"]:
                activities += self._adopt_inputs(inputs, candidate["commit"])
            self._note_unreported_changes(candidate["commit"])
            state.update(candidate=candidate, phase="verifying", integration={
                "number": state["integration"]["number"] + 1, "commit": candidate["commit"]})
            activities.insert(0, f"Integrated candidate {candidate['commit']} and entered verifying.")
        outstanding = self.captured.outstanding
        if outstanding and not initial:
            activities += ["Retried outstanding checks on the pinned candidate.",
                           *(problem + "." for problem in inputs.altered)]
        if activities:
            self._save("integrate" if initial else "integrate-retry", " ".join(activities))
        checks = []
        problem = None

        def verify_checkout(checkout):
            self._read_checked_inputs(checkout, replaced=inputs.altered)

        for check_id in outstanding:
            try:
                observed = read_candidate(self.root)
                verify_checkout(observed)
            except (OSError, ValueError, KeyError, TypeError, Refused) as error:
                problem = str(error)
                break
            result = self.evidence.run_check(check_id, self.progress, observed, self._save, verify_checkout)
            checks.append(result)
            if result["outcome"] == "interrupted":
                break
        result = {**self.refresh_handoff(), "candidate_commit": candidate["commit"], "checks": checks}
        if problem:
            result["check_problem"] = problem
        if self.captured.outstanding or result["mismatches"]:
            result["exit_code"] = 1
        return result

    def _adopt_inputs(self, inputs, commit):
        """Accept the committed guides and configuration. Any change to the configuration stays on record."""
        state = self._state
        require_committed_input_changes(self.root, commit, inputs.entries, state["inputs"])
        framework = [item for item in state["inputs"] if item["role"] == "framework"]
        changes = describe_configuration_changes(state["config"], inputs.config)
        state["history"] += [{"at": now(), "event": CONFIGURATION, "reason": change} for change in changes]
        state.update(config=inputs.config, inputs=[*save_snapshot(self.directory, inputs.entries), *framework],
                     accepted_input_fingerprint=inputs.fingerprint)
        return ["Snapshotted the committed changes to project guides and configuration."]

    def _note_unreported_changes(self, commit):
        """Keep on record that no Builder report covers what changed since the previous integration, or the start.

        No integration happens while a Builder works, so its number still tells when its report came.
        """
        previous = self._state["integration"]
        reported = any(item["role"] == "builder" and item["integration"] == previous["number"]
                       for item in self.sessions.summary().registered)
        if commit != previous["commit"] and not reported:
            self._state["history"].append({
                "at": now(), "event": UNREPORTED,
                "reason": f"No Builder report covers the changes from {previous['commit']} to {commit}."})

    def amend(self, *, amendment, approval):
        """Add to the agreement in the user's words. The original stays as it is and the work is judged again."""
        require(approval.strip(), "Quote the user's words approving the amendment.")
        data, state = _read_assignment(amendment), self._state
        self._begin()
        inputs = self._read_protected_inputs()
        require(state["candidate"] is None or not describe_configuration_changes(state["config"], inputs.config),
                "The project configuration changed after integration.",
                "Restore it, or use repair to take the change in before you amend.")
        path = f"amendments/{len(self.progress.agreement):03d}.md"
        atomic(local(self.directory, path), data)
        state["history"].append({"at": now(), "event": AMENDMENT, "reason": approval.strip(),
                                 "path": path, "sha256": digest(data)})
        state.update(phase="building", candidate=None, accepted_input_fingerprint=_accepted_fingerprint(
            state, map(_input_identity, state["inputs"])))
        return {**self._save("amend", f"Amended the agreement with {path}."),
                "known_problems": inputs.drift + inputs.altered}

    def repair(self, *, assignment=None, approval=None):
        """Start a new attempt or revised assignment, releasing the pin.

        `approval` quotes the user allowing more repairs after the run has stopped.
        """
        exhausted = self._repair_limit_problem()
        if approval is None:
            require(not exhausted, exhausted, "Quote their words with repair --approval.")
        else:
            require(approval.strip(), "Quote the user's words allowing more repairs.")
            require(exhausted, "This run still has repairs left. Approval applies once they are used.")
        brief = _read_assignment(assignment) if assignment else None
        self._begin()
        inputs = self._read_protected_inputs()
        problems = inputs.drift + inputs.altered
        if approval is not None:
            self._state["history"].append({"at": now(), "event": REPAIR_APPROVAL, "reason": approval.strip()})
        description = self._advance_assignment(brief)
        return {**self._save("repair", " ".join([description, *problems])), "known_problems": problems}

    def cancel(self, *, reason=None):
        """Stop delivery, retaining the original evidence."""
        state = self._state
        self.sessions.require_current_coordinator()
        self._interrupt_stopped_checks()
        description = "Cancelled the run."
        state["phase"] = "cancelled"
        if reason:
            description += f" Coordinator note — {reason}"
        return self._save("cancel", description)

    def takeover(self):
        """Record the new Coordinator without transferring or repeating work."""
        self.sessions.refuse_workers()
        self._running_revision()
        self.sessions.take_over(self.progress)
        return self._save("takeover", "Recorded explicit Coordinator takeover.")

    def _advance_assignment(self, brief):
        run, state = self.directory, self._state
        if brief is not None:
            state["assignments"].append(_save_assignment(run, brief, len(state["assignments"]) + 1))
        else:
            state["assignments"][-1]["attempt"] += 1
        state["run_repairs"] += 1
        state.update(phase="building", candidate=None)
        current = state["assignments"][-1]
        if brief is not None:
            return f"Started new assignment {current['id']} in building."
        return f"Started repair attempt {current['attempt']} for assignment {current['id']} in building."

    def _repair_limit_problem(self):
        repairs = self.repairs
        if repairs["used"] >= repairs["allowed"]:
            return f"The run has used all {repairs['allowed']} repairs. Only the user can allow more."
        return None

    def _verify_completion(self):
        problems = self._find_mismatches(read_candidate(self.root))
        require(not problems, "; ".join(problems))
        problem = self.completion.problem
        require(not problem, problem)

    def complete_if_verified(self):
        """Save completion once the current pin and evidence qualify."""
        state = self._state
        self._begin()
        require(state["phase"] == "verifying", "Completion requires the verifying phase.")
        self._verify_completion()
        status = self._save("complete", "Current candidate, accepted inputs, required checks and verifier hashes agree.")
        verifier = self._latest_review()
        return {**status, "candidate_commit": state["candidate"]["commit"], "verifier_report": verifier["report_id"],
                "verifier": {key: verifier[key] for key in ("requested", "observed", "mismatches")}}

    def refresh_handoff(self):
        """Report current drift and rewrite only the generated handoff."""
        status = self._observe()
        atomic(local(self.directory, "handoff.md"), self._render_handoff(status))
        return self._answer(status)

    def read_status(self, note):
        """Report current drift with a note for the caller. This writes nothing, so it needs no lock."""
        return self._answer(self._observe(), note)

    def _observe(self):
        candidate = read_candidate(self.root)
        return self._status(candidate, self._find_mismatches(candidate))

    def _answer(self, status, *notes):
        """Add what depends on who asks and when, which stays out of the shared handoff."""
        problem = None if status["phase"] in TERMINAL else self.sessions.coordinator_problem()
        return {**status, "constraints": [*status["constraints"], *([problem] if problem else []), *notes]}

    def _status(self, candidate, problems):
        """Use the same observations in the handoff and the command response."""
        run, state, captured = self.directory, self._state, self.captured
        return {"run_id": state["run_id"], "phase": state["phase"], "original_assignment": state["assignments"][0]["path"],
                "unresolved_invocations": [self.sessions.status(item["invocation_id"])
                                           for item in self.sessions.summary().unsettled],
                "starting_commit": state["starting_commit"], "checkout": candidate,
                "candidate": state["candidate"], "mismatches": problems,
                "amendments": self._amendments(), "configuration_changes": list(self.progress.configuration_changes),
                "unreported_changes": self._reported(UNREPORTED), "factory_versions": self.factory_versions,
                "framework_revision": state["framework_revision"], "role_settings": state["role_settings"],
                "unfinished_check_ids": [item["id"] for item in captured.unfinished],
                "unfinished_checks": list(captured.unfinished),
                "outstanding_checks": list(captured.outstanding), "required_checks": captured.current_checks,
                "repairs": self.repairs,
                "constraints": self._constraints(problems, captured),
                "handoff": str(run / "handoff.md")}

    def _amendments(self):
        amendments = []
        for item in self.progress.agreement[1:]:
            data = read_intact(self.directory, item)
            amendments.append({"path": item["path"], "approval": item["approval"],
                               "text": data.decode() if data is not None else None})
        return amendments

    def _read_integration_inputs(self, checkout):
        """Read inputs to integrate with. Altered output is no obstacle, because integration replaces those results."""
        inputs = self._inspect_inputs(checkout)
        problems = inputs.changed + inputs.drift
        require(not problems, "; ".join(problems))
        return inputs

    def _read_checked_inputs(self, checkout, *, replaced=()):
        """Read inputs that verification can rely on. `replaced` is the altered output that integration found at its start."""
        inputs = self._read_integration_inputs(checkout)
        problems = [problem for problem in inputs.altered if problem not in replaced]
        require(not problems, "; ".join(problems))
        return inputs

    def _read_protected_inputs(self, checkout=None):
        """Read inputs for work that can go ahead despite drift."""
        inputs = self._inspect_inputs(checkout)
        require(not inputs.changed, "; ".join(inputs.changed))
        return inputs

    def _inspect_inputs(self, checkout):
        """Separate changes to what the run protects from drift that new work can resolve."""
        state = self._state
        self._running_revision()
        guide_problems = []
        config, entries = read_project_inputs(
            self.root, read_project_configuration(self.root, require_documents=False, require_check_directories=False),
            guide_problems=guide_problems)
        framework = [item for item in state["inputs"] if item["role"] == "framework"]
        manifest = [(role, path, digest(data)) for role, path, data in entries]
        fingerprint = _accepted_fingerprint(state, [*manifest, *map(_input_identity, framework)])
        changed = ["Project identity changed."] if config["project_id"] != state["project_id"] else []
        drift = []
        if state["candidate"] is not None:
            if (read_candidate(self.root) if checkout is None else checkout) != state["candidate"]:
                drift.append(CANDIDATE_DRIFT)
            if fingerprint != state["accepted_input_fingerprint"]:
                drift.append(INPUT_DRIFT)
        drift += guide_problems + check_directory_problems(self.root, config["checks"])
        return _Inputs(config, entries, fingerprint, changed + self._find_artifact_problems(), drift,
                       list(self.captured.altered_outputs))

    def _running_revision(self):
        return running_revision(self.facts.framework_revision, self._state["inputs"])

    def _find_mismatches(self, checkout=None):
        try:
            inputs = self._inspect_inputs(checkout)
            return [*inputs.changed, *inputs.drift, *inputs.altered, *self.captured.altered_report]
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
        for amendment in self.progress.agreement[1:]:
            if not intact(run, amendment):
                problems.append("Agreement amendment altered or missing: " + amendment["path"])
        for artifact in state["inputs"] + execution_briefs:
            if not intact(run, artifact):
                problems.append("Snapshot/assignment altered or missing: " + artifact["path"])
        return problems

    def _save(self, event, reason):
        """Atomically replace the authoritative state before regenerating the handoff."""
        run = self.directory
        self._note_factory_version()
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
        state["history"].append({"at": timestamp, "event": event, "reason": reason})
        handoff_data = prepared._render_handoff(status)
        record = local(run, "run.json")
        record_data = _encode_record({"run": dict(state, updated_at=timestamp), "evidence": self.evidence.to_record(),
                                      "sessions": self.sessions.to_record()})
        if event == "integrate":
            self._read_checked_inputs(checkout)
            require(read_candidate(self.root) == checkout, "Checkout changed during integration. Inspect and retry.")
        elif event == "complete":
            self._verify_completion()
            require(read_candidate(self.root) == checkout, CANDIDATE_DRIFT)
        atomic(record, record_data)
        self._state.update(state, updated_at=timestamp)
        self._saved_blocker_count = len(problems) + len(unfinished)
        atomic(handoff, handoff_data)
        return status

    def _note_factory_version(self):
        """Record a change of Factory version with the first update that it makes."""
        try:
            revision = self._running_revision()
        except Refused:
            return      # Only cancelling gets this far with uncommitted Factory changes.
        if revision != self.factory_versions[-1]:
            self._state["history"].append({"at": now(), "event": FACTORY_VERSION, "reason": revision})

    def _render_handoff(self, status):
        checkout = status["checkout"]
        run, state = self.directory, self._state
        assignment = state["assignments"][-1]
        try:
            assignment_text = _read_saved_assignment(run, assignment).decode()
        except (OSError, Refused):
            assignment_text = "Saved assignment altered or missing."
        original = state["assignments"][0]
        rows = ["# Generated handoff — edits are overwritten", "", "run.json is authoritative operational state.", "",
                "Run: " + state["run_id"] + " · project: " + state["project_id"],
                "Phase: " + state["phase"],
                "Original agreement: " + original["path"],
                *(f"Amendment: {item['path']}, approved with the words: {item['approval']}"
                  for item in status["amendments"]),
                "Starting commit: " + state["starting_commit"],
                "Observed checkout: " + (checkout["commit"] + (" (dirty)" if checkout["status"] else " (clean)")
                                         if checkout else "unavailable"),
                "Pinned candidate: " + (state["candidate"]["commit"] if state["candidate"] else "none"),
                "Accepted inputs: " + state["accepted_input_fingerprint"],
                "Framework: " + state["framework_revision"],
                *(["Factory versions used: " + ", ".join(status["factory_versions"])]
                  if len(status["factory_versions"]) > 1 else []),
                "Required checks: " + ", ".join(self.progress.required_check_ids),
                *("Configuration changed: " + change for change in status["configuration_changes"]),
                *status["unreported_changes"], "",
                "## Current assignment", "", assignment_text,
                *([f"Apply this brief within the original agreement at {original['path']}.", ""]
                  if assignment["id"] != original["id"] else []),
                f"Assignment {assignment['id']}, attempt {assignment['attempt']}",
                f"Repairs used: {status['repairs']['used']}/{status['repairs']['allowed']}",
                *("More repairs approved: " + words for words in status["repairs"]["approvals"]), "",
                "## Constraints", "",
                *(status["constraints"] or ["none"]), "",
                "## Captured checks (not agent claims)", ""]
        rows.extend(self.captured.lines)
        sessions = self.sessions.summary()
        rows += ["", "## Reports / claims", ""]
        rows += [f"- {item['role']}: {item['report']['path']} (sha256 {item['report']['sha256']})"
                 for item in sessions.registered]
        rows += ["", "## Worker invocations", ""]
        for item in sessions.invocations:
            detail = item.get("return_problem") or item.get("capture_problem") or item.get("report_id")
            settings = ", ".join(item["requested"][field] for field in role.ROLE_FIELDS)
            differences = "".join(f" Differs from the request: {text}." for text in item.get("mismatches") or [])
            rows.append(f"- {item['role']} {item['invocation_id']} ({settings}) — {item['outcome']}. "
                        f"{detail or ''}{differences}")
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
        constraints += [f"Check {item['check_id']} ({item['id']}) has no saved result"
                        + (f" and still runs as process group {item['pid']}." if item["running"] and item["pid"] else ".")
                        for item in captured.unfinished]
        if limit := self._repair_limit_problem():
            constraints.append(limit)
        if state["phase"] == "verifying":
            if captured.outstanding:
                constraints.append("Outstanding required checks: " + ", ".join(captured.outstanding))
            if problem := self.completion.problem:
                constraints.append(problem)
        for worker in ("builder", "verifier"):
            problem = self.sessions.problem(worker, self.progress)
            if problem:
                constraints.append(problem)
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
