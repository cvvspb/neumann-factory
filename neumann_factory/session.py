"""Own Coordinator launches and worker invocations, from reservation to settlement."""
from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

from . import claude, codex, tracing
from .common import (FACTORY_ROOT, FEEDBACK_CHAT_ENV, RUNTIME_IDENTITY_ENV, Progress, Refused, RunFacts,
                     atomic, digest, git, local, now, read_intact, require, require_record, runtime_identity,
                     session_identity)
from .evidence import EvidenceSummary
from .role import REPORT_ROLES, REVIEW_ROLES, find_setting_mismatches, get_requested_settings

RUNTIMES = {"codex": codex, "claude-code": claude}
PROBLEMS = (OSError, ValueError, KeyError, TypeError, AttributeError, Refused)


@dataclass(frozen=True)
class Producer:
    """One finished worker turn, identified by its invocation ID."""
    invocation_id: str
    role: str
    session_id: str
    assignment_id: int
    attempt: int
    review_context: dict | None
    capture: tuple          # artifacts that must stay intact for the report to count
    report: dict | None
    data: bytes | None
    problem: str | None     # why the return cannot be attributed or is out of date


@dataclass(frozen=True)
class SessionSummary:
    """What other modules and outside readers can know about the sessions."""
    generation: int         # changes with each Coordinator takeover
    invocations: tuple      # identity, settlement or observed state, and next step

    @property
    def unsettled(self):
        return tuple(item for item in self.invocations if not item["settled"])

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
            and item.get("role") in REPORT_ROLES and isinstance(item.get("context"), dict)
            and isinstance(item.get("requested"), dict)
            and (item.get("settlement") is None or isinstance(item["settlement"], dict))
            for item in invocations) and len({item["id"] for item in invocations}) == len(invocations),
            directory, "invocations")
        return cls(directory, record, facts)

    def to_record(self):
        return {"coordinators": self._coordinators, "invocations": self._invocations}

    def take_over(self, progress):
        """Record the calling Coordinator, keeping native identity apart from the saved choices."""
        runtime, session_id, thread_id = runtime_identity()
        selection = self._facts.role_settings["coordinator"]
        observed = {"runtime": runtime or "unknown", "model": "unknown", "effort": "unknown"}
        self._coordinators.append({
            "session_id": session_id or "unknown", "thread_id": thread_id or "unknown", "at": now(),
            "assignment_id": progress.assignment["id"], "attempt": progress.assignment["attempt"],
            "requested": get_requested_settings(selection), "observed": observed,
            "mismatches": find_setting_mismatches(selection, observed)})

    def require_current_coordinator(self):
        """Compare native threads first, falling back to independently known sessions."""
        runtime, session_id, thread_id = runtime_identity()
        if runtime is None or not self._coordinators:
            return

        def relation(item):
            saved_session = session_identity(item["session_id"])
            saved_runtime = item["observed"].get("runtime")
            if saved_runtime in RUNTIMES and runtime != saved_runtime:
                return False
            if thread_id and item["thread_id"] != "unknown":
                return thread_id == item["thread_id"]
            if session_id and isinstance(saved_session, uuid.UUID):
                return str(saved_session) == session_id
            return None

        current = relation(self._coordinators[-1])
        displaced = any(relation(item) is True for item in self._coordinators[:-1])
        require(current is not False and not (current is None and displaced),
                f"Active run {self._facts.run_id} records a different Coordinator. "
                "Inspect with resume, then explicitly take over with resume --takeover.")

    def begin_dispatch(self, role, progress, evidence, checkout, *, fresh, fallback=None):
        """Reserve the role's slot and create its capture directory.

        `fallback` is the refused resume that this fresh launch replaces.
        """
        pending = [item["id"] for item in self._invocations if item["role"] == role and not item.get("settlement")]
        require(not pending, f"Reconcile the unresolved invocation before another {role} launch: "
                + ", ".join(pending))
        context = self._context(role, progress, evidence.review_context, checkout)
        latest = self._latest(role)
        if fallback:
            require(latest and fallback["run_id"] == self._facts.run_id and latest["id"] == fallback["dispatch_id"]
                    and latest["context"] == context, "The dispatch context changed before fresh fallback.")
            terminal, artifact = _read_terminal(self._directory, latest)
            require(latest["settlement"]["capture"] == artifact and terminal["resume_unavailable"],
                    "The resume refusal cannot support fresh fallback.")
        invocation = {"id": str(uuid.uuid4()), "role": role, "context": context,
                      "requested": get_requested_settings(self._facts.role_settings[role]),
                      "resume_session": None if fresh or fallback or role == "observer" else self._reusable(latest),
                      "fallback_from": latest["id"] if fallback else None}
        project = Path(self._facts.checkout_root)
        directory = local(self._directory, _capture_directory(invocation))
        require(git(project, "check-ignore", "-q", "--no-index",
                    str(directory.relative_to(project)) + "/", ok=False).returncode == 0,
                "The capture directory must be ignored by Git.")
        directory.parent.mkdir(exist_ok=True)
        directory.mkdir()
        (directory / "worker.lock").touch(exist_ok=False)
        self._invocations.append(invocation)
        return Dispatch(self._directory, self._facts, progress, evidence, invocation)

    def require_current(self, invocation_id, progress, evidence, checkout):
        """Check that an invocation still owns its role's return slot in the same context."""
        invocation = self._find(invocation_id)
        require(not invocation.get("settlement") and self._latest(invocation["role"]) is invocation,
                "Invocation is stale: it no longer owns the worker return slot.")
        require(self._context(invocation["role"], progress, evidence.review_context, checkout) == invocation["context"],
                "Invocation is stale for the current Coordinator, assignment or verification context.")

    def accept_capture(self, invocation_id, revalidate) -> Producer:
        """Read a finished capture and check its outcome, currency, identity and report file.

        Refuses if the outcome is untrustworthy. Any later problem is returned with
        the producer so the invocation can still be settled. `revalidate` checks the
        invocation against the present checkout.
        """
        invocation = self._find(invocation_id)
        try:
            record, artifact = _read_terminal(self._directory, invocation)
        except PROBLEMS as error:
            guidance = self.status(invocation_id)["next_action"]
            raise Refused(f"Invocation {invocation_id} has no trustworthy terminal outcome. {guidance}") from error
        report, data, problem = record.get("report"), None, None
        try:
            problem = _terminal_problem(record)
            require(not problem, problem)
            revalidate()
            self._require_own_session(invocation["role"], record["session_id"])
            require(report and report["path"] == _capture_directory(invocation) + "/report.json",
                    "Worker did not write its assigned report.json.")
            data = read_intact(self._directory, report)
            require(data is not None, "Worker report altered or missing after terminal capture.")
        except PROBLEMS as error:
            problem = str(error)
        invocation.update(observed=record["observed"], mismatches=record["mismatches"], settlement={
            "outcome": "returned", "capture": artifact, "report": report, "report_id": None,
            "exit_status": record["exit_status"], "session_id": record["session_id"]})
        identity = invocation["context"]["identity"]
        return Producer(invocation_id, invocation["role"], record["session_id"], identity["assignment_id"],
                        identity["attempt"], invocation["context"].get("review_context"),
                        (artifact, *record["capture_outputs"]), report, data, problem)

    def settle(self, producer, outcome, *, recovery=False):
        """Record what became of an accepted capture, and if a later command recovered it."""
        invocation = self._find(producer.invocation_id)
        invocation["recovered"] = recovery
        settlement = invocation["settlement"]
        if outcome.problem:
            settlement.update(outcome="failed", return_problem=outcome.problem)
        else:
            settlement.update(outcome="registered", report_id=outcome.report_id)

    def abandon(self, invocation_id):
        """Close an invocation without an outcome once its worker has released the lease."""
        invocation = self._find(invocation_id)
        # A stopped worker cannot race publication or registration while we hold its lock.
        with _lease(self._directory, invocation):
            require(self.status(invocation_id)["outcome"] != "terminal",
                    f"Invocation has a trustworthy terminal outcome. Run dispatch --recover {invocation_id}.")
            invocation["settlement"] = {
                "outcome": "abandoned", "report_id": None,
                "return_problem": "Coordinator confirmed the worker stopped and accounted for its effects.",
            }

    def status(self, invocation_id):
        """Return the settlement, or observe an unsettled invocation and name the next step."""
        invocation = self._find(invocation_id)
        result = {"invocation_id": invocation_id, "role": invocation["role"]}
        if invocation.get("settlement"):
            return {**result, **invocation["settlement"]}
        try:
            record, _ = _read_terminal(self._directory, invocation)
        except PROBLEMS as error:
            try:
                with _lease(self._directory, invocation):
                    pass
            except Refused:
                return {**result, "outcome": "active", "next_action": "Wait for the worker to stop."}
            except OSError as lock_error:
                error = lock_error
            return {**result, "outcome": "unknown", "capture_problem": str(error),
                    "next_action": f"Confirm the worker stopped and account for its effects, then run "
                                   f"`dispatch --abandon {invocation_id}`."}
        return {**result, "outcome": "terminal", "exit_status": record["exit_status"],
                "next_action": f"Run `dispatch --recover {invocation_id}`."}

    def problem(self, role, progress):
        """Return the latest return problem for a role in the current assignment attempt."""
        latest = next((item for item in reversed(self._invocations) if item["role"] == role
                       and item.get("settlement") and item["settlement"]["outcome"] != "abandoned"
                       and item["context"]["identity"] == self._identity(progress)), None)
        return latest["settlement"].get("return_problem") if latest else None

    def producers(self) -> dict:
        """Map each registered report to the invocation and role that settled with it."""
        return {item["settlement"]["report_id"]: (item["id"], item["role"]) for item in self._invocations
                if item.get("settlement") and item["settlement"].get("report_id")}

    def summary(self) -> SessionSummary:
        return SessionSummary(len(self._coordinators), tuple(
            {**self.status(item["id"]), "settled": bool(item.get("settlement")),
             "recovered": item.get("recovered", False)} for item in self._invocations))

    def _find(self, invocation_id):
        saved = next((item for item in self._invocations if item["id"] == invocation_id), None)
        require(saved is not None, f"Invocation {invocation_id} does not belong to the active run.")
        return saved

    def _latest(self, role):
        return next((item for item in reversed(self._invocations) if item["role"] == role), None)

    def _identity(self, progress):
        """Bind launch and return to the same checkout, run and assignment attempt."""
        facts, assignment = self._facts, progress.assignment
        return {"project_id": facts.project_id, "project_root": facts.checkout_root, "run_id": facts.run_id,
                "assignment_id": assignment["id"], "attempt": assignment["attempt"],
                "assignment_sha256": assignment["sha256"],
                "original_assignment_sha256": facts.original_assignment["sha256"]}

    def _context(self, role, progress, review_context, checkout):
        context = {"identity": self._identity(progress), "phase": progress.phase,
                   "coordinator_generation": len(self._coordinators)}
        if role in REVIEW_ROLES:
            context.update(review_context=review_context, checkout=checkout)
        return context

    def _reusable(self, latest):
        """Return the session of an intact, successful earlier turn that can continue."""
        if latest and latest["settlement"]["outcome"] != "abandoned":
            try:
                record, artifact = _read_terminal(self._directory, latest)
            except PROBLEMS:
                return None
            if (artifact == latest["settlement"]["capture"] and record["continuable"]
                    and record["exit_status"] == 0 and not record["mismatches"] and not record.get("interrupted")
                    and not record.get("review_problem")):
                return record["session_id"]
        return None

    def _require_own_session(self, role, session_id):
        """Refuse a session that also acted as the Coordinator or in another role."""
        others = [value for item in self._coordinators for value in (item["session_id"], item["thread_id"])]
        others += [item["settlement"]["session_id"] for item in self._invocations if item["role"] != role
                   and item.get("settlement") and item["settlement"]["outcome"] != "abandoned"]
        require(session_id != "unknown" and session_identity(session_id) not in map(session_identity, others),
                "Worker identity is unknown or shared with another role.")


