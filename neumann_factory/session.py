"""Own Coordinator launches and worker invocations, from reservation to settlement."""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import time
import uuid

from .agents import RUNTIMES, NotStarted, Turn, current_chat, read_turn
from .common import (FACTORY_ROOT, WORKER_RUN_ENV, Progress, Refused, RunFacts, atomic, digest, git, hold_lock, is_held,
                     local, now, read_intact, require, require_record, session_identity)
from .evidence import EvidenceSummary
from .project import review_base
from .role import REPORT_ROLES, find_setting_mismatches, get_requested_settings

PROBLEMS = (OSError, ValueError, KeyError, TypeError, AttributeError, Refused)


@dataclass(frozen=True)
class SessionSummary:
    """What other modules and outside readers can know about the sessions."""
    invocations: tuple      # identity, integration, evidence to review, and settlement or observed state

    @property
    def unsettled(self):
        return tuple(item for item in self.invocations if not item["settled"])

    @property
    def registered(self):
        """Return the invocations whose report was accepted as a claim."""
        return tuple(item for item in self.invocations if item["outcome"] == "registered")

    def latest(self, role):
        return next((item for item in reversed(self.invocations) if item["role"] == role), None)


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
            and (item.get("settlement") is None or _valid_settlement(item))
            for item in invocations) and len({item["id"] for item in invocations}) == len(invocations),
            directory, "invocations")
        return cls(directory, record, facts)

    def to_record(self):
        return {"coordinators": self._coordinators, "invocations": self._invocations}

    def take_over(self, progress):
        """Record the calling Coordinator, keeping native identity apart from the saved choices."""
        chat = current_chat()
        selection = self._facts.role_settings["coordinator"]
        observed = {"runtime": chat.runtime or "unknown", "model": "unknown", "effort": "unknown"}
        self._coordinators.append({
            "session_id": chat.session_id or "unknown", "thread_id": chat.thread_id or "unknown", "at": now(),
            "assignment_id": progress.assignment["id"], "attempt": progress.assignment["attempt"],
            "requested": get_requested_settings(selection), "observed": observed,
            "mismatches": find_setting_mismatches(selection, observed)})

    def refuse_workers(self):
        """Keep a worker that this run launched from changing the run, even if its own identity is unknown."""
        require(os.environ.get(WORKER_RUN_ENV) != self._facts.run_id,
                f"This session is a worker of run {self._facts.run_id}. Only the Coordinator can change the run.",
                "Say in your report what should change.")

    def require_current_coordinator(self):
        self.refuse_workers()
        problem = self.coordinator_problem()
        require(not problem, problem, "Inspect with resume, then explicitly take over with resume --takeover.")

    def coordinator_problem(self):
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

    def begin_dispatch(self, role, progress, evidence, checkout, *, integration, requested, fresh, problems,
                       fallback=None):
        """Reserve the role's slot and create its capture directory.

        `integration` is the number of the last integration, which a Builder also carries without a pin.
        Another choice of `requested` settings starts a fresh conversation.
        `problems` are observed differences the worker needs to know about.
        `fallback` is the refused resume that this fresh launch replaces.
        """
        pending = [item["id"] for item in self._invocations if item["role"] == role and not item.get("settlement")]
        require(not pending, f"The {role} is still running as invocation {', '.join(pending)}.",
                "Wait for it or stop it before another launch.")
        context = self._context(role, progress, evidence, checkout)
        latest = self._latest(role)
        if fallback:
            require(latest and fallback["run_id"] == self._facts.run_id and latest["id"] == fallback["dispatch_id"]
                    and latest["context"] == context, "The dispatch context changed before fresh fallback.")
            terminal, artifact = _read_terminal(self._directory, latest)
            require(latest["settlement"]["capture"] == artifact and terminal["resume_unavailable"],
                    "The resume refusal cannot support fresh fallback.")
        invocation = {"id": str(uuid.uuid4()), "role": role, "integration": integration, "context": context,
                      "requested": requested,
                      "resume_session": None if fresh or fallback else self._reusable(latest, requested),
                      "fallback_from": latest["id"] if fallback else None}
        project = Path(self._facts.checkout_root)
        directory = local(self._directory, _capture_directory(invocation))
        require(git(project, "check-ignore", "-q", "--no-index",
                    str(directory.relative_to(project)) + "/", ok=False).returncode == 0,
                "The capture directory must be ignored by Git.")
        directory.parent.mkdir(exist_ok=True)
        directory.mkdir()
        (directory / "worker.lock").touch(exist_ok=False)
        reviews = [item["report"]["path"] for item in self.summary().registered if item["role"] == "verifier"]
        self._invocations.append(invocation)
        return Dispatch(self._directory, self._facts, progress, evidence, reviews[-1] if reviews else None,
                        tuple(problems), invocation)

    def require_current(self, invocation_id, progress, evidence, checkout):
        """Check that an invocation still owns its role's return slot in the same context."""
        invocation = self._find(invocation_id)
        require(not invocation.get("settlement") and self._latest(invocation["role"]) is invocation,
                "Invocation is stale: it no longer owns the worker return slot.")
        require(self._context(invocation["role"], progress, evidence, checkout) == invocation["context"],
                "Invocation is stale for the current assignment or verification context.")

    def settle(self, invocation_id, revalidate, *, recovery=False):
        """Validate a finished capture, then record its report or return the problem that keeps it from counting.

        Refuses if the outcome is untrustworthy, which leaves the invocation unsettled.
        `revalidate` checks the invocation against the present checkout. `recovery` says
        that a later command had to do this.
        """
        invocation = self._find(invocation_id)
        try:
            record, artifact = _read_terminal(self._directory, invocation)
        except PROBLEMS as error:
            raise Refused(f"Invocation {invocation_id} has no trustworthy outcome. {error}") from error
        report = record.get("report")
        try:
            problem = _terminal_problem(record)
            require(not problem, problem)
            revalidate()
            self._require_own_session(invocation["role"], record["session_id"])
            require(report and report["path"] == _capture_directory(invocation) + "/report.json",
                    "Worker did not write its assigned report.json.")
            data = read_intact(self._directory, report)
            require(data is not None, "Worker report altered or missing after terminal capture.")
            if invocation["role"] == "verifier":    # The Coordinator reads a Builder report as written.
                _validate_verifier_report(data)
        except PROBLEMS as error:
            problem = str(error) or repr(error)
        invocation.update(observed=record["observed"], mismatches=record["mismatches"], recovered=recovery, settlement={
            "outcome": "failed" if problem else "registered", "capture": artifact, "report": report,
            "exit_status": record["exit_status"], "session_id": record["session_id"],
            **({"return_problem": problem} if problem else {})})
        return problem

    def settle_lost(self, invocation_id):
        """Close an invocation whose worker stopped without a trustworthy outcome."""
        self._find(invocation_id)["settlement"] = {
            "outcome": "lost",
            "return_problem": "The worker stopped without a usable result. Its edits can remain in the checkout.",
        }

    def status(self, invocation_id):
        """Return the settlement, or observe an unsettled invocation."""
        invocation = self._find(invocation_id)
        result = {"invocation_id": invocation_id, "role": invocation["role"], "requested": invocation["requested"]}
        for key in ("observed", "mismatches"):
            if key in invocation:
                result[key] = invocation[key]
        if settlement := invocation.get("settlement"):
            registered = settlement["outcome"] == "registered"
            return {**result, **settlement, "report_id": f"{invocation['role']}-{invocation_id}" if registered else None}
        if is_held(self._lock(invocation)):
            return {**result, "outcome": "running"}
        try:
            record, _ = _read_terminal(self._directory, invocation)
        except PROBLEMS as error:
            return {**result, "outcome": "stopped", "capture_problem": str(error)}
        return {**result, "outcome": "finished", "exit_status": record["exit_status"]}

    def read_capture(self, invocation_id):
        """Return an invocation's assignment, times, observed settings and raw output, for a reader of the finished run.

        Refuses a settled capture that was altered since. If the worker left no trustworthy
        outcome, this returns what its launcher saved, with None for what is unknown.
        """
        invocation = self._find(invocation_id)
        settlement = invocation.get("settlement")
        captured = settlement and settlement.get("capture")
        try:
            record, artifact = _read_terminal(self._directory, invocation)
            require(not captured or artifact == captured, "Its record differs from the settled one.")
        except PROBLEMS as error:
            require(not captured, f"The capture of invocation {invocation_id} is altered or missing. {error}")
            record = _read_launch(self._directory, invocation)
        try:
            stdout = local(self._directory, _capture_directory(invocation) + "/stdout.jsonl").read_bytes()
        except (OSError, Refused) as error:
            require(not captured, f"The output of invocation {invocation_id} cannot be read. {error}")
            stdout = b""
        return {**{key: invocation["context"]["identity"][key] for key in ("assignment_id", "attempt")},
                **{key: record.get(key) for key in ("started_at", "finished_at", "duration_ms")},
                "observed": record.get("observed", {}), "stdout": stdout, "resumed": bool(invocation["resume_session"]),
                "session_id": record.get("claude_session_id") or invocation["resume_session"]}

    def problem(self, role, progress):
        """Return the latest return problem for a role in the current assignment attempt."""
        latest = next((item for item in reversed(self._invocations) if item["role"] == role
                       and item.get("settlement") and item["context"]["identity"] == self._identity(progress)), None)
        return latest["settlement"].get("return_problem") if latest else None

    def summary(self) -> SessionSummary:
        return SessionSummary(tuple(
            {**self.status(item["id"]), "settled": bool(item.get("settlement")),
             "recovered": item.get("recovered", False), "integration": item["integration"],
             "checks": item["context"].get("checks"), "alterations": item["context"].get("alterations")}
            for item in self._invocations))

    def _lock(self, invocation):
        return local(self._directory, _lock_path(invocation))

    def _find(self, invocation_id):
        saved = next((item for item in self._invocations if item["id"] == invocation_id), None)
        require(saved is not None, f"Invocation {invocation_id} does not belong to the active run.")
        return saved

    def _latest(self, role):
        return next((item for item in reversed(self._invocations) if item["role"] == role), None)

    def _identity(self, progress):
        """Bind launch and return to the same checkout, run, agreement and assignment attempt."""
        facts, assignment = self._facts, progress.assignment
        return {"project_id": facts.project_id, "project_root": facts.checkout_root, "run_id": facts.run_id,
                "assignment_id": assignment["id"], "attempt": assignment["attempt"],
                "assignment_sha256": assignment["sha256"],
                "agreement_sha256": [item["sha256"] for item in progress.agreement]}

    def _context(self, role, progress, evidence, checkout):
        """Name what a return depends on. A Verifier covers one checkout and the evidence on it."""
        context = {"identity": self._identity(progress), "phase": progress.phase}
        if role == "verifier":
            context.update(checks=evidence.executions, alterations=evidence.alterations, checkout=checkout)
        return context

    def _reusable(self, latest, requested):
        """Return the session of an intact, successful earlier turn that can continue with the same settings."""
        if latest and latest["settlement"]["outcome"] != "lost" and latest["requested"] == requested:
            try:
                record, artifact = _read_terminal(self._directory, latest)
            except PROBLEMS:
                return None
            if (artifact == latest["settlement"]["capture"] and record["continuable"]
                    and record["exit_status"] == 0 and not record.get("interrupted")
                    and not record.get("review_problem")):
                return record["session_id"]
        return None

    def _require_own_session(self, role, session_id):
        """Refuse a session that also acted as the Coordinator or in another role."""
        others = [value for item in self._coordinators for value in (item["session_id"], item["thread_id"])]
        others += [item["settlement"]["session_id"] for item in self._invocations if item["role"] != role
                   and item.get("settlement") and item["settlement"]["outcome"] != "lost"]
        require(session_id != "unknown" and session_identity(session_id) not in map(session_identity, others),
                "Worker identity is unknown or shared with another role.")


