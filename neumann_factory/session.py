"""Own Coordinator launches and worker invocations, from reservation to settlement."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import uuid

from .agents import RUNTIMES, current_chat
from .capture import REVIEW_DIFF, Capture, find_turn_problem
from .common import (FACTORY_ROOT, PROBLEMS, WORKER_RUN_ENV, Progress, Refused, RunFacts, git, now, read_intact, require,
                     require_record, session_identity)
from .evidence import EvidenceSummary
from .project import review_base
from .role import REPORT_ROLES, find_setting_mismatches, get_requested_settings


@dataclass(frozen=True)
class SessionSummary:
    """What other modules and outside readers can know about the sessions."""
    invocations: tuple      # identity, integration, evidence to review, and settlement or observed state
    coordinator_problem: str | None     # says if another Coordinator than the calling chat owns the run

    @property
    def unsettled(self):
        return tuple(item for item in self.invocations if not item["settled"])

    @property
    def registered(self):
        """Return the invocations whose report was accepted as a claim."""
        return tuple(item for item in self.invocations if item["outcome"] == "registered")

    def latest(self, role):
        return next((item for item in reversed(self.invocations) if item["role"] == role), None)


@dataclass(frozen=True)
class Observation:
    """The run and its checkout as one command sees them under the checkout lock."""
    progress: Progress
    evidence: EvidenceSummary
    checkout: dict | None   # None if it cannot be read
    problems: tuple         # differences that a new worker needs to know about, or that keep a return from counting


class Sessions:
    """One run's Coordinator and worker sessions. Run persists them under its lock."""

    def __init__(self, directory: Path, record: dict, facts: RunFacts):
        self._directory = directory
        self._facts = facts
        self._coordinators = record["coordinators"]
        self._invocations = record["invocations"]

    @classmethod
    def load(cls, directory, record, facts):
        """Validate a saved section, or start an empty one from None."""
        if record is None:
            record = {"coordinators": [], "invocations": []}
        require_record(isinstance(record, dict), directory, "sessions")
        coordinators, invocations = record.get("coordinators"), record.get("invocations")
        require_record(isinstance(coordinators, list) and all(
            isinstance(item, dict) and all(isinstance(item.get(key), str) for key in ("session_id", "thread_id"))
            and isinstance(item.get("observed"), dict) for item in coordinators), directory, "coordinators")
        require_record(isinstance(invocations, list) and all(
            isinstance(item, dict) and _valid_invocation_id(item.get("id"))
            and item.get("role") in REPORT_ROLES
            and type(item.get("integration")) is int
            and isinstance(item.get("context"), dict)
            and (item["role"] != "verifier" or isinstance(item["context"].get("checks"), dict)
                 and type(item["context"].get("alterations")) is int)
            and isinstance(item.get("requested"), dict)
            and (item.get("settlement") is None or _valid_settlement(item, Capture(directory, item)))
            for item in invocations) and len({item["id"] for item in invocations}) == len(invocations),
            directory, "invocations")
        return cls(directory, record, facts)

    def to_record(self):
        return {"coordinators": self._coordinators, "invocations": self._invocations}

    def take_over(self, progress):
        """Record the calling Coordinator, keeping native identity apart from the saved choices."""
        self._refuse_workers()
        chat = current_chat()
        selection = self._facts.role_settings["coordinator"]
        observed = {"runtime": chat.runtime or "unknown", "model": "unknown", "effort": "unknown"}
        self._coordinators.append({
            "session_id": chat.session_id or "unknown", "thread_id": chat.thread_id or "unknown", "at": now(),
            "assignment_id": progress.assignment["id"], "attempt": progress.assignment["attempt"],
            "requested": get_requested_settings(selection), "observed": observed,
            "mismatches": find_setting_mismatches(selection, observed)})

    def require_current_coordinator(self):
        self._refuse_workers()
        problem = self._coordinator_problem()
        require(not problem, problem, "Inspect with resume, then explicitly take over with resume --takeover.")

    def reserve(self, role, present, requested, instructions, brief, *, fresh):
        """Reserve the role's slot and write the worker's whole opening. Return the turn's Capture.

        Another choice of `requested` settings starts a fresh conversation, as `fresh` does.
        A folder without a saved reservation has no effect.
        """
        pending = [item["id"] for item in self._invocations if item["role"] == role and not item.get("settlement")]
        require(not pending, f"The {role} is still running as invocation {', '.join(pending)}.",
                "Wait for it or stop it before another launch.")
        invocation = {"id": str(uuid.uuid4()), "role": role, "integration": present.progress.last_integration,
                      "context": self._context(role, present), "requested": requested,
                      "resume_session": None if fresh else self._reusable(role, requested)}
        turn, project = Capture(self._directory, invocation), Path(self._facts.checkout_root)
        require(git(project, "check-ignore", "-q", "--no-index",
                    str(turn.directory.relative_to(project)) + "/", ok=False).returncode == 0,
                "The capture directory must be ignored by Git.")
        opening, review_diff = self._compose_opening(invocation, turn, present, instructions, brief), None
        if role == "verifier":
            commit = present.progress.candidate["commit"]
            review_diff = _review_diff(project, review_base(project, self._facts.starting_commit, commit), commit)
        invocation["opening"] = turn.write_opening(opening, review_diff)
        self._invocations.append(invocation)
        return turn

    def settle(self, invocation_id, present, *, recovery=False):
        """Record once what became of a turn that ended, and return its status.

        Its report counts, or a problem keeps it from counting. A turn without a trustworthy outcome
        is lost, which only a later command records. That command settles with `recovery`.
        """
        invocation = self._find(invocation_id)
        if invocation.get("settlement"):
            return self._status(invocation)
        role, turn, problem = invocation["role"], Capture(self._directory, invocation), None
        try:
            record, artifact = turn.read_outcome()
        except PROBLEMS as error:
            if not recovery:
                raise Refused(f"Invocation {invocation_id} has no trustworthy outcome. {error}") from error
            invocation["settlement"] = {
                "outcome": "lost",
                "return_problem": "The worker stopped without a usable result. Its edits can remain in the checkout."}
            return self._status(invocation)
        differences = [*present.problems]
        if self._context(role, present) != invocation["context"]:
            differences.append("Invocation is stale for the current assignment or verification context.")
        if changed := turn.find_opening_problem(record):
            differences.append(changed)
        try:
            for found in (find_turn_problem(record), *differences):
                require(not found, found)
            self._require_own_session(role, record["session_id"])
            turn.require_report(record)
        except PROBLEMS as error:
            problem = str(error) or repr(error)
        # A Verifier whose return differs from its reservation does not continue its conversation.
        stale = role == "verifier" and bool(differences)
        invocation.update(
            observed=record["observed"], mismatches=record["mismatches"], recovered=recovery, stale=stale,
            settlement={"outcome": "failed" if problem else "registered", "capture": artifact,
                        "report": record.get("report"), "exit_status": record["exit_status"],
                        "session_id": record["session_id"], **({"return_problem": problem} if problem else {})})
        return self._status(invocation)

    def read_capture(self, invocation_id):
        """Return an invocation's assignment, times, observed settings and raw output, for a reader of the finished run.

        Refuses a settled capture that was altered since.
        """
        invocation = self._find(invocation_id)
        return Capture(self._directory, invocation).describe((invocation.get("settlement") or {}).get("capture"))

    def problem(self, role, progress):
        """Return the latest return problem for a role in the current assignment attempt."""
        latest = next((item for item in reversed(self._invocations) if item["role"] == role
                       and item.get("settlement") and item["context"]["identity"] == self._identity(progress)), None)
        return latest["settlement"].get("return_problem") if latest else None

    def summary(self) -> SessionSummary:
        return SessionSummary(tuple(
            {**self._status(item), "settled": bool(item.get("settlement")),
             "recovered": item.get("recovered", False), "integration": item["integration"],
             "checks": item["context"].get("checks"), "alterations": item["context"].get("alterations")}
            for item in self._invocations), self._coordinator_problem())

    def _refuse_workers(self):
        """Keep a worker that this run launched from changing the run, even if its own identity is unknown."""
        require(os.environ.get(WORKER_RUN_ENV) != self._facts.run_id,
                f"This session is a worker of run {self._facts.run_id}. Only the Coordinator can change the run.",
                "Say in your report what should change.")

    def _coordinator_problem(self):
        """Say if another Coordinator owns the run.

        Compare native threads first, falling back to independently known sessions.
        """
        chat = current_chat()
        if chat.runtime is None or not self._coordinators:
            return None

        def relation(item):
            saved_session = session_identity(item["session_id"])
            saved_runtime = item["observed"].get("runtime")
            if saved_runtime in RUNTIMES and chat.runtime != saved_runtime:
                return False
            if chat.thread_id and item["thread_id"] != "unknown":
                return chat.thread_id == item["thread_id"]
            if chat.session_id and isinstance(saved_session, uuid.UUID):
                return str(saved_session) == chat.session_id
            return None

        current = relation(self._coordinators[-1])
        displaced = any(relation(item) is True for item in self._coordinators[:-1])
        if current is False or (current is None and displaced):
            return f"Active run {self._facts.run_id} records a different Coordinator."
        return None

    def _status(self, invocation):
        """Return the settlement, or observe an unsettled invocation."""
        result = {"invocation_id": invocation["id"], "role": invocation["role"], "requested": invocation["requested"]}
        for key in ("observed", "mismatches"):
            if key in invocation:
                result[key] = invocation[key]
        if settlement := invocation.get("settlement"):
            registered = settlement["outcome"] == "registered"
            return {**result, **settlement,
                    "report_id": f"{invocation['role']}-{invocation['id']}" if registered else None}
        turn = Capture(self._directory, invocation)
        if turn.still_runs():
            return {**result, "outcome": "running"}
        try:
            record, _ = turn.read_outcome()
        except PROBLEMS as error:
            return {**result, "outcome": "stopped", "capture_problem": str(error)}
        return {**result, "outcome": "finished", "exit_status": record["exit_status"]}

    def _find(self, invocation_id):
        saved = next((item for item in self._invocations if item["id"] == invocation_id), None)
        require(saved is not None, f"Invocation {invocation_id} does not belong to the active run.")
        return saved

    def _identity(self, progress):
        """Bind launch and return to the same checkout, run, agreement and assignment attempt."""
        facts, assignment = self._facts, progress.assignment
        return {"project_id": facts.project_id, "project_root": facts.checkout_root, "run_id": facts.run_id,
                "assignment_id": assignment["id"], "attempt": assignment["attempt"],
                "assignment_sha256": assignment["sha256"],
                "agreement_sha256": [item["sha256"] for item in progress.agreement]}

    def _context(self, role, present):
        """Name what a return depends on. A Verifier covers one checkout and the evidence on it."""
        context = {"identity": self._identity(present.progress), "phase": present.progress.phase}
        if role == "verifier":
            context.update(checks=present.evidence.executions, alterations=present.evidence.alterations,
                           checkout=present.checkout)
        return context

    def _reusable(self, role, requested):
        """Return the session of an intact, successful latest turn that can continue with the same settings."""
        latest = next((item for item in reversed(self._invocations) if item["role"] == role), None)
        if (latest and latest["settlement"]["outcome"] != "lost" and latest["requested"] == requested
                and not latest.get("stale")):
            try:
                record, artifact = Capture(self._directory, latest).read_outcome()
            except PROBLEMS:
                return None
            if (artifact == latest["settlement"]["capture"] and record["continuable"]
                    and record["exit_status"] == 0 and not record.get("interrupted")):
                return record["session_id"]
        return None

    def _require_own_session(self, role, session_id):
        """Refuse a session that also acted as the Coordinator or in another role."""
        others = [value for item in self._coordinators for value in (item["session_id"], item["thread_id"])]
        others += [item["settlement"]["session_id"] for item in self._invocations if item["role"] != role
                   and item.get("settlement") and item["settlement"]["outcome"] != "lost"]
        require(session_id != "unknown" and session_identity(session_id) not in map(session_identity, others),
                "Worker identity is unknown or shared with another role.")

    def _compose_opening(self, invocation, turn, present, instructions, brief):
        """Write out what the worker is told: its role, the run as it stands and its task."""
        run, facts, progress = self._directory, self._facts, present.progress
        role_name, current = invocation["role"], progress.assignment
        assignment = read_intact(run, current)
        require(assignment is not None, "Saved assignment altered or missing: " + current["path"])
        original, *amendments = progress.agreement
        reviews = [item["report"]["path"] for item in self.summary().registered if item["role"] == "verifier"]
        context = (
            f"Target checkout: {facts.checkout_root}\nFactory checkout: {FACTORY_ROOT}\n"
            f"Pinned Factory revision: {facts.framework_revision}\n"
            f"Factory role: {role_name}\n"
            f"Run and evidence: {run / 'run.json'}\n"
            f"Original agreement: {run / original['path']}\n"
            + "".join(f"Agreement amendment: {run / item['path']}, approved by the user with the words "
                      f"{json.dumps(item['approval'], ensure_ascii=False)}\n" for item in amendments) +
            f"Current execution brief: {run / current['path']}\n"
            f"Current invocation ID: {turn.id}\n"
            f"Assigned report path: {run / turn.report_path}\n"
            f"Write your {'' if role_name == 'builder' else 'single JSON '}report at that exact path "
            "before ending this turn. "
            "The report is a claim. Keep your final chat response to a short status. "
            "Leave the Factory run state untouched.\n"
            "Read the original agreement and any amendments, which win where they differ from it. Reconcile its authoritative references before acting. "
            "Follow the current assignment and any focused task within that agreement.\n"
        ).encode()
        if role_name == "verifier":
            results = {name: {**item, "output_paths": [str(run / path) for path in item["output_paths"]]}
                       for name, item in present.evidence.current_checks.items()}
            instructions = (f"Pinned candidate: {progress.candidate['commit']}\n"
                            f"Git changes captured at dispatch: {turn.directory / REVIEW_DIFF}\n\n").encode() + instructions
            context += (
                f"Assignment {current['id']}, attempt {current['attempt']}\n"
                f"Current result of each required check: {json.dumps(results)}\n"
            ).encode()
            context += "".join(f"Project configuration changed during this run. {change}\n"
                               for change in progress.configuration_changes).encode()
            context += (b"Follow the recheck scenario procedure.\n" if invocation["resume_session"]
                        else b"Follow the initial independent review procedure.\n")
            if reviews:
                context += (f"Prior Verifier findings: {run / reviews[-1]}\n"
                            "On an initial review, consult earlier findings after deriving scenarios.\n").encode()
        else:
            context += (
                f"Assignment {current['id']}, attempt {current['attempt']}\n"
                "Inspect Git HEAD, status and relevant changes in this checkout before editing. "
                "Preserve work integrated since your last turn.\n"
            ).encode()
            if reviews:
                context += f"Prior Verifier findings: {run / reviews[-1]}\n".encode()
            if progress.phase == "verifying":
                context += b"Preserve the pinned candidate. Use this invocation for investigation.\n"
            if present.problems:
                context += ("Known problems in this checkout:\n"
                            + "".join(f"- {problem}\n" for problem in present.problems)).encode()
        if brief is not None:
            task = brief
            if role_name == "builder":
                context += b"\nCoordinator's saved assignment\n\n" + assignment + b"\n"
        else:
            scope = (f"Apply the shared requirements and the duties assigned to your role ({role_name}). "
                     "Treat other roles' duties and skill references as context only.").encode()
            task = scope + b"\n\nCoordinator's saved assignment\n\n" + assignment
        return instructions + b"\n\n" + context + b"\nCurrent task\n\n" + task


def _valid_invocation_id(value):
    """Factory issues canonical UUIDs. Native session IDs can be opaque, but these cannot."""
    try:
        return isinstance(value, str) and str(uuid.UUID(value)) == value
    except ValueError:
        return False


def _valid_settlement(invocation, turn):
    """Require a registered report to come from the invocation's own capture."""
    settlement = invocation["settlement"]
    if not isinstance(settlement, dict) or settlement.get("outcome") not in ("registered", "failed", "lost"):
        return False
    expected = {"capture": turn.record_path, "report": turn.report_path}
    return settlement["outcome"] != "registered" or all(
        isinstance(settlement.get(key), dict) and settlement[key].get("path") == path
        and isinstance(settlement[key].get("sha256"), str) for key, path in expected.items())


def _review_diff(project, base, candidate):
    require(re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", base), "Invalid base commit for the review diff.")
    committed = git(project, "--no-optional-locks", "-c", "core.fsmonitor=false", "diff", "--no-ext-diff",
                    "--no-textconv", "--no-color", "--submodule=short", "--ignore-submodules=none",
                    base, candidate, "--").stdout
    return f"Committed changes from {base} to pinned candidate {candidate}\n\n".encode() + committed