def _valid_invocation_id(value):
    """Factory issues canonical UUIDs. Native session IDs can be opaque, but these cannot."""
    try:
        return isinstance(value, str) and str(uuid.UUID(value)) == value
    except ValueError:
        return False


def _capture_directory(invocation):
    return f"artifacts/{invocation['role']}-{invocation['id']}"


def _capture_path(invocation):
    return _capture_directory(invocation) + "/invocation.json"


@contextmanager
def _lease(run, invocation):
    """Keep the invocation live while its launcher or worker holds the lease."""
    path = local(run, _capture_directory(invocation) + "/worker.lock")
    with path.open("r+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused(f"Invocation {invocation['id']} is still active. Wait for it to stop.")
        yield lock.fileno()


@dataclass(frozen=True)
class Dispatch:
    """A reserved invocation with the run as it stood at reservation."""
    _run: Path
    _facts: RunFacts
    _progress: Progress
    _evidence: EvidenceSummary
    _invocation: dict

    @property
    def id(self):
        return self._invocation["id"]

    @property
    def directory(self):
        return local(self._run, _capture_directory(self._invocation))

    @property
    def generation(self):
        return self._invocation["context"]["coordinator_generation"]

    def lease(self):
        """Hold the worker lease. A worker that inherits the descriptor keeps it held."""
        return _lease(self._run, self._invocation)

    def _prompt(self, instructions, assignment, brief):
        run, facts, evidence = self._run, self._facts, self._evidence
        role_name, current = self._invocation["role"], self._progress.assignment
        dispatch_id = self.id
        report = self.directory / "report.json"
        context = (
            f"Target checkout: {facts.checkout_root}\nFactory checkout: {FACTORY_ROOT}\n"
            f"Pinned Factory revision: {facts.framework_revision}\n"
            f"Factory role: {role_name}\n"
            f"Run and evidence: {run / 'run.json'}\n"
            f"Original agreement: {run / facts.original_assignment['path']}\n"
            f"Current execution brief: {run / current['path']}\n"
            f"Current invocation ID: {dispatch_id}\n"
            f"Assigned report path: {report}\n"
            "Write your single JSON report at that exact path before ending this turn. "
            "The report is a claim. Keep your final chat response to a short status. "
            "Leave the Factory run state untouched.\n"
            "Read the original agreement and reconcile its authoritative references before acting. "
            "Follow the current assignment and any focused task within that agreement.\n"
        ).encode()
        if role_name == "verifier":
            checks = {name: evidence.latest_checks.get(name) for name in facts.required_check_ids}
            captured = [item for item in checks.values() if item]
            citations = {"required_check_ids": list(checks), "evidence_ids": [item["id"] for item in captured]}
            results = {name: item and item["id"] for name, item in checks.items()}
            outputs = {item["id"]: [str(run / path) for path in item["output_paths"]] for item in captured}
            context += (
                f"Current review ID: {dispatch_id}\n"
                f"Assignment {current['id']}, attempt {current['attempt']}\n"
                f"Accepted input fingerprint: {self._progress.accepted_input_fingerprint}\n"
                "Copy these two arrays into the matching fields of report.json. "
                "The first lists configured check IDs. The second lists the latest captured execution IDs.\n"
                f"Report check citations: {json.dumps(citations)}\n"
                f"Current required check results: {json.dumps(results)}\n"
                f"Check capture paths: {json.dumps(outputs)}\n"
            ).encode()
            context += (b"Follow the recheck scenario procedure.\n" if self._invocation["resume_session"]
                        else b"Follow the initial independent review procedure.\n")
            if evidence.last_review_path:
                context += (f"Prior Verifier findings: {run / evidence.last_review_path}\n"
                            "On an initial review, consult earlier findings after deriving scenarios.\n").encode()
        elif role_name == "builder":
            context += (
                f"Assignment {current['id']}, attempt {current['attempt']}\n"
                "Inspect Git HEAD, status and relevant changes in this checkout before editing. "
                "Preserve work integrated since your last turn.\n"
            ).encode()
            if evidence.last_review_path:
                context += f"Prior Verifier findings: {run / evidence.last_review_path}\n".encode()
            if self._progress.phase == "verifying":
                context += b"Preserve the pinned candidate. Use this invocation for investigation.\n"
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
        runtime = requested["runtime"]
        resumed = invocation["resume_session"]
        worker_session = (resumed or str(uuid.uuid4())) if runtime == "claude-code" else resumed
        context = codex.coordinator_context()
        originator = context.pop("originator", None)
        identity = {**invocation["context"]["identity"], **context, "dispatch_id": invocation["id"],
                    "capture_id": invocation["id"], "worker_role": role, "resumed": bool(resumed)}
        if runtime == "claude-code":
            identity["claude_session_id"] = worker_session
        record = {**identity, "requested": requested, "launch_context": invocation["context"],
                  "resume_session": resumed, "started_at": now(), "finished_at": None, "exit_status": None,
                  "stdout": "stdout.jsonl", "stderr": "stderr.log", "prompt": "prompt.md",
                  "events": "events.jsonl"}
        if invocation["fallback_from"]:
            record["fallback_from"] = invocation["fallback_from"]
        prompt = self._prompt(instructions, assignment, brief)
        if role in REVIEW_ROLES:
            candidate = self._progress.candidate
            commit = candidate["commit"] if candidate else None
            review = directory / "review.diff"
            atomic(review, _review_diff(project, self._facts.starting_commit, commit))
            heading = f"Pinned candidate: {commit}\n" if commit else ""
            prompt = f"{heading}Git changes captured at dispatch: {review}\n\n".encode() + prompt
        atomic(directory / "prompt.md", prompt)
        atomic(directory / "invocation.json", json.dumps(record, indent=2).encode() + b"\n")

        env = _worker_environment(runtime)
        command = (claude.command(requested, worker_session, bool(resumed)) if runtime == "claude-code"
                   else codex.command(requested, resumed))
        plugin = tracing.tracing_plugin(project, run)
        trace_env = None
        if plugin == "langsmith":
            try:
                options, trace_env, env, trace_record, trace_identity = tracing.prepare_langsmith(
                    project, directory, record, env, originator)
                command.extend(options)
                identity.update(trace_identity)
                record.update(trace_record, **trace_identity)
            except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired, Refused) as error:
                print(f"LangSmith tracing unavailable for this dispatch: {error}", file=sys.stderr)
                plugin = None

        started = time.monotonic()
        with (directory / "events.jsonl").open("x", encoding="utf-8") as events:
            _write_event(events, identity, "worker_dispatched", record["started_at"], launcher_cwd=str(Path.cwd()))
            if plugin:
                tracing.notify_worker(project, plugin, directory, record, "worker_dispatched", trace_env)
            with (directory / "stdout.jsonl").open("xb") as out, (directory / "stderr.log").open("xb") as err:
                try:
                    if runtime == "claude-code":
                        description = f"{role} Claude Code with model {requested['model']} and effort {requested['effort']}"
                        claude.prepare(project, env, description)
                    with startup():
                        process = subprocess.Popen(command, cwd=project, env=env, stdin=subprocess.PIPE,
                                                   stdout=out, stderr=err, pass_fds=worker_fds)
                    with process:
                        process.communicate(prompt)
                    record["exit_status"] = process.returncode
                except (OSError, Refused, subprocess.TimeoutExpired, ValueError) as error:
                    record["launch_error"] = str(error)
                except KeyboardInterrupt:
                    record["interrupted"] = True
                    # Popen's context does not wait to completion on KeyboardInterrupt.
                    if "process" in locals():
                        process.kill()
                        process.wait()
            if role in REVIEW_ROLES:
                try:
                    revalidate_return()
                except (OSError, ValueError, TypeError, KeyError, Refused) as error:
                    record["review_problem"] = str(error) or "Review revalidation was incomplete."
            record.update(finished_at=now(), duration_ms=round((time.monotonic() - started) * 1000))
            stdout, stderr = ((directory / name).read_bytes() for name in ("stdout.jsonl", "stderr.log"))
            record.update(_runtime_outcome(record, stdout, stderr))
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
        if role in REVIEW_ROLES:
            names.append("review.diff")
        record["capture_outputs"] = [_artifact(run, directory / name) for name in names]
        atomic(directory / "invocation.json", json.dumps(record, indent=2).encode() + b"\n")
        return record, plugin, trace_env