def _valid_invocation_id(value):
    """Factory issues canonical UUIDs. Native session IDs can be opaque, but these cannot."""
    try:
        return isinstance(value, str) and str(uuid.UUID(value)) == value
    except ValueError:
        return False


def _valid_settlement(invocation):
    """Require a registered report to come from the invocation's own capture."""
    settlement = invocation["settlement"]
    if not isinstance(settlement, dict) or settlement.get("outcome") not in ("registered", "failed", "lost"):
        return False
    expected = {"capture": _capture_path(invocation), "report": _capture_directory(invocation) + "/report.json"}
    return settlement["outcome"] != "registered" or all(
        isinstance(settlement.get(key), dict) and settlement[key].get("path") == path
        and isinstance(settlement[key].get("sha256"), str) for key, path in expected.items())


def _capture_directory(invocation):
    return f"artifacts/{invocation['role']}-{invocation['id']}"


def _lock_path(invocation):
    return _capture_directory(invocation) + "/worker.lock"


def _capture_path(invocation):
    return _capture_directory(invocation) + "/invocation.json"


@dataclass(frozen=True)
class Dispatch:
    """A reserved invocation with the run as it stood at reservation."""
    _run: Path
    _facts: RunFacts
    _progress: Progress
    _evidence: EvidenceSummary
    _prior_review: str | None
    _problems: tuple
    _invocation: dict

    @property
    def id(self):
        return self._invocation["id"]

    @property
    def directory(self):
        return local(self._run, _capture_directory(self._invocation))

    def lease(self):
        """Hold the worker lease. A worker that inherits the descriptor keeps it held."""
        return hold_lock(local(self._run, _lock_path(self._invocation)), f"Invocation {self.id} is still running.")

    def _prompt(self, instructions, assignment, brief):
        run, facts, evidence, progress = self._run, self._facts, self._evidence, self._progress
        role_name, current = self._invocation["role"], progress.assignment
        original, *amendments = progress.agreement
        dispatch_id = self.id
        report = self.directory / "report.json"
        context = (
            f"Target checkout: {facts.checkout_root}\nFactory checkout: {FACTORY_ROOT}\n"
            f"Pinned Factory revision: {facts.framework_revision}\n"
            f"Factory role: {role_name}\n"
            f"Run and evidence: {run / 'run.json'}\n"
            f"Original agreement: {run / original['path']}\n"
            + "".join(f"Agreement amendment: {run / item['path']}, approved by the user with the words "
                      f"{json.dumps(item['approval'], ensure_ascii=False)}\n" for item in amendments) +
            f"Current execution brief: {run / current['path']}\n"
            f"Current invocation ID: {dispatch_id}\n"
            f"Assigned report path: {report}\n"
            f"Write your {'' if role_name == 'builder' else 'single JSON '}report at that exact path "
            "before ending this turn. "
            "The report is a claim. Keep your final chat response to a short status. "
            "Leave the Factory run state untouched.\n"
            "Read the original agreement and any amendments, which win where they differ from it. Reconcile its authoritative references before acting. "
            "Follow the current assignment and any focused task within that agreement.\n"
        ).encode()
        if role_name == "verifier":
            results = {name: {**item, "output_paths": [str(run / path) for path in item["output_paths"]]}
                       for name, item in evidence.current_checks.items()}
            context += (
                f"Assignment {current['id']}, attempt {current['attempt']}\n"
                f"Current result of each required check: {json.dumps(results)}\n"
            ).encode()
            context += "".join(f"Project configuration changed during this run. {change}\n"
                               for change in progress.configuration_changes).encode()
            context += (b"Follow the recheck scenario procedure.\n" if self._invocation["resume_session"]
                        else b"Follow the initial independent review procedure.\n")
            if self._prior_review:
                context += (f"Prior Verifier findings: {run / self._prior_review}\n"
                            "On an initial review, consult earlier findings after deriving scenarios.\n").encode()
        elif role_name == "builder":
            context += (
                f"Assignment {current['id']}, attempt {current['attempt']}\n"
                "Inspect Git HEAD, status and relevant changes in this checkout before editing. "
                "Preserve work integrated since your last turn.\n"
            ).encode()
            if self._prior_review:
                context += f"Prior Verifier findings: {run / self._prior_review}\n".encode()
            if self._progress.phase == "verifying":
                context += b"Preserve the pinned candidate. Use this invocation for investigation.\n"
            if self._problems:
                context += ("Known problems in this checkout:\n"
                            + "".join(f"- {problem}\n" for problem in self._problems)).encode()
        if brief is not None:
            task = brief
            if role_name == "builder":
                context += b"\nCoordinator's saved assignment\n\n" + assignment + b"\n"
        else:
            scope = (f"Apply the shared requirements and the duties assigned to your role ({role_name}). "
                     "Treat other roles' duties and skill references as context only.").encode()
            task = scope + b"\n\nCoordinator's saved assignment\n\n" + assignment
        return instructions + b"\n\n" + context + b"\nCurrent task\n\n" + task

    def launch(self, instructions, assignment, brief, *, startup, revalidate_return, worker_fds):
        """Run a reserved invocation and persist the terminal record before registration."""
        project, run, invocation = Path(self._facts.checkout_root), self._run, self._invocation
        directory = self.directory
        role = invocation["role"]
        requested = invocation["requested"]
        resumed = invocation["resume_session"]
        turn = Turn(requested, project, resumed)
        turn.env[WORKER_RUN_ENV] = self._facts.run_id
        identity = {**invocation["context"]["identity"], "dispatch_id": invocation["id"],
                    "worker_role": role, "resumed": bool(resumed)}
        if thread := current_chat().thread_id:
            identity["coordinator_chat_id"] = thread
        if requested["runtime"] == "claude-code":
            identity["claude_session_id"] = turn.session_id     # Known before the launch, unlike a Codex session.
        record = {**identity, "requested": requested, "launch_context": invocation["context"],
                  "resume_session": resumed, "started_at": now(), "finished_at": None, "exit_status": None,
                  "stdout": "stdout.jsonl", "stderr": "stderr.log", "prompt": "prompt.md",
                  "events": "events.jsonl"}
        if invocation["fallback_from"]:
            record["fallback_from"] = invocation["fallback_from"]
        prompt = self._prompt(instructions, assignment, brief)
        if role == "verifier":
            commit = self._progress.candidate["commit"]
            review = directory / "review.diff"
            atomic(review, _review_diff(project, review_base(project, self._facts.starting_commit, commit), commit))
            prompt = f"Pinned candidate: {commit}\nGit changes captured at dispatch: {review}\n\n".encode() + prompt
        atomic(directory / "prompt.md", prompt)
        atomic(directory / "invocation.json", json.dumps(record, indent=2).encode() + b"\n")

        started = time.monotonic()
        with (directory / "events.jsonl").open("x", encoding="utf-8") as events:
            _write_event(events, identity, "worker_dispatched", record["started_at"], launcher_cwd=str(Path.cwd()))
            with (directory / "stdout.jsonl").open("xb") as out, (directory / "stderr.log").open("xb") as err:
                try:
                    record["exit_status"] = turn.run(prompt, out, err, starting=startup, pass_fds=worker_fds)
                except (NotStarted, OSError) as error:
                    record["launch_error"] = str(error)
                except KeyboardInterrupt:
                    record["interrupted"] = True
            if role == "verifier":
                try:
                    revalidate_return()
                except (OSError, ValueError, TypeError, KeyError, Refused) as error:
                    record["review_problem"] = str(error) or "Review revalidation was incomplete."
            record.update(finished_at=now(), duration_ms=round((time.monotonic() - started) * 1000))
            stdout, stderr = ((directory / name).read_bytes() for name in ("stdout.jsonl", "stderr.log"))
            record.update(_turn_result(record, stdout, stderr))
            record["mismatches"] = find_setting_mismatches(requested, record["observed"])
            report_path = directory / "report.json"
            if report_path.exists() or report_path.is_symlink():
                try:
                    record["report"] = _artifact(run, report_path)
                except (OSError, Refused) as error:
                    record["report_problem"] = str(error)
            outcome = {key: record[key] for key in ("exit_status", "duration_ms", "launch_error",
                                                   "interrupted", "review_problem") if key in record}
            _write_event(events, identity, "worker_outcome", record["finished_at"],
                         invocation_record=_capture_path(invocation), **outcome)

        names = ["prompt.md", "events.jsonl", "stdout.jsonl", "stderr.log"]
        if role == "verifier":
            names.append("review.diff")
        record["capture_outputs"] = [_artifact(run, directory / name) for name in names]
        atomic(directory / "invocation.json", json.dumps(record, indent=2).encode() + b"\n")
        return record


