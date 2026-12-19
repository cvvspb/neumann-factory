"""Coordinate one bounded run. The Coordinator is the only writer of run state."""
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import re
import uuid

from . import role, session
from .common import TERMINAL, Refused, atomic, digest, encoded, intact, is_blocked, local, now, read_json, require, slug
from .evidence import Evidence, has_unfinished_checks, valid_check_status
from .project import (
    MAX_RUN_REPAIRS, _read_commit_file, read_candidate, read_change_inputs, read_inputs, read_pinned_helper,
    read_project_configuration, require_committed_document_changes, resolve_commit, save_snapshot,
    select_framework_revision, validate_config, verify_dispatch_sources, verify_run_storage,
)
from .tracing import observe_run

PHASES = {"building", "verifying", *TERMINAL}
REPAIR_LIMIT_BLOCKER = "Repair budget exhausted; a human scope decision is needed."


@dataclass(frozen=True, kw_only=True)
class ReturnEvidence:
    """Optional worker provenance and report supplied by the Coordinator."""
    session_role: str | None = None
    session_capture: Path | None = None
    session_id: str = "unknown"
    launch_failure: str | None = None
    runtime: str = "unknown"
    model: str = "unknown"
    effort: str = "unknown"
    report_kind: str | None = None
    report: str | None = None
    report_session_id: str | None = None


@dataclass(frozen=True, kw_only=True)
class Checkpoint(ReturnEvidence):
    """Changes requested together in one Coordinator checkpoint."""
    reason: str | None = None
    blocker: list[str] | None = None
    clear_blockers: bool = False
    reconcile: bool = False
    accepted_revision: str | None = None
    ack_stopped: bool = False
    new_assignment: str | None = None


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
            and isinstance(state.get("blockers"), list)
            and all(isinstance(blocker, str) and blocker.strip() for blocker in state["blockers"])
            and isinstance(state.get("sessions"), list)
            and all(isinstance(item, dict) and isinstance(item.get("role"), str)
                    and isinstance(item.get("session_id"), str) and isinstance(item.get("thread_id", "unknown"), str)
                    and isinstance(item.get("observed", {}), dict) for item in state["sessions"]), invalid)
    candidate = state.get("candidate")
    require(isinstance(candidate, dict) and isinstance(candidate.get("commit"), str) and candidate["commit"]
            and isinstance(candidate.get("status"), str) and isinstance(candidate.get("dirty_fingerprint"), str),
            invalid + " (candidate)")
    assignments = state.get("assignments")
    require(isinstance(assignments, list) and assignments
            and all(isinstance(item, dict) and all(type(item.get(key)) is int for key in ("id", "attempt", "repairs"))
                    and all(isinstance(item.get(key), str) and item[key] for key in ("path", "sha256"))
                    for item in assignments), invalid + " (assignments)")
    # Check the saved fields used when deriving progress and regenerating the handoff.
    for field in ("change", "framework_revision", "accepted_input_fingerprint", "created_at", "updated_at"):
        require(isinstance(state.get(field), str) and state[field], f"{invalid} ({field})")
    require(isinstance(state.get("config"), dict) and "active_verifier" in state
            and all(type(state.get(key)) is int for key in ("repair_limit", "run_repairs")), invalid)
    required = state.get("required_check_ids")
    require(isinstance(required, list) and all(isinstance(item, str) for item in required),
            invalid + " (required_check_ids)")
    for field, keys in (("inputs", ("role", "source", "path", "sha256")),
                        ("history", ("at", "event", "reason")),
                        ("reports", ("id", "kind", "path", "sha256")),
                        ("checks", ("id", "check_id", "outcome", "eligible"))):
        rows = state.get(field)
        require(isinstance(rows, list) and all(isinstance(item, dict) and item.keys() >= set(keys) for item in rows),
                f"{invalid} ({field})")
    for check in state["checks"]:
        require(valid_check_status(check), f"{invalid} (checks: invalid saved status for {check['id']})")
        before = check.get("before")
        require(isinstance(before, dict)
                and isinstance(before.get("commit"), str)
                and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", before["commit"])
                and isinstance(before.get("status"), str)
                and isinstance(before.get("dirty_fingerprint"), str)
                and re.fullmatch(r"[0-9a-f]{64}", before["dirty_fingerprint"]),
                f"{invalid} (checks: invalid saved before candidate for {check['id']})")
    _validate_saved_agreement(root, state, invalid)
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
    agreement = [(role, source, sha256) for role, source, sha256 in manifest if role in {"change", "binding"}]
    expected = [("change", state["change"])] + [("binding", path) for path in bindings]
    require([(role, source) for role, source, _ in agreement] == sorted(expected),
            f"{invalid} (change and binding_files differ from saved inputs)")
    fingerprint = digest(encoded({"framework_revision": state["framework_revision"], "files": manifest}))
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
    require(active, "No active run in this checkout. Use resume --run ID to inspect a saved run.")
    require(len(active) == 1, "Multiple active runs in this checkout; inspect with resume --run ID: "
            + ", ".join(run.name for run, _ in active))
    return active[0]


