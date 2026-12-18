"""Coordinate one bounded run. The Coordinator is the only writer of run state."""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path
import uuid

from . import role, session
from .common import FACTORY_ROOT, Refused, atomic, digest, intact, local, now, read_json, require, slug
from .evidence import Evidence, has_unfinished_checks
from .project import (
    MAX_RUN_REPAIRS, read_candidate, read_change_inputs, read_inputs, read_pinned_helper,
    read_project_configuration, resolve_commit, save_snapshot, select_framework_revision,
    validate_config, verify_dispatch_sources, verify_run_storage,
)
from .tracing import observe_run, select_worker_plugin

TERMINAL = {"complete", "cancelled"}
PHASES = {"ready", "building", "verifying", "blocked", "complete", "cancelled"}


@dataclass(frozen=True, kw_only=True)
class Checkpoint:
    """Changes requested together in one Coordinator checkpoint."""
    reason: str
    phase: str | None = None
    next: str | None = None
    blocker: list[str] | None = None
    clear_blockers: bool = False
    reconcile: bool = False
    accepted_revision: str | None = None
    ack_stopped: bool = False
    required: str | None = None
    repair: bool = False
    new_assignment: str | None = None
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


@dataclass(frozen=True)
class Dispatch:
    """The worker's validated launch inputs, independent of the stored run layout."""
    directory: Path
    role: str
    selection: dict | None
    brief: bytes
    identity: dict
    plugin: str | None


@contextmanager
def lock_checkout(root):
    """Serialise writes within one checkout for the lifetime of a CLI command."""
    verify_run_storage(root)
    directory = local(root, ".agent/runs")
    directory.mkdir(parents=True, exist_ok=True)
    with local(root, ".agent/runs/.coordinator.lock").open("a") as lock:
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
    state = read_json(local(run, "run.json"))
    require(state.get("format_version") == 1 and state.get("run_id") == run_id, "Invalid run record.")
    require(state["checkout_root"] == str(root), "Run belongs to another checkout. Start a new run there.")
    return run, state


def lookup_role_settings(args, root, framework):
    """Read saved choices for a run or resolve a fresh launch against the selected revision."""
    roles = role.RUN_ROLES
    if args.role is not None and args.role not in role.RUN_ROLES:
        require(args.run is None and not args.coordinator_open,
                f"Open {args.role.capitalize()} directly with role-settings --role {args.role}, "
                "without --run or --coordinator-open.")
        roles = (args.role,)
    if args.run:
        require(args.overrides is None, "A saved run keeps its role choices; overrides require a new run.")
        _, state = load_run(root, args.run)
        selections = state.get("role_settings")
        revision = state["framework_revision"]
    else:
        path = local(root, ".agent/project.json")
        config = validate_config(root, role.read_settings(path, "project configuration")) if path.exists() else {}
        revision = select_framework_revision(framework, config)
        read_pinned_helper(framework, revision)
        caller = role.read_overrides(args.overrides, "caller overrides") if args.overrides else {}
        selections = role.resolve_roles(config.get("roles", {}), role.read_installation_defaults(framework), caller, roles)
    if args.coordinator_open and selections:
        role.verify_open_coordinator(selections["coordinator"], role.get_observed_settings(args))
    result = {"framework_revision": revision, "role_settings": selections}
    if args.role and selections:
        result["role"] = args.role
        result["argv"] = role.build_runtime_arguments(selections[args.role])
    return result


def prepare_dispatch(project: Path, args) -> Dispatch:
    """Validate a worker request and assemble its pinned instructions without modifying the run."""
    run, state = load_run(project, args.run)
    require(state["phase"] not in TERMINAL, "Run has already ended.")
    if state.get("accepted_revision"):
        read_change_inputs(project, state)
    verify_dispatch_sources(state)
    plugin = select_worker_plugin(project, run, args)
    assignment = state["assignments"][-1]
    saved = local(run, assignment["path"]).read_bytes()
    require(digest(saved) == assignment["sha256"], "Saved assignment has changed.")
    worker, selection = role.select_worker(state, args)
    instructions = role.read_instructions(run, state, worker)
    brief = _build_worker_prompt(project, run, state, worker, instructions, saved, args.brief)
    identity = {
        "project_id": state["project_id"],
        "project_root": str(project),
        "run_id": state["run_id"],
        "assignment_id": assignment["id"],
        "attempt": assignment["attempt"],
        "assignment_sha256": assignment["sha256"],
    }
    return Dispatch(run, worker, selection, brief, identity, plugin)