def _review_diff(project, starting_commit, candidate_commit):
    require(isinstance(starting_commit, str) and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", starting_commit),
            "Invalid starting commit for the review diff.")
    diff = ("--no-optional-locks", "-c", "core.fsmonitor=false", "diff", "--no-ext-diff", "--no-textconv",
            "--no-color", "--submodule=short", "--ignore-submodules=none")
    if candidate_commit is not None:
        heading = f"Committed changes from run start {starting_commit} to pinned candidate {candidate_commit}\n\n"
        committed = git(project, *diff, starting_commit, candidate_commit, "--").stdout
        return heading.encode() + committed
    head = git(project, "rev-parse", "--verify", "HEAD").stdout.decode().strip()
    committed = git(project, *diff, starting_commit, head, "--").stdout
    working_tree = git(project, *diff, head, "--").stdout
    return (f"Committed changes from run start {starting_commit} to dispatch HEAD {head}\n\n".encode()
            + committed + b"\nTracked working-tree changes relative to dispatch HEAD\n\n" + working_tree)


def _worker_environment(runtime):
    env = os.environ.copy()
    for key in (*RUNTIME_IDENTITY_ENV, FEEDBACK_CHAT_ENV):
        env.pop(key, None)
    if runtime == "claude-code":
        for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                    "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK",
                    "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY"):
            env.pop(key, None)
        env["TRACE_TO_LANGSMITH"] = "false"
    return env