def lookup_role_settings(args, root, framework):
    """Read saved choices for a run or resolve a fresh launch against the selected revision."""
    roles = role.RUN_ROLES
    if args.role is not None and args.role not in role.RUN_ROLES:
        require(args.run is None, f"Open {args.role.capitalize()} directly with role-settings --role {args.role}, "
                "without --run.")
        roles = (args.role,)
    if args.run is not None:
        require(args.overrides is None, "A saved run keeps its role choices; overrides require a new run.")
        verify_run_storage(root)
        _, state = load_run(root, args.run)
        selections = state.get("role_settings")
        revision = state["framework_revision"]
    else:
        path = local(root, ".agent/project.json")
        config = validate_config(root, role.read_settings(path, "project configuration")) if path.exists() else {}
        revision = select_framework_revision(framework, config)
        read_pinned_helper(framework, revision)
        caller = role.read_overrides(args.overrides, "caller overrides") if args.overrides else {}
        selections = role.resolve_roles(config.get("roles", {}), caller, roles)
    return role.selection_output(revision, selections, args.role)


def dispatch_session(project, args):
    """Select under the checkout lock and dispatch after releasing it."""
    with lock_checkout(project):
        run, state = select_active_run(project)
        session.require_current_coordinator(state)
        if state.get("accepted_revision"):
            read_change_inputs(project, state)
        for item in state["inputs"]:
            if item["role"] in {"change", "binding"}:
                require(intact(run, item), "Saved agreement snapshot altered, unsafe or missing: " + item["path"])
        verify_dispatch_sources(state)
        assignment = _read_saved_assignment(run, state["assignments"][-1])
    return session.dispatch_worker(project, run, state, assignment, args)


def _configured_check_ids(config):
    return sorted(check["id"] for check in config["checks"])