def _build_worker_prompt(project, run, state, role, instructions, assignment, task_file):
    context = (
        f"Target checkout: {project}\nFactory checkout: {FACTORY_ROOT}\n"
        f"Pinned Factory revision: {state['framework_revision']}\n"
        f"Run and evidence: {run / 'run.json'}\n"
        f"Accepted project inputs: {', '.join([state['change'], *state.get('binding_files', [])])}\n"
    ).encode()
    if task_file:
        task = task_file.read_bytes()
        require(task.strip(), "An explicit worker brief must contain a task.")
    else:
        scope = (f"Apply the shared requirements and the duties assigned to your role ({role}). "
                 "Treat other roles' duties and skill references as context only.").encode()
        task = scope + b"\n\nCoordinator's saved assignment\n\n" + assignment
    return instructions + b"\n\n" + context + b"\nCurrent task\n\n" + task


def _select_checks(config, selected, reason):
    available = [c["id"] for c in config["checks"]]
    chosen = selected.split(",") if selected is not None else available
    require(chosen and len(set(chosen)) == len(chosen) and set(chosen) <= set(available),
            "Required checks must be a nonempty unique subset of configured IDs.")
    require(set(chosen) == set(available) or bool(reason), "A narrower check set needs --reason.")
    return sorted(chosen)


def _save_assignment(run, source, number):
    data = Path(source).read_bytes()
    require(data.strip(), "Assignment must state outcome, source references, boundaries and next action.")
    path = f"assignments/{number:03d}.md"
    atomic(local(run, path), data)
    return {"id": number, "path": path, "sha256": digest(data), "attempt": 1, "repairs": 0}