def _review_diff(project, base, candidate):
    require(re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", base), "Invalid base commit for the review diff.")
    committed = git(project, "--no-optional-locks", "-c", "core.fsmonitor=false", "diff", "--no-ext-diff",
                    "--no-textconv", "--no-color", "--submodule=short", "--ignore-submodules=none",
                    base, candidate, "--").stdout
    return f"Committed changes from {base} to pinned candidate {candidate}\n\n".encode() + committed


def _unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        require(key not in fields, "Duplicate JSON field: " + key)
        fields[key] = value
    return fields


def _validate_verifier_report(data):
    """Check what the Factory uses from a Verifier report. The rest is for the Coordinator."""
    report = json.loads(data, object_pairs_hook=_unique_fields)
    require(isinstance(report, dict), "Verifier report must be an object.")
    require(report.get("verdict") in {"pass", "fail", "inconclusive"}, "Invalid verifier verdict.")
    require(isinstance(report.get("omissions"), list), "Missing verifier omissions array.")
    for omission in report["omissions"]:
        require(isinstance(omission, dict) and isinstance(omission.get("description"), str)
                and omission["description"] and type(omission.get("blocking")) is bool,
                "Each omission needs a description and boolean blocking field.")


def _turn_result(record, stdout, stderr):
    session_id = record.get("claude_session_id") or record["resume_session"]
    return asdict(read_turn(record["requested"], session_id, record["resumed"], record["exit_status"], stdout, stderr))


def _artifact(run, path):
    relative = str(path.relative_to(run))
    path = local(run, relative)
    require(path.is_file(), f"Missing or invalid invocation file: {relative}")
    return {"path": relative, "sha256": digest(path.read_bytes())}


def _write_event(stream, identity, kind, timestamp, **details):
    stream.write(json.dumps({"event": kind, "timestamp": timestamp, **identity, **details}) + "\n")
    stream.flush()
    os.fsync(stream.fileno())


def _read_launch(run, invocation):
    """Read what the launcher saved before the worker started, if it got that far."""
    try:
        record = json.loads(local(run, _capture_path(invocation)).read_bytes())
    except (OSError, ValueError, Refused):
        return {}
    return record if isinstance(record, dict) and record.get("dispatch_id") == invocation["id"] else {}


def _read_terminal(run, invocation):
    """Validate a finished invocation against its reservation and original capture."""
    relative = _capture_path(invocation)
    raw = local(run, relative).read_bytes()
    record = json.loads(raw, object_pairs_hook=_unique_fields)
    expected = {**invocation["context"]["identity"], "dispatch_id": invocation["id"],
                "worker_role": invocation["role"],
                "requested": invocation["requested"], "launch_context": invocation["context"],
                "resume_session": invocation["resume_session"],
                "resumed": bool(invocation["resume_session"])}
    status = record.get("exit_status")
    require(all(record.get(key) == value for key, value in expected.items())
            and isinstance(record.get("finished_at"), str) and record["finished_at"]
            and (type(status) is int or (status is None and (record.get("launch_error") or record.get("interrupted")))),
            "No trustworthy terminal outcome for this reservation.")
    directory = _capture_directory(invocation)
    names = ["prompt.md", "events.jsonl", "stdout.jsonl", "stderr.log"]
    if invocation["role"] == "verifier":
        names.append("review.diff")
    artifacts = record["capture_outputs"]
    require([item["path"] for item in artifacts] == [directory + "/" + name for name in names],
            "Terminal capture has unexpected output paths.")
    outputs = dict(zip(names, (read_intact(run, item) for item in artifacts)))
    require(all(data is not None for data in outputs.values()), "Capture output altered or missing.")
    first, last = map(json.loads, outputs["events.jsonl"].splitlines())
    identity = (*invocation["context"]["identity"], "dispatch_id", "worker_role", "resumed",
                "claude_session_id", "coordinator_chat_id")
    require(first["event"] == "worker_dispatched" and last["event"] == "worker_outcome"
            and all(event.get(key) == record.get(key) for event in (first, last) for key in identity)
            and first.get("timestamp") == record["started_at"]
            and last.get("invocation_record") == relative and last.get("timestamp") == record["finished_at"]
            and all(last.get(key) == record.get(key) for key in
                    ("exit_status", "duration_ms", "launch_error", "interrupted", "review_problem")),
            "Capture lifecycle disagrees with its terminal record.")
    observed = _turn_result(record, outputs["stdout.jsonl"], outputs["stderr.log"])
    require(all(record.get(key) == value for key, value in observed.items())
            and record.get("mismatches") == find_setting_mismatches(record["requested"], observed["observed"]),
            "Capture observations disagree with the runtime output.")
    return record, {"path": relative, "sha256": digest(raw)}


def _terminal_problem(record):
    if record.get("launch_error"):
        return record["launch_error"]
    if record.get("interrupted"):
        return "Worker execution was interrupted."
    if record["exit_status"] != 0:
        return f"Worker returned exit status {record['exit_status']}."
    if record.get("review_problem"):
        return record["review_problem"]
    if not record["runtime_success"]:
        return "Expected one successful terminal turn from the addressed worker."
    return record.get("report_problem")