def _with_context(description, reason):
    return f"{description} Coordinator note — {reason}" if reason else description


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

    @classmethod
    def open(cls, root, framework, run_id=None):
        """Load an explicitly named run or select the checkout's active run."""
        snapshot = select_active_run(root) if run_id is None else load_run(root, run_id)
        return cls(root, framework, *snapshot)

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
        selections = role.resolve_for_start(config, revision, args.role_settings)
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
                 "starting_commit": current["commit"], "candidate": current, "phase": "building",
                 "assignments": [_save_assignment(run, assignment, 1)], "sessions": [],
                 "role_settings": selections,
                 "repair_limit": config.get("repair_limit", 2), "run_repairs": 0,
                 "blockers": [], "checks": [], "reports": [],
                 "active_verifier": None, "history": []}
        session.record_coordinator(state)
        instance = cls(root, framework, run, state)
        instance._save("start", "Bounded assignment accepted from " + args.change[0])
        result = {"run_id": run_id, "handoff": str(run / "handoff.md"), "accepted_input_fingerprint": fingerprint}
        result.update(observe_run(root, run, state, "run_started"))
        return result

    def commit_checkpoint(self, args: Checkpoint):
        """Apply all requested updates in order under one lock and save one checkpoint."""
        state = self._state
        if args.session_role != "coordinator":
            self._require_coordinator()
        require(args.blocker is None or not args.clear_blockers, "--blocker and --clear-blockers are mutually exclusive.")
        require(args.blocker is None or (args.blocker and all(blocker.strip() for blocker in args.blocker)),
                "Each --blocker must be nonempty.")
        require(args.accepted_revision is None or args.reconcile, "Updating the accepted revision needs --reconcile.")
        unfinished = has_unfinished_checks(state)
        if unfinished:
            require(args.reconcile, "Unfinished checks require explicit reconciliation.")
            self._require_stopped(args.ack_stopped)
        if not args.reconcile:
            self._require_current_inputs()
        reconciliation = self._read_reconciliation(args) if args.reconcile else None
        if args.new_assignment:
            self._require_repair_budget(same_assignment=False, reason=args.reason)

        activities = []
        if unfinished:
            self.evidence.mark_unfinished_interrupted()
            activities.append("Acknowledged stopped workers and marked unfinished checks interrupted.")
        if reconciliation:
            activities.append(self._reconcile(*reconciliation, reason=args.reason))
        if args.new_assignment:
            activities.append(self._advance_assignment(new_assignment=args.new_assignment))
        prior_verifier = state["active_verifier"]
        if activities and self.evidence.invalidate(_with_context(" ".join(activities), args.reason)):
            activities.append("Invalidated earlier checks.")
        self._update_blockers(args, activities)
        problem = self._record_return(args, activities)
        if prior_verifier and prior_verifier != state["active_verifier"]:
            activities.append("Superseded the previous Verifier report.")
        return self._save_progress("checkpoint", activities or ["Checkpointed current progress."],
                                   reason=args.reason, problem=problem)

    def _record_return(self, args, activities, *, expected_role=None):
        state = self._state
        report_count = len(state["reports"])
        imported, problem = session.record_launch(self.directory, state, args, expected_role=expected_role)
        problem = self.evidence.record_return(args, imported, problem)
        if imported:
            action = "Imported the captured" if args.session_capture else "Recorded the"
            activities.append(f"{action} {imported['role']} session {imported['session_id']}.")
        if len(state["reports"]) > report_count:
            activities.append(f"Recorded the {state['reports'][-1]['kind']} report.")
        if problem:
            activities.append(problem + (" Skipped the report." if args.report else ""))
        return problem

    def _save_progress(self, event, activities, *, reason, problem=None):
        state = self._state
        next_action = self._save(event, _with_context(" ".join(activities), reason))
        result = {"phase": state["phase"], "blocked": is_blocked(state),
                  "next_action": next_action, "run_id": state["run_id"]}
        if problem:
            result.update(exit_code=2, session_problem=problem)
        return result

    def integrate(self, args: ReturnEvidence, *, reason=None):
        """Adopt the reviewed commit and any ordinary project document changes."""
        state = self._state
        self._require_coordinator()
        require(state["phase"] == "building", "Integration requires the building phase.")
        require(not is_blocked(state), "Integration requires resolving and clearing outstanding blockers.")
        require(not has_unfinished_checks(state), "Unfinished checks require explicit reconciliation.")
        require(args.report is None or args.report, "--report requires a file.")
        require(args.report_session_id is None or args.report, "--report-session-id requires --report.")
        candidate = read_candidate(self.root)
        require(not candidate["status"], "Integration needs a clean committed candidate:\n" + candidate["status"])
        config, entries, fingerprint = read_inputs(self.root, self.framework, state, state["framework_revision"])
        pinned = sorted((item["role"], item["source"], item["sha256"])
                        for item in state["inputs"] if item["role"] != "document")
        current = sorted((role, path, digest(data)) for role, path, data in entries if role != "document")
        require(current == pinned and config == state["config"]
                and _configured_check_ids(config) == state["required_check_ids"],
                "Accepted agreement, configuration or Factory inputs changed. Inspect with resume and use "
                "checkpoint --reconcile for approved changes.")
        if state.get("accepted_revision"):
            for role_name, path, data in entries:
                if role_name in {"change", "binding"}:
                    require(_read_commit_file(self.root, path, candidate["commit"], allow_missing=True) == data,
                            "Candidate differs from accepted agreement: " + path)
        problems = self._find_artifact_problems()
        require(not problems, "; ".join(problems))
        documents_changed = fingerprint != state["accepted_input_fingerprint"]
        if documents_changed:
            require_committed_document_changes(self.root, candidate["commit"], entries, state["inputs"])

        native = args.launch_failure is not None or any(
            getattr(args, field) != "unknown" for field in ("session_id", *role.ROLE_FIELDS)
        )
        builder_return = replace(args, session_role="builder" if native else None,
                                 report_kind="builder" if args.report is not None else None)
        activities = []
        problem = self._record_return(builder_return, activities, expected_role="builder")
        if problem:
            return self._save_progress("integration-refused", activities, reason=reason, problem=problem)
        changes = []
        if candidate != state["candidate"]:
            changes.append("The candidate changed.")
        if documents_changed:
            changes.append("The project documents changed.")
            state.update(inputs=save_snapshot(self.directory, entries), accepted_input_fingerprint=fingerprint)
        prior_verifier = state["active_verifier"]
        if changes and self.evidence.invalidate(_with_context(" ".join(changes), reason)):
            changes.append("Invalidated earlier checks.")
        if prior_verifier and not state["active_verifier"]:
            changes.append("Superseded the previous Verifier report.")
        state.update(candidate=candidate, phase="verifying")
        return self._save_progress("integrate", [
            f"Integrated candidate {candidate['commit']} and entered verifying.", *changes, *activities,
        ], reason=reason)

    def repair(self, *, reason=None):
        """Start the next attempt of the same assignment within its repair budget."""
        state = self._state
        self._require_coordinator()
        require(not has_unfinished_checks(state), "Unfinished checks require explicit reconciliation.")
        self._require_current_inputs()
        require(state["phase"] == "verifying" or is_blocked(state), "Repairs follow verification or a blocked result.")
        self._require_repair_budget(same_assignment=True, reason=reason)
        activities = [self._advance_assignment()]
        prior_verifier = state["active_verifier"]
        if self.evidence.invalidate(_with_context(activities[0], reason)):
            activities.append("Invalidated earlier checks.")
        if prior_verifier:
            activities.append("Superseded the previous Verifier report.")
        return self._save_progress("repair", activities, reason=reason)

    def cancel(self, *, ack_stopped=False, reason=None):
        """Stop delivery and retain the run even if the checkout has drifted."""
        state = self._state
        session.require_current_coordinator(state)
        activities = ["Cancelled the run."]
        if has_unfinished_checks(state):
            self._require_stopped(ack_stopped)
            self.evidence.mark_unfinished_interrupted()
            activities.append("Acknowledged stopped workers and marked unfinished checks interrupted.")
            if self.evidence.invalidate(_with_context(" ".join(activities), reason)):
                activities.append("Invalidated earlier checks.")
        state["phase"] = "cancelled"
        return self._save_progress("cancel", activities, reason=reason)

    def _require_coordinator(self):
        session.require_current_coordinator(self._state)
        session.require_coordinator_session(self.directory, self._state)

    def _require_current_inputs(self):
        problems = self._find_mismatches()
        require(not problems, "; ".join(problems) + " Use checkpoint --reconcile.")

    @staticmethod
    def _require_stopped(ack_stopped):
        require(ack_stopped, "Unfinished checks: confirm workers and descendants stopped, then pass "
                "--ack-stopped; never replay automatically.")

    def _read_reconciliation(self, args):
        root, framework, run, state = self.root, self.framework, self.directory, self._state
        agreement = state
        if args.accepted_revision is not None:
            revision = resolve_commit(root, args.accepted_revision)
            agreement = dict(state, accepted_revision=revision)
        config, entries, fingerprint = read_inputs(root, framework, agreement, state["framework_revision"])
        require(config["project_id"] == state["project_id"], "Stable project ID cannot change within a run.")
        require(all(intact(run, a) for a in state["assignments"]), "Assignment changed; preserve and inspect it.")
        updates = dict(config=config, accepted_input_fingerprint=fingerprint,
                       candidate=read_candidate(root), required_check_ids=_configured_check_ids(config))
        if args.accepted_revision is not None:
            updates["accepted_revision"] = agreement["accepted_revision"]
        return updates, entries

    def _reconcile(self, updates, entries, *, reason):
        run, state = self.directory, self._state
        activities = ["Reconciled the candidate and accepted inputs."]
        for key, description in (("candidate", "The candidate changed."),
                                 ("config", "The project configuration changed."),
                                 ("required_check_ids", "The required check set changed."),
                                 ("accepted_input_fingerprint", "The accepted input fingerprint changed.")):
            if updates[key] != state[key]:
                activities.append(description)
        revision = updates.get("accepted_revision")
        if revision is not None and revision != state.get("accepted_revision"):
            previous_revision = state.get("accepted_revision") or "an unpinned agreement"
            revised_agreement = f"Revised the accepted agreement from {previous_revision} to {revision}."
            state.setdefault("previous_agreements", []).append({
                "accepted_revision": state.get("accepted_revision"),
                "accepted_input_fingerprint": state["accepted_input_fingerprint"],
                "files": [item for item in state["inputs"] if item["role"] in {"change", "binding"}],
                "superseded_at": now(), "reason": _with_context(revised_agreement, reason),
            })
            activities.append(revised_agreement)
        if state["phase"] == "verifying" and updates["candidate"]["commit"] != state["candidate"]["commit"]:
            state["phase"] = "building"
            activities.append("Returned to building. Use integrate to start verification of the replacement commit.")
        state.update(updates, inputs=save_snapshot(run, entries))
        return " ".join(activities)

    def _require_repair_budget(self, *, same_assignment, reason):
        state = self._state
        if self._repair_budget_exhausted(same_assignment=same_assignment):
            if REPAIR_LIMIT_BLOCKER not in state["blockers"]:
                state["blockers"].append(REPAIR_LIMIT_BLOCKER)
            action = "Repair refused" if same_assignment else "New assignment refused"
            self._save("repair-limit", _with_context(f"{action}. {REPAIR_LIMIT_BLOCKER}", reason))
            raise Refused("Repair budget exhausted; run is blocked.")

    def _advance_assignment(self, *, new_assignment=None):
        run, state = self.directory, self._state
        if new_assignment:
            assignment = _read_assignment(new_assignment)
            new_hash = digest(assignment)
            require(all(a["sha256"] != new_hash for a in state["assignments"]),
                    "Renaming the same assignment cannot reset its budget.")
            state["assignments"].append(_save_assignment(run, assignment, len(state["assignments"]) + 1))
        else:
            state["assignments"][-1]["repairs"] += 1
            state["assignments"][-1]["attempt"] += 1
        state["run_repairs"] += 1
        state["phase"] = "building"
        current = state["assignments"][-1]
        if new_assignment:
            return f"Started new assignment {current['id']} in building."
        return f"Started repair attempt {current['attempt']} for assignment {current['id']} in building."

    def _repair_budget_exhausted(self, *, same_assignment):
        state = self._state
        return (state["run_repairs"] >= MAX_RUN_REPAIRS
                or (same_assignment and state["assignments"][-1]["repairs"] >= state["repair_limit"]))

    def _update_blockers(self, args, activities):
        state = self._state
        if args.blocker is not None:
            state["blockers"] = args.blocker
            activities.append(f"Set the outstanding blocker list ({len(args.blocker)}).")
        if args.clear_blockers:
            activities.append(f"Cleared the outstanding blocker list ({len(state['blockers'])}).")
            state["blockers"] = []

    def execute_check(self, check_id: str):
        """Check workflow preconditions before capturing a configured command."""
        state = self._state
        self._require_coordinator()
        require(state["phase"] in {"building", "verifying"}, "Checks require building or verifying phase.")
        require(not is_blocked(state), "Checks cannot run while blockers are outstanding. Resolve and clear the blockers first.")
        self._require_current_inputs()
        require(not has_unfinished_checks(state),
                "Reconcile unfinished checks before starting another command.")
        return self.evidence.execute_check(self.root, self.framework, check_id, self._save)

    def _verify_completion(self):
        root, run, state = self.root, self.directory, self._state
        problems = self._find_mismatches()
        require(not problems, "; ".join(problems))
        session.require_coordinator_session(run, state)
        require(not read_candidate(root)["status"], "dirty_unrelated_tree: completion needs a clean committed candidate. "
                "Preserve these paths and deliberately commit authorized work or start a new run in a clean checkout:\n" +
                read_candidate(root)["status"])
        require(not has_unfinished_checks(state), "Unfinished checks cannot complete.")
        return self.evidence.validate_for_completion()

    def complete_if_verified(self):
        """Save completion or a verification blocker for the active run."""
        state = self._state
        session.require_current_coordinator(state)
        require(state["phase"] == "verifying", "Completion requires the verifying phase.")
        require(not is_blocked(state), "Completion requires resolving and clearing outstanding blockers.")
        try:
            report_id = self._verify_completion()
        except Refused as error:
            state["blockers"].append(str(error))
            self._save("completion-blocked", str(error))
            raise
        state["phase"] = "complete"
        self._save("complete", "Current candidate, accepted inputs, required checks and verifier hashes agree.")
        return {"run_id": state["run_id"], "phase": "complete", "candidate_commit": state["candidate"]["commit"],
                "verifier_report": report_id}

    def refresh_handoff(self):
        """Report current drift and rewrite only the generated handoff."""
        root, run, state = self.root, self.directory, self._state
        candidate = read_candidate(root)
        problems = self._find_mismatches(candidate)
        unfinished = self.evidence.list_unfinished_checks()
        next_action = self._derive_next_action(problems, unfinished)
        atomic(local(run, "handoff.md"), self._render_handoff(next_action, problems))
        return {"run_id": state["run_id"], "phase": state["phase"], "blocked": is_blocked(state), "change": state["change"],
                "candidate": candidate, "mismatches": problems,
                "role_settings": state.get("role_settings"),
                "unfinished_check_ids": unfinished,
                "blockers": state["blockers"], "next_action": next_action, "handoff": str(run / "handoff.md")}

    def _find_mismatches(self, candidate=None):
        root, framework, state = self.root, self.framework, self._state
        problems = []
        try:
            config, _, fingerprint = read_inputs(root, framework, state, state["framework_revision"])
            if config["project_id"] != state["project_id"]:
                problems.append("Project identity changed.")
            if fingerprint != state["accepted_input_fingerprint"]:
                problems.append("Accepted documents/configuration/framework inputs changed.")
            if state["required_check_ids"] != _configured_check_ids(config):
                problems.append("Required checks differ from current configuration.")
        except (OSError, ValueError, KeyError, TypeError, Refused) as error:
            problems.append("Cannot resolve current inputs: " + str(error))
        if (read_candidate(root) if candidate is None else candidate) != state["candidate"]:
            problems.append("Candidate HEAD or working-tree contents changed.")
        return problems + self._find_artifact_problems()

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
        run, state = self.directory, self._state
        unfinished = self.evidence.list_unfinished_checks()
        problems = []
        # Refresh drift after commands that may have changed inputs or declined to adopt them.
        if event in {"check-finished", "completion-blocked", "repair-limit", "integration-refused"}:
            try:
                problems = self._find_mismatches()
            except (OSError, Refused) as error:
                problems = ["Cannot inspect current progress: " + str(error)]
        next_action = self._derive_next_action(problems, unfinished)
        handoff = local(run, "handoff.md")
        require(not handoff.exists() or handoff.is_file(), "Invalid handoff path: " + str(handoff))
        timestamp = now()
        state["next_action"] = next_action
        state["history"].append({"at": timestamp, "event": event, "reason": reason})
        handoff_data = self._render_handoff(next_action, problems)
        atomic(local(run, "run.json"), json.dumps(dict(state, updated_at=timestamp), indent=2).encode() + b"\n")
        state["updated_at"] = timestamp
        atomic(handoff, handoff_data)
        return next_action

    def _derive_next_action(self, mismatches, unfinished):
        """Describe the next useful step without changing progress or granting approval."""
        run, state = self.directory, self._state
        if state["phase"] == "complete":
            return "Accepted result verified. Stop this bounded run."
        if state["phase"] == "cancelled":
            return "Run cancelled. Stop delivery and retain the run record for inspection."
        if unfinished:
            return ("Inspect unfinished workers; confirm they stopped before checkpoint --reconcile --ack-stopped. "
                    "To end the run instead, use cancel --ack-stopped after the same confirmation. Do not replay commands.")
        if mismatches:
            if state["phase"] == "building":
                return ("Inspect mismatches before continuing. Review and commit ordinary implementation and guide "
                        "changes, then use `integrate`. Use checkpoint --reconcile for approved input changes "
                        "that require reconciliation.")
            return ("Inspect mismatches and resolve them before continuing. Use checkpoint --reconcile "
                    "to record approved changes. If HEAD changed, use `integrate` before starting verification. "
                    "Obtain fresh checks and verification as needed.")
        if REPAIR_LIMIT_BLOCKER in state["blockers"] and self._repair_budget_exhausted(same_assignment=True):
            return "Stop repairs. Review evidence and decide whether to end or materially rescope the work."
        if is_blocked(state):
            return "Inspect the blockers and decide how to resolve them before continuing delivery."
        try:
            session.require_current_coordinator(state)
            session.require_coordinator_session(run, state)
        except Refused as error:
            return str(error)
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
        if state["candidate"]["status"]:
            return ("Inspect the dirty candidate. Preserve unrelated paths and prepare and reconcile a clean "
                    "committed candidate before capturing required evidence.")
        outstanding = self.evidence.outstanding_required_checks()
        if outstanding:
            commands = ", ".join(f"`check --id {check_id}`" for check_id in outstanding)
            return "Capture eligible passing results for the outstanding required checks: " + commands + "."
        if state["active_verifier"]:
            try:
                self.evidence.validate_for_completion()
            except (Refused, OSError, ValueError, KeyError, TypeError, IndexError) as error:
                guidance = f"Inspect the current Verifier report: {error} "
                if self._repair_budget_exhausted(same_assignment=True):
                    return guidance + "If another repair is needed, review the evidence and seek a human scope decision."
                return guidance + "Decide whether to repair, obtain fresh verification, or stop."
            return "Required checks and the current Verifier report qualify. Run `complete` to validate and close the run."
        problem = session.latest_session_problem(run, state, "verifier")
        if problem:
            return problem + " Inspect the failure before obtaining fresh verification using the saved settings."
        return "Obtain a fresh Verifier review of the current candidate and checks, then record the report and session evidence."

    def _render_handoff(self, next_action, mismatches):
        run, state = self.directory, self._state
        assignment = state["assignments"][-1]
        try:
            assignment_text = _read_saved_assignment(run, assignment).decode()
        except (OSError, Refused):
            assignment_text = "Saved assignment unavailable. Restore the original assignment before dispatch."
        rows = ["# Generated handoff — edits are overwritten", "", "run.json is authoritative operational state.", "",
                "Run: " + state["run_id"] + " · project: " + state["project_id"],
                "Phase: " + state["phase"],
                *(["Status: blocked"] if is_blocked(state) else []),
                "Accepted change: " + state["change"],
                *(["Accepted project revision: " + state["accepted_revision"]] if state.get("accepted_revision") else []),
                *["Additional binding file: " + path for path in state.get("binding_files", [])],
                "Candidate: " + state["candidate"]["commit"],
                "Accepted inputs: " + state["accepted_input_fingerprint"],
                "Framework: " + state["framework_revision"],
                "Required checks: " + ", ".join(state["required_check_ids"]), "",
                "## Current assignment", "", assignment_text,
                "Attempt: " + str(assignment["attempt"]) + "; repairs: " + str(assignment["repairs"]) +
                "/" + str(state["repair_limit"]) + "; total repairs: " + str(state["run_repairs"]) + "/4", "",
                "## Blockers and next action", "", *state["blockers"], *mismatches, next_action, "",
                "## Captured checks (not agent claims)", ""]
        rows.extend(self.evidence.describe_results())
        rows.extend(session.describe_settings(run, state))
        rows += ["", "## Accepted input snapshots", ""]
        rows += [f'- {x["role"]}: {x["source"]} → {x["path"]}' for x in state["inputs"]]
        rows += ["", "## Recent history / completed work", ""]
        rows += [f'- {h["at"]} {h["event"]}: {h["reason"]}' for h in state["history"][-12:]]
        return ("\n".join(rows) + "\n").encode()

    @contextmanager
    def observe_updates(self):
        """Trace persisted changes, including refusals that saved a blocker."""
        before = self._state["updated_at"]
        receipt = {}
        try:
            yield receipt
        finally:
            if self._state["updated_at"] != before:
                event = "run_completed" if self._state["phase"] == "complete" else "run_checkpoint"
                receipt.update(observe_run(self.root, self.directory, self._state, event))