def _unique_fields(pairs):
    fields = dict(pairs)
    require(len(fields) == len(pairs), "Duplicate runtime stream field.")
    return fields


def _runtime_outcome(record, stdout, stderr):
    runtime = RUNTIMES[record["requested"]["runtime"]]
    try:
        events = [json.loads(line, object_pairs_hook=_unique_fields)
                  for line in stdout.splitlines() if line.strip()]
        if not all(isinstance(event, dict) for event in events):
            events = None
    except (ValueError, Refused):
        events = None
    return runtime.outcome(record, events, stderr)


def _artifact(run, path):
    relative = str(path.relative_to(run))
    path = local(run, relative)
    require(path.is_file(), f"Missing or invalid invocation file: {relative}")
    return {"path": relative, "sha256": digest(path.read_bytes())}


def _write_event(stream, identity, kind, timestamp, **details):
    stream.write(json.dumps({"event": kind, "timestamp": timestamp, **identity, **details}) + "\n")
    stream.flush()
    os.fsync(stream.fileno())


def _read_terminal(run, invocation):
    """Validate a finished invocation against its reservation and original capture."""
    relative = _capture_path(invocation)
    raw = local(run, relative).read_bytes()
    record = json.loads(raw, object_pairs_hook=_unique_fields)
    expected = {**invocation["context"]["identity"], "dispatch_id": invocation["id"],
                "capture_id": invocation["id"], "worker_role": invocation["role"],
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
    if invocation["role"] in REVIEW_ROLES:
        names.append("review.diff")
    artifacts = record["capture_outputs"]
    require([item["path"] for item in artifacts] == [directory + "/" + name for name in names],
            "Terminal capture has unexpected output paths.")
    outputs = dict(zip(names, (read_intact(run, item) for item in artifacts)))
    require(all(data is not None for data in outputs.values()), "Capture output altered or missing.")
    first, last = map(json.loads, outputs["events.jsonl"].splitlines())
    identity = (*invocation["context"]["identity"], "dispatch_id", "capture_id", "worker_role", "resumed",
                "claude_session_id", "coordinator_chat_id", "coordinator_turn_id")
    require(first["event"] == "worker_dispatched" and last["event"] == "worker_outcome"
            and all(event.get(key) == record.get(key) for event in (first, last) for key in identity)
            and first.get("timestamp") == record["started_at"]
            and last.get("invocation_record") == relative and last.get("timestamp") == record["finished_at"]
            and all(last.get(key) == record.get(key) for key in
                    ("exit_status", "duration_ms", "launch_error", "interrupted", "review_problem")),
            "Capture lifecycle disagrees with its terminal record.")
    observed = _runtime_outcome(record, outputs["stdout.jsonl"], outputs["stderr.log"])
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
    if record["mismatches"]:
        return "Worker reported a settings mismatch: " + ", ".join(record["mismatches"])
    if record.get("review_problem"):
        return record["review_problem"]
    if not record["runtime_success"]:
        return "Expected one successful terminal turn from the addressed worker."
    return record.get("report_problem")