class Run:
    """One loaded run for a single Coordinator command, within the checkout lock."""

    def __init__(self, root, framework, directory, state):
        self.root = root
        self.framework = framework
        self.directory = directory
        self._state = state
        self.evidence = Evidence(directory, state)

    @classmethod
    def open(cls, root, framework, run_id):
        """Load the saved state and enforce checkout ownership."""
        return cls(root, framework, *load_run(root, run_id))

    @classmethod
    def create(cls, root, framework, args):
        """Pin the agreement, assignment and role choices and write the initial handoff."""
        for directory in local(root, ".agent/runs").iterdir():
            if directory.is_dir():
                require(not directory.is_symlink(), "Symlink in run storage: " + str(directory))
                existing = directory / "run.json"
                require(existing.exists(), "Unfinished run directory needs inspection: " + str(directory))
                previous = read_json(existing)
                require(not has_unfinished_checks(previous),
                        "Earlier run has unfinished checks; inspect the record and workers before replacement: " + directory.name)
                require(previous.get("phase") in TERMINAL,
                        "Another run is active: " + directory.name)
        require(not args.binding_file or args.accepted_revision,
                "Additional binding files require --accepted-revision from the project handoff.")
        agreement = {"change": args.change}
        if args.accepted_revision is not None:
            paths = [str(Path(path)) for path in [args.change, *args.binding_file]]
            require(len(set(paths)) == len(paths), "The selected change and binding files must be unique.")
            agreement.update(change=paths[0], binding_files=paths[1:],
                             accepted_revision=resolve_commit(root, args.accepted_revision))
        configuration = read_project_configuration(root)
        config, _ = configuration
        revision = select_framework_revision(framework, config)
        preflight = role.read_preflight(args.coordinator_selection, revision)
        _, entries, fingerprint = read_inputs(root, framework, agreement, revision, configuration)
        selections, values, confirmed = role.resolve_for_start(framework, config, args, preflight)
        required = _select_checks(config, args.required, args.reason)
        require(Path(args.assignment).read_bytes().strip(), "Empty assignment.")
        current = read_candidate(root)
        run_id = slug(args.run or (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]))
        run = local(root, ".agent/runs/" + run_id)
        run.mkdir()
        state = {"format_version": 1, "run_id": run_id, "project_id": config["project_id"],
                 **agreement, "change_id": args.change_id or args.change,
                 "checkout_root": str(root), "created_at": now(), "updated_at": now(),
                 "framework_revision": revision, "accepted_input_fingerprint": fingerprint,
                 "inputs": save_snapshot(run, entries), "config": config, "required_check_ids": required,
                 "required_check_reason": args.reason or "All configured checks are mandatory.",
                 "starting_commit": current["commit"], "candidate": current, "phase": "ready",
                 "assignments": [_save_assignment(run, args.assignment, 1)], "sessions": [],
                 "role_settings": selections,
                 "repair_limit": config.get("repair_limit", 2), "run_repairs": 0,
                 "blockers": [], "next_action": args.next, "checks": [], "reports": [],
                 "active_verifier": None, "history": []}
        problem = None
        if args.coordinator_open or args.coordinator_selection:
            problem = session.record_coordinator(run, state, args.session_id, values, confirmed)
        instance = cls(root, framework, run, state)
        instance._save("start", args.reason or "Bounded assignment accepted from " + args.change)
        result = {"run_id": run_id, "handoff": str(run / "handoff.md"), "accepted_input_fingerprint": fingerprint}
        result.update(observe_run(root, run, state, "run_started"))
        if problem:
            result.update(exit_code=2, session_problem=problem)
        return result

    def commit_checkpoint(self, args: Checkpoint):
        """Apply all requested updates in order under one lock and save one checkpoint."""
        run, state = self.directory, self._state
        require(state["phase"] not in TERMINAL, "Terminal run; use resume to inspect or start a new bounded run.")
        if args.phase != "cancelled" and args.session_role != "coordinator":
            session.require_coordinator_settings(run, state)
        require(not (args.repair and args.new_assignment), "Repair and new assignment are separate checkpoints.")
        require(args.required is None or args.reconcile, "Changing required checks needs --reconcile.")
        require(args.accepted_revision is None or args.reconcile, "Updating the accepted revision needs --reconcile.")
        if args.phase == "cancelled" and has_unfinished_checks(state):
            require(args.ack_stopped, "Cancellation has unfinished checks. Confirm workers and descendants stopped, "
                    "then pass --ack-stopped; replacement work must not overlap them.")
            self.evidence.mark_unfinished_interrupted()
            self.evidence.invalidate(args.reason)
        if args.reconcile:
            self._reconcile(args)
        elif args.phase != "cancelled":
            problems = self._find_mismatches()
            require(not problems, "; ".join(problems) + " Use checkpoint --reconcile.")
            require(not has_unfinished_checks(state), "Unfinished checks require explicit reconciliation.")
        if args.repair or args.new_assignment:
            self._advance_assignment(args)
        self._update_progress(args)
        imported, problem = session.record_launch(run, state, args)
        problem = self.evidence.record_return(args, imported, problem)
        self._save("checkpoint", args.reason)
        result = {"phase": state["phase"], "next_action": state["next_action"], "run_id": state["run_id"]}
        if problem:
            result.update(exit_code=2, session_problem=problem)
        return result

    def _reconcile(self, args):
        root, framework, run, state = self.root, self.framework, self.directory, self._state
        require(not has_unfinished_checks(state) or args.ack_stopped,
                "Unfinished checks: confirm worker/process status and pass --ack-stopped; never replay automatically.")
        agreement = state
        if args.accepted_revision is not None:
            revision = resolve_commit(root, args.accepted_revision)
            agreement = dict(state, accepted_revision=revision)
        config, entries, fingerprint = read_inputs(root, framework, agreement, state["framework_revision"])
        require(config["project_id"] == state["project_id"], "Stable project ID cannot change within a run.")
        require(all(intact(run, a) for a in state["assignments"]), "Assignment changed; preserve and inspect it.")
        required = _select_checks(config, args.required, args.reason)
        self.evidence.mark_unfinished_interrupted()
        self.evidence.invalidate(args.reason)
        if agreement.get("accepted_revision") != state.get("accepted_revision"):
            state.setdefault("previous_agreements", []).append({
                "accepted_revision": state.get("accepted_revision"),
                "accepted_input_fingerprint": state["accepted_input_fingerprint"],
                "files": [item for item in state["inputs"] if item["role"] in {"change", "binding"}],
                "superseded_at": now(), "reason": args.reason,
            })
            state["accepted_revision"] = agreement["accepted_revision"]
        state.update(config=config, inputs=save_snapshot(run, entries), accepted_input_fingerprint=fingerprint,
                     candidate=read_candidate(root),
                     required_check_ids=required, required_check_reason=args.reason)

    def _advance_assignment(self, args):
        run, state = self.directory, self._state
        if state["run_repairs"] >= MAX_RUN_REPAIRS or (args.repair and
                state["assignments"][-1]["repairs"] >= state["repair_limit"]):
            state.update(phase="blocked", blockers=["Repair budget exhausted; a human scope decision is needed."],
                         next_action="Stop repairs. Review evidence and decide whether to end or materially rescope the work.")
            self._save("repair-limit", args.reason)
            raise Refused("Repair budget exhausted; run is blocked.")
        if args.new_assignment:
            new_hash = digest(Path(args.new_assignment).read_bytes())
            require(all(a["sha256"] != new_hash for a in state["assignments"]),
                    "Renaming the same assignment cannot reset its budget.")
            state["assignments"].append(_save_assignment(run, args.new_assignment, len(state["assignments"]) + 1))
        else:
            require(state["phase"] in {"verifying", "blocked"}, "Repairs follow verification or a blocked result.")
            state["assignments"][-1]["repairs"] += 1
            state["assignments"][-1]["attempt"] += 1
        state["run_repairs"] += 1
        self.evidence.invalidate(args.reason)
        state["phase"] = "building"

    def _update_progress(self, args):
        state = self._state
        if args.phase:
            allowed = {"ready": {"building", "verifying", "blocked", "cancelled"},
                       "building": {"verifying", "blocked", "cancelled"},
                       "verifying": {"blocked", "cancelled"}, "blocked": {"verifying", "cancelled"}}
            require(args.phase == state["phase"] or args.phase in allowed.get(state["phase"], set()),
                    "Invalid phase transition; returning to building requires --repair or a materially new assignment.")
            state["phase"] = args.phase
        if args.blocker is not None:
            state["blockers"] = args.blocker
        if args.clear_blockers:
            state["blockers"] = []
        if args.next:
            state["next_action"] = args.next

    def execute_check(self, check_id: str):
        """Check workflow preconditions before capturing a configured command."""
        run, state = self.directory, self._state
        session.require_coordinator_settings(run, state)
        require(state["phase"] in {"building", "verifying"}, "Checks require building or verifying phase.")
        problems = self._find_mismatches()
        require(not problems, "; ".join(problems) + " Use checkpoint --reconcile.")
        require(not has_unfinished_checks(state),
                "Reconcile unfinished checks before starting another command.")
        return self.evidence.execute_check(self.root, self.framework, check_id, self._save)

    def _verify_completion(self):
        root, run, state = self.root, self.directory, self._state
        problems = self._find_mismatches()
        require(not problems, "; ".join(problems))
        session.require_coordinator_settings(run, state)
        require(not read_candidate(root)["status"], "dirty_unrelated_tree: completion needs a clean committed candidate. "
                "Preserve these paths and deliberately commit authorized work or start a new run in a clean checkout:\n" +
                read_candidate(root)["status"])
        require(not has_unfinished_checks(state), "Unfinished checks cannot complete.")
        return self.evidence.validate_for_completion()

    def complete_if_verified(self):
        """Revalidate prior completion or save the first completion or blocker."""
        state = self._state
        require(state["phase"] in {"verifying", "complete"}, "Completion requires the verifying phase.")
        try:
            report_id = self._verify_completion()
        except Refused as error:
            if state["phase"] != "complete":
                state.update(phase="blocked", blockers=[str(error)],
                             next_action="Inspect the blocker; reconcile changes, capture required checks, and obtain a fresh verifier.")
                self._save("completion-blocked", str(error))
            raise
        if state["phase"] != "complete":
            state.update(phase="complete", blockers=[], next_action="Accepted result verified. Stop this bounded run.")
            self._save("complete", "Current candidate, accepted inputs, required checks and verifier hashes agree.")
        return {"run_id": state["run_id"], "phase": "complete", "candidate_commit": state["candidate"]["commit"],
                "verifier_report": report_id}

    def refresh_handoff(self):
        """Report current drift and rewrite only the generated handoff."""
        root, run, state = self.root, self.directory, self._state
        problems = self._find_mismatches()
        next_action = self._write_handoff(problems)
        return {"run_id": state["run_id"], "phase": state["phase"], "change": state["change"],
                "candidate": read_candidate(root), "mismatches": problems,
                "role_settings": state.get("role_settings"),
                "unfinished_check_ids": self.evidence.list_unfinished_checks(),
                "blockers": state["blockers"], "next_action": next_action, "handoff": str(run / "handoff.md")}

    def _find_mismatches(self):
        root, framework, run, state = self.root, self.framework, self.directory, self._state
        problems = []
        try:
            config, _, fingerprint = read_inputs(root, framework, state, state["framework_revision"])
            if config["project_id"] != state["project_id"]:
                problems.append("Project identity changed.")
            if fingerprint != state["accepted_input_fingerprint"]:
                problems.append("Accepted documents/configuration/framework inputs changed.")
            configured = {c["id"] for c in config["checks"]}
            if not set(state["required_check_ids"]) <= configured:
                problems.append("Required check set no longer exists in current configuration.")
        except (OSError, ValueError, KeyError, TypeError, Refused) as error:
            problems.append("Cannot resolve current inputs: " + str(error))
        if read_candidate(root) != state["candidate"]:
            problems.append("Candidate HEAD or working-tree contents changed.")
        for artifact in state["inputs"] + state["assignments"]:
            if not intact(run, artifact):
                problems.append("Snapshot/assignment altered or missing: " + artifact["path"])
        problems.extend(self.evidence.find_integrity_problems())
        return problems

    def _save(self, event, reason):
        """Atomically replace the authoritative state before regenerating the handoff."""
        run, state = self.directory, self._state
        state["updated_at"] = now()
        state["history"].append({"at": now(), "event": event, "reason": reason})
        atomic(local(run, "run.json"), json.dumps(state, indent=2).encode() + b"\n")
        self._write_handoff()

    def _write_handoff(self, mismatches=()):
        run, state = self.directory, self._state
        assignment = state["assignments"][-1]
        next_action = state["next_action"]
        unfinished = self.evidence.list_unfinished_checks()
        if unfinished:
            next_action = "Inspect unfinished workers; confirm they stopped before checkpoint --reconcile --ack-stopped. Do not replay commands."
        elif mismatches:
            next_action = "Inspect mismatches, then explicitly checkpoint --reconcile with a reason; obtain fresh checks and verification."
        rows = ["# Generated handoff — edits are overwritten", "", "run.json is authoritative operational state.", "",
                "Run: " + state["run_id"] + " · project: " + state["project_id"],
                "Phase: " + state["phase"], "Accepted change: " + state["change"],
                *(["Accepted project revision: " + state["accepted_revision"]] if state.get("accepted_revision") else []),
                *["Additional binding file: " + path for path in state.get("binding_files", [])],
                "Candidate: " + state["candidate"]["commit"],
                "Accepted inputs: " + state["accepted_input_fingerprint"],
                "Framework: " + state["framework_revision"],
                "Required checks: " + ", ".join(state["required_check_ids"]), "",
                "## Current assignment", "", local(run, assignment["path"]).read_text(),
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
        atomic(local(run, "handoff.md"), ("\n".join(rows) + "\n").encode())
        return next_action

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
