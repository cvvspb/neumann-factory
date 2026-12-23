"""Keep one worker turn's own folder: the opening it gets, how it ran and what it left behind.

This module knows nothing about the run beyond the turn's reservation. The files repeat the
reservation, so that a later reader can match them to it. Sessions decides what the outcome means.
"""
from dataclasses import asdict
import json
import os
from pathlib import Path
import time

from .agents import Turn, current_chat, read_turn
from .common import (PROBLEMS, WORKER_RUN_ENV, Refused, atomic, digest, hold_lock, is_held, local, now, read_intact,
                     require)
from .role import ROLE_FIELDS, find_setting_mismatches

PROMPT, REVIEW_DIFF = "prompt.md", "review.diff"     # The opening. Only a Verifier gets a diff.
# What the last event repeats from the record.
OUTCOME_FIELDS = ("exit_status", "duration_ms", "launch_error", "interrupted")


class Capture:
    """The folder of one reserved turn. Paths that the run records are relative to the run's directory."""

    def __init__(self, run: Path, reservation: dict):
        self.id = reservation["id"]
        self._run, self._reservation = run, reservation
        self._folder = f"artifacts/{reservation['role']}-{self.id}"
        self.record_path = self._folder + "/invocation.json"
        self.report_path = self._folder + "/report.json"
        self._outputs = [PROMPT, "events.jsonl", "stdout.jsonl", "stderr.log"]
        if reservation["role"] == "verifier":
            self._outputs.append(REVIEW_DIFF)

    @property
    def directory(self):
        return local(self._run, self._folder)

    @property
    def _lock(self):
        return local(self._run, self._folder + "/worker.lock")

    def write_opening(self, prompt, review_diff=None):
        """Create the folder with everything the worker gets. Return each file's path and hash.

        The reservation keeps them as its `opening`.
        """
        directory, files = self.directory, {PROMPT: prompt}
        if review_diff is not None:
            files[REVIEW_DIFF] = review_diff
        directory.parent.mkdir(exist_ok=True)
        directory.mkdir()
        self._lock.touch(exist_ok=False)
        for name, data in files.items():
            atomic(directory / name, data)
        return [{"path": f"{self._folder}/{name}", "sha256": digest(data)} for name, data in files.items()]

    def hold(self):
        """Hold the turn's lock. A worker that inherits the descriptor keeps it held."""
        return hold_lock(self._lock, f"Invocation {self.id} is still running.")

    def still_runs(self):
        return is_held(self._lock)

    def run(self, locks):
        """Start the CLI with the reserved opening, wait for it and save its output and outcome. Return the record.

        The worker inherits the `locks`, which stay held if it outlives this process.
        """
        directory, reserved, identity = self.directory, self._reserved_fields(), self._identity()
        requested = reserved["requested"]
        turn = Turn(requested, Path(identity["project_root"]), reserved["resume_session"])
        turn.env[WORKER_RUN_ENV] = identity["run_id"]
        if thread := current_chat().thread_id:
            identity["coordinator_chat_id"] = thread
        if requested["runtime"] == "claude-code":
            identity["claude_session_id"] = turn.session_id     # Known before the launch, unlike a Codex session.
        record = {**identity, **reserved, "started_at": now(), "finished_at": None, "exit_status": None,
                  "stdout": "stdout.jsonl", "stderr": "stderr.log", "prompt": PROMPT, "events": "events.jsonl"}
        self._save(record)

        started, report = time.monotonic(), directory / "report.json"
        with (directory / "events.jsonl").open("x", encoding="utf-8") as events:
            _write_event(events, identity, "worker_dispatched", record["started_at"], launcher_cwd=str(Path.cwd()))
            with (directory / "stdout.jsonl").open("xb") as out, (directory / "stderr.log").open("xb") as err:
                try:
                    turn.sign_in()
                    # The sign-in takes time, so look at the folder after it, right before the process starts.
                    prompt = self._read_prompt()
                    require(not os.path.lexists(report), "The assigned report path already exists before worker startup.")
                    record["exit_status"] = turn.run(prompt, out, err, pass_fds=locks)
                except (Refused, OSError) as error:
                    record["launch_error"] = str(error)
                except KeyboardInterrupt:
                    record["interrupted"] = True
            record.update(finished_at=now(), duration_ms=round((time.monotonic() - started) * 1000))
            if os.path.lexists(report):
                try:
                    record["report"], _ = self._hash("report.json")
                except (OSError, Refused) as error:
                    record["report_problem"] = str(error)
            _write_event(events, identity, "worker_outcome", record["finished_at"], invocation_record=self.record_path,
                         **{key: record[key] for key in OUTCOME_FIELDS if key in record})

        captured = {name: self._hash(name) for name in self._outputs}
        record["capture_outputs"] = [artifact for artifact, _ in captured.values()]
        # This is the only reading of the output, so it uses the bytes that were hashed.
        _, stdout = captured["stdout.jsonl"]
        record.update(asdict(read_turn(requested, turn.session_id, record["exit_status"], stdout)))
        record["mismatches"] = find_setting_mismatches(requested, record["observed"])
        self._save(record)
        return record

    def read_outcome(self):
        """Return the record of a finished turn with its path and hash.

        Raises one of PROBLEMS unless the record matches the reservation and every captured file is intact.
        """
        raw = local(self._run, self.record_path).read_bytes()
        record = json.loads(raw, object_pairs_hook=_unique_fields)
        status = record.get("exit_status")
        require(all(record.get(key) == value for key, value in self._reserved_fields().items())
                and isinstance(record.get("finished_at"), str) and record["finished_at"]
                and (type(status) is int or (status is None and (record.get("launch_error") or record.get("interrupted")))),
                "No trustworthy terminal outcome for this reservation.")
        observed, mismatches = record.get("observed"), record.get("mismatches")
        require(isinstance(record.get("session_id"), str)
                and all(type(record.get(key)) is bool for key in ("continuable", "runtime_success"))
                and isinstance(observed, dict) and all(isinstance(observed.get(field), str) for field in ROLE_FIELDS)
                and isinstance(mismatches, list) and all(isinstance(text, str) for text in mismatches),
                "The terminal record has a missing or invalid field.")
        artifacts = record["capture_outputs"]
        require([item["path"] for item in artifacts] == [f"{self._folder}/{name}" for name in self._outputs],
                "Terminal capture has unexpected output paths.")
        outputs = dict(zip(self._outputs, (read_intact(self._run, item) for item in artifacts)))
        require(all(data is not None for data in outputs.values()), "Capture output altered or missing.")
        first, last = map(json.loads, outputs["events.jsonl"].splitlines())
        identity = (*self._identity(), "claude_session_id", "coordinator_chat_id")
        require(first["event"] == "worker_dispatched" and last["event"] == "worker_outcome"
                and all(event.get(key) == record.get(key) for event in (first, last) for key in identity)
                and first.get("timestamp") == record["started_at"]
                and last.get("invocation_record") == self.record_path and last.get("timestamp") == record["finished_at"]
                and all(last.get(key) == record.get(key) for key in OUTCOME_FIELDS),
                "Capture lifecycle disagrees with its terminal record.")
        return record, {"path": self.record_path, "sha256": digest(raw)}

    def find_opening_problem(self, record):
        """Say if the opening was not the reserved one when the turn ended, or return None."""
        return _describe_changed_opening([item for item in self._reservation["opening"]
                                          if item not in record["capture_outputs"]])

    def require_report(self, record):
        """Refuse a report that is missing, altered since the turn or, from a Verifier, unusable.

        The Coordinator reads a Builder report as written.
        """
        report = record.get("report")
        require(report and report["path"] == self.report_path, "Worker did not write its assigned report.json.")
        data = read_intact(self._run, report)
        require(data is not None, "Worker report altered or missing after terminal capture.")
        if self._reservation["role"] == "verifier":
            _validate_verifier_report(data)

    def describe(self, settled):
        """Return the turn's assignment, times, observed settings and raw output, for a reader of the finished run.

        `settled` is the path and hash that the run recorded, if any. Refuses a capture that was altered
        since. If the worker left no trustworthy outcome, this returns what its launcher saved, with
        None for what is unknown.
        """
        try:
            record, artifact = self.read_outcome()
            require(not settled or artifact == settled, "Its record differs from the settled one.")
        except PROBLEMS as error:
            require(not settled, f"The capture of invocation {self.id} is altered or missing. {error}")
            record = self._read_launch()
        try:
            stdout = local(self._run, self._folder + "/stdout.jsonl").read_bytes()
        except (OSError, Refused) as error:
            require(not settled, f"The output of invocation {self.id} cannot be read. {error}")
            stdout = b""
        identity, observed, resumed = self._identity(), record.get("observed"), self._reservation["resume_session"]
        return {**{key: identity[key] for key in ("assignment_id", "attempt", "resumed")},
                **{key: record.get(key) for key in ("started_at", "finished_at", "duration_ms")},
                "observed": observed if isinstance(observed, dict) else {}, "stdout": stdout,
                "session_id": record.get("claude_session_id") or resumed}

    def _read_prompt(self):
        """Return the reserved prompt. Refuse if any file of the opening differs from the reservation."""
        opening = [(item, read_intact(self._run, item)) for item in self._reservation["opening"]]
        problem = _describe_changed_opening([item for item, data in opening if data is None])
        require(not problem, problem)
        return next(data for item, data in opening if item["path"] == f"{self._folder}/{PROMPT}")

    def _identity(self):
        """Return what the record and both events repeat from the reservation."""
        reserved = self._reservation
        return {**reserved["context"]["identity"], "dispatch_id": self.id, "worker_role": reserved["role"],
                "resumed": bool(reserved["resume_session"])}

    def _reserved_fields(self):
        """Return everything that the record repeats from the reservation."""
        reserved = self._reservation
        return {**self._identity(), "requested": reserved["requested"], "launch_context": reserved["context"],
                "resume_session": reserved["resume_session"]}

    def _save(self, record):
        atomic(local(self._run, self.record_path), json.dumps(record, indent=2).encode() + b"\n")

    def _hash(self, name):
        """Return the path and hash to record for a file, with the bytes that were hashed."""
        relative = f"{self._folder}/{name}"
        path = local(self._run, relative)
        require(path.is_file(), f"Missing or invalid invocation file: {relative}")
        data = path.read_bytes()
        return {"path": relative, "sha256": digest(data)}, data

    def _read_launch(self):
        """Read what the launcher saved before the worker started, if it got that far."""
        try:
            record = json.loads(local(self._run, self.record_path).read_bytes())
        except (OSError, ValueError, Refused):
            return {}
        return record if isinstance(record, dict) and record.get("dispatch_id") == self.id else {}


def find_turn_problem(record):
    """Say why a finished turn did not succeed by itself, or return None."""
    if record.get("launch_error"):
        return record["launch_error"]
    if record.get("interrupted"):
        return "Worker execution was interrupted."
    if record["exit_status"] != 0:
        return (f"Worker returned exit status {record['exit_status']}."
                + (" The next dispatch starts a fresh conversation." if record["resumed"] else ""))
    if not record["runtime_success"]:
        return "Expected one successful terminal turn from the addressed worker."
    return record.get("report_problem")


def _describe_changed_opening(changed):
    names = ", ".join(Path(item["path"]).name for item in changed)
    return f"The worker's opening changed after it was reserved: {names}." if changed else None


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


def _unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        require(key not in fields, "Duplicate JSON field: " + key)
        fields[key] = value
    return fields


def _write_event(stream, identity, kind, timestamp, **details):
    stream.write(json.dumps({"event": kind, "timestamp": timestamp, **identity, **details}) + "\n")
    stream.flush()
    os.fsync(stream.fileno())
