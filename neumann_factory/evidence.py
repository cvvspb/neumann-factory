"""Capture checks, record claims and decide what can count towards completion."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import uuid

from .common import (Refused, digest, hold_lock, intact, is_held, local, now, read_intact, require,
                     require_record, session_identity, stop_group)
from .project import effective_check, read_candidate, require_check_directory

OUTPUT_NAMES = ("stdout", "stderr")
PROBLEMS = (OSError, ValueError, KeyError, TypeError, AttributeError, Refused)


@dataclass(frozen=True)
class ReturnOutcome:
    """Either the registered report or the reason the return cannot count."""
    report_id: str | None = None
    problem: str | None = None


@dataclass(frozen=True)
class EvidenceSummary:
    """What other modules and outside readers can know about the evidence."""
    unfinished: tuple       # checks without a recorded end, and if they still run
    outstanding: tuple      # required check IDs that cannot support completion
    current_checks: dict    # current result of each required check, or that it is missing
    review_context: dict    # what a review of the current candidate covers
    review_report: str | None
    last_review_path: str | None
    reports: tuple          # registered claims with their invocation and artifact
    relied_on: tuple        # files behind the current review and required results
    lines: tuple            # handoff lines


def _all_outputs_recorded(record):
    return len(record["outputs"]) == len(OUTPUT_NAMES)


def _valid_check_observation(observation):
    """Validate the recorded checkout that was observed before starting a check."""
    return (isinstance(observation, dict)
            and isinstance(observation.get("commit"), str)
            and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", observation["commit"]) is not None
            and isinstance(observation.get("status"), str)
            and isinstance(observation.get("dirty_fingerprint"), str)
            and re.fullmatch(r"[0-9a-f]{64}", observation["dirty_fingerprint"]) is not None)


def _valid_check_status(check):
    """Recognize only status combinations that check recording can produce."""
    if not {"finished_at", "exit_status"} <= check.keys():
        return False
    outcome, finished, status = (check[field] for field in ("outcome", "finished_at", "exit_status"))
    if type(check["eligible"]) is not bool or (check["eligible"] and outcome != "passed"):
        return False
    if outcome == "running":
        return finished is None and status is None
    if not isinstance(finished, str) or not finished.strip():
        return False
    if outcome == "passed":
        return type(status) is int and status == 0
    if outcome == "failed":
        return type(status) is int and status != 0
    if outcome == "timeout":
        return type(status) is int
    if outcome == "unavailable":
        return status is None
    return outcome in ("interrupted", "capture_failed") and (status is None or type(status) is int)


class Evidence:
    """One run's checks, reports and review state. Run persists them under its lock.

    `pending` names the review in progress. `report` names the one that can
    support completion. Starting a review withdraws the previous report.
    """

    def __init__(self, directory: Path, record: dict, facts):
        self._directory = directory
        self._facts = facts
        self._checks = record["checks"]
        self._reports = record["reports"]
        self._review = record["review"]

    @classmethod
    def load(cls, directory, record, facts):
        """Validate a saved section, or start an empty one from None."""
        if record is None:
            record = {"checks": [], "reports": [], "review": {"pending": None, "report": None}}
        require_record(isinstance(record, dict), directory, "evidence")
        for field, keys in (("reports", ("id", "kind", "path", "sha256", "invocation_id", "assignment_id",
                                         "attempt", "review_context", "capture")),
                            ("checks", ("id", "check_id", "outcome", "eligible"))):
            rows = record.get(field)
            require_record(isinstance(rows, list) and all(isinstance(item, dict) and item.keys() >= set(keys)
                                                          for item in rows), directory, field)
        for check in record["checks"]:
            require_record(_valid_check_status(check), directory, f"checks: invalid saved status for {check['id']}")
            require_record(_valid_check_observation(check.get("before")), directory,
                           f"checks: invalid saved before observation for {check['id']}")
        review = record.get("review")
        reviews = [item["id"] for item in record["reports"] if item["kind"] == "verifier"]
        require_record(isinstance(review, dict) and review.keys() == {"pending", "report"}
                       and (review["pending"] is None or isinstance(review["pending"], str) and not review["report"])
                       and (review["report"] is None or review["report"] in reviews), directory, "review")
        return cls(directory, record, facts)

    def to_record(self):
        return {"checks": self._checks, "reports": self._reports, "review": self._review}

    def run_check(self, check_id, progress, checkout, fingerprint, save, read_fingerprint):
        """Persist the running check, PID and final evidence through Run's save callback."""
        root, run = Path(self._facts.checkout_root), self._directory
        definition = _definition(progress, check_id)
        require(definition is not None, "Unknown configured check: " + check_id)
        identity = "check-" + uuid.uuid4().hex[:12]
        paths = [f"checks/{identity}/{name}" for name in OUTPUT_NAMES]
        record = {"id": identity, "check_id": check_id, "command": definition["argv"],
                  "cwd": definition["cwd"], "timeout_seconds": definition["timeout_seconds"],
                  "started_at": now(), "finished_at": None, "outcome": "running", "exit_status": None,
                  "before": checkout, "after": None, "eligible": False, "pid": None,
                  "accepted_input_fingerprint": fingerprint,
                  "assignment_id": progress.assignment["id"], "attempt": progress.assignment["attempt"],
                  "required_check_ids": list(progress.required_check_ids), "output_paths": paths, "outputs": []}
        self._checks.append(record)
        self._review["report"] = None
        save("check-running", identity + ": " + check_id)
        _run_command(root, run, record, definition, save)
        _record_result(root, run, record, definition, read_fingerprint)
        save("check-finished", identity + ": " + record["outcome"])
        return {"id": identity, "check_id": check_id, "outcome": record["outcome"], "eligible": record["eligible"],
                "outputs": record["outputs"], "exit_code": 0 if record["eligible"] else 1}

    def interrupt_stopped(self) -> list[str]:
        """Record checks that lost their command as interrupted. Refuse while one still runs."""
        stopped = []
        for check in self._checks:
            if check["outcome"] == "running":
                require(not self._still_runs(check),
                        f"Check {check['check_id']} is still running as process group {check['pid']} after its "
                        "command was interrupted.", "Wait for it or stop it.")
                stopped.append(check["id"])
                outputs = []
                for path in check["output_paths"]:
                    try:
                        data = local(self._directory, path).read_bytes()
                    except (OSError, Refused) as error:
                        check["error"] = str(error)
                    else:
                        outputs.append({"path": path, "sha256": digest(data)})
                check.update(outcome="interrupted", finished_at=now(), exit_status=None,
                             eligible=False, outputs=outputs)
        return stopped

    def invalidate(self, reason):
        """Withdraw approval and mark checks superseded without erasing their results."""
        for check in self._checks:
            check["eligible"] = False
            check.setdefault("invalidated_reason", reason)
        self._review["report"] = None

    def begin_review(self, invocation_id):
        """Withdraw the current report while a new review is in progress."""
        self._review.update(pending=invocation_id, report=None)

    def end_review(self, invocation_id):
        """Close a review that produced no usable report. Other invocations have no effect."""
        if self._review["pending"] == invocation_id:
            self._review["pending"] = None

    def accept_return(self, producer):
        """Register a worker's report by path and hash, or say why it cannot count."""
        try:
            require(not producer.problem, producer.problem)
            _validate_return(producer)
        except PROBLEMS as error:
            self.end_review(producer.invocation_id)
            return ReturnOutcome(problem=str(error))
        identity = f"{producer.role}-{producer.invocation_id}"
        self._reports.append({
            **producer.report, "id": identity, "kind": producer.role, "at": now(),
            "classification": "agent report; not a tool-captured check",
            "invocation_id": producer.invocation_id, "assignment_id": producer.assignment_id,
            "attempt": producer.attempt, "review_context": producer.review_context,
            "capture": list(producer.capture),
        })
        if producer.role == "verifier":
            self._review.update(pending=None, report=identity)
        return ReturnOutcome(report_id=identity)

    def altered_outputs(self) -> list[str]:
        """Name every altered output among the current results, passed or not."""
        return [problem for check in self._current_checks().values() for problem in self._output_problems(check)]

    def withdraw_altered_checks(self) -> list[str]:
        """Withdraw current results with altered outputs, so that integration runs the checks again."""
        withdrawn = []
        for check in self._current_checks().values():
            problems = self._output_problems(check)
            if problems:
                check.update(eligible=False, invalidated_reason=" ".join(problems))
                self._review["report"] = None
                withdrawn.append(check["id"])
        return withdrawn

    def report_problems(self) -> list[str]:
        """Say whether the current review was altered."""
        report = self._current_report()
        return (["Verifier report altered or missing: " + report["path"]]
                if report and not intact(self._directory, report) else [])

    def completion_problems(self, progress) -> list[str]:
        """Explain why the current review cannot complete the run. Empty means it can."""
        try:
            self._validate_completion(progress)
        except PROBLEMS as error:
            return [str(error)]
        return []

    def producers(self) -> dict:
        """Map each report to the invocation and role it names as its producer."""
        return {item["id"]: (item["invocation_id"], item["kind"]) for item in self._reports}

    def summary(self, progress) -> EvidenceSummary:
        latest = self._current_checks()
        reviews = [item for item in self._reports if item["kind"] == "verifier"]
        report = self._current_report()
        relied_on = [output for name in progress.required_check_ids if name in latest
                     for output in latest[name]["outputs"]]
        if report:
            relied_on += [{key: report[key] for key in ("path", "sha256")}, *report["capture"]]
        return EvidenceSummary(
            unfinished=tuple({**{key: item.get(key) for key in ("id", "check_id", "pid", "started_at", "output_paths")},
                              "running": self._still_runs(item)} for item in self._checks if item["outcome"] == "running"),
            outstanding=tuple(self._outstanding(progress)),
            current_checks={name: self._describe_result(latest.get(name)) for name in progress.required_check_ids},
            review_context=self._review_context(progress),
            review_report=self._review["report"],
            last_review_path=reviews[-1]["path"] if reviews else None,
            reports=tuple({key: item[key] for key in ("id", "kind", "path", "sha256", "invocation_id")}
                          for item in self._reports),
            relied_on=tuple(relied_on), lines=tuple(self._describe(progress)))

    @staticmethod
    def _describe_result(check):
        if check is None:
            return {"outcome": "missing", "eligible": False, "output_paths": []}
        described = {key: check[key] for key in ("id", "outcome", "eligible")}
        described["output_paths"] = check.get("output_paths", [])
        if check.get("ineligible_reason"):
            described["ineligible_reason"] = check["ineligible_reason"]
        return described

    def _output_problems(self, check):
        return ["Check output altered or missing: " + output["path"]
                for output in check["outputs"] if not intact(self._directory, output)]

    def _still_runs(self, check):
        return is_held(local(self._directory, _lock_path(check["id"]))) or _group_lives(check.get("pid"), check.get("process_started"))

    def _current_checks(self):
        """Return the latest result of each check, leaving out results that a repair or alteration withdrew."""
        latest = {check["check_id"]: check for check in self._checks}
        return {name: check for name, check in latest.items() if "invalidated_reason" not in check}

    def _review_context(self, progress):
        """Identify the integration and check results that a review covers."""
        return {"candidate": progress.candidate, "integration": progress.integration,
                "accepted_input_fingerprint": progress.accepted_input_fingerprint,
                "checks": {name: check["id"] for name, check in self._current_checks().items()}}

    def _current_report(self):
        return next((item for item in self._reports if item["id"] == self._review["report"]), None)

    def _covers_attempt(self, report, progress):
        return (report["assignment_id"], report["attempt"]) == (progress.assignment["id"],
                                                                progress.assignment["attempt"])

    def _capture_intact(self, report):
        """Require every file that the producer's own capture record lists."""
        if not report["capture"]:
            return False
        manifest, *outputs = report["capture"]
        path = f"artifacts/{report['kind']}-{report['invocation_id']}/invocation.json"
        data = read_intact(self._directory, manifest) if manifest["path"] == path else None
        return (data is not None and bool(outputs) and json.loads(data).get("capture_outputs") == outputs
                and all(intact(self._directory, item) for item in outputs))

    def _matches_candidate(self, record, progress):
        definition = _definition(progress, record["check_id"])
        return (definition is not None and progress.candidate is not None and not progress.candidate["status"]
                and record["before"] == progress.candidate == record["after"]
                and record["accepted_input_fingerprint"] == progress.accepted_input_fingerprint
                and self._covers_attempt(record, progress)
                and sorted(record["required_check_ids"]) == list(progress.required_check_ids)
                and record["command"] == definition["argv"] and record["cwd"] == definition["cwd"]
                and record["timeout_seconds"] == definition["timeout_seconds"])

    def _validate_required_result(self, record, progress):
        require(record["outcome"] == "passed" and record["exit_status"] == 0 and record["eligible"],
                "Required evidence is failed, unfinished or ineligible: " + record["id"])
        require(self._matches_candidate(record, progress), "Required evidence is stale: " + record["id"])
        require(_all_outputs_recorded(record) and all(intact(self._directory, x) for x in record["outputs"]),
                "Check output hash mismatch: " + record["id"])

    def _outstanding(self, progress):
        """List configured checks whose latest result cannot support completion."""
        latest = self._current_checks()
        outstanding = []
        for check_id in sorted(progress.required_check_ids):
            try:
                require(check_id in latest, "Missing required check: " + check_id)
                self._validate_required_result(latest[check_id], progress)
            except Refused:
                outstanding.append(check_id)
        return outstanding

    def _validate_completion(self, progress):
        """Require a valid pass citing the latest required results."""
        pending = self._review["pending"]
        require(not pending, f"Verifier invocation {pending} is awaiting reconciliation.")
        metadata = self._current_report()
        require(metadata, "Missing current Verifier report.")
        require(self._covers_attempt(metadata, progress), "Report belongs to a previous assignment or attempt.")
        require(metadata["review_context"] == self._review_context(progress),
                "Verifier report does not match the current integrated candidate, inputs and checks.")
        require(self._capture_intact(metadata), f"Worker capture was altered, removed or left incomplete for {metadata['id']}.")
        data = read_intact(self._directory, metadata)
        require(data is not None, "Verifier report hash mismatch.")
        report = json.loads(data, object_pairs_hook=_unique_report_fields)
        _validate_verifier_report(report)
        require(report["verdict"] == "pass", "Verifier is " + report["verdict"] + ", not pass.")
        require(not any(o["blocking"] for o in report["omissions"]), "Verifier lists an acceptance-blocking omission.")
        latest = self._current_checks()
        missing = [name for name in progress.required_check_ids if name not in latest]
        require(not missing, "Missing required checks: " + ", ".join(missing))
        for name in progress.required_check_ids:
            self._validate_required_result(latest[name], progress)

    def _describe(self, progress):
        """Render check outcomes and separate agent claims for the recovery handoff."""
        rows = []
        for check in self._checks:
            rows.append(f'- {check["id"]}: {check["check_id"]} {check["outcome"]}; eligible={check["eligible"]}; '
                        f'candidate={check["before"]["commit"]}; outputs=' +
                        ", ".join(check.get("output_paths", []))
                        + (f'; process group={check["pid"]}' if check.get("pid") else ""))
        latest = self._current_checks()
        rows += ["- " + name + ": missing" for name in progress.required_check_ids if name not in latest]
        rows += ["", "## Reports / claims", ""]
        rows += [f'- {r["kind"]}: {r["path"]} (sha256 {r["sha256"]})' for r in self._reports]
        return rows


def _definition(progress, check_id):
    return next((effective_check(check) for check in progress.config["checks"] if check["id"] == check_id), None)


def _lock_path(identity):
    """The check's process holds this lock, so a later command can tell if it still runs."""
    return f"checks/{identity}/running.lock"


def _run_command(root, run, record, definition, save):
    process = None
    try:
        outpath, errpath = [local(run, p) for p in record["output_paths"]]
        outpath.parent.mkdir(parents=True, exist_ok=True)
        with (outpath.open("xb") as out, errpath.open("xb") as err,
              hold_lock(local(run, _lock_path(record["id"])), "The check is already running.") as lock):
            process = subprocess.Popen(definition["argv"], cwd=require_check_directory(root, definition),
                                       stdout=out, stderr=err, start_new_session=True, pass_fds=(lock,))
            record.update(pid=process.pid, process_started=_start_time(process.pid))
            save("check-started", record["id"] + ": process " + str(process.pid))
            try:
                code = process.wait(timeout=definition["timeout_seconds"])
                record.update(outcome="passed" if code == 0 else "failed", exit_status=code)
            except subprocess.TimeoutExpired:
                stop_group(process)
                record.update(outcome="timeout", exit_status=process.returncode)
            except KeyboardInterrupt:
                stop_group(process)
                record.update(outcome="interrupted", exit_status=process.returncode)
    except (OSError, Refused) as error:
        if process is not None and process.poll() is None:
            stop_group(process)
        record.update(outcome="unavailable", error=str(error))
    record["finished_at"] = now()


def _record_result(root, run, record, definition, read_fingerprint):
    for path in record["output_paths"]:
        try:
            record["outputs"].append({"path": path, "sha256": digest(local(run, path).read_bytes())})
        except (OSError, Refused) as error:
            record.update(outcome="capture_failed", error=str(error))
    try:
        record["after"] = read_candidate(root)
        fingerprint = read_fingerprint(record["after"])
        require_check_directory(root, definition)
        reasons = [reason for holds, reason in (
            (record["outcome"] == "passed", f"The check outcome is {record['outcome']}."),
            (_all_outputs_recorded(record), "The check output was not captured in full."),
            (not record["before"]["status"], "The checkout had uncommitted changes before the check."),
            (not record["after"]["status"], "The checkout had uncommitted changes after the check."),
            (record["before"] == record["after"], "The checkout changed while the check ran."),
            (fingerprint == record["accepted_input_fingerprint"], "The accepted inputs changed."),
        ) if not holds]
        record["eligible"] = not reasons
        if reasons:
            record["ineligible_reason"] = " ".join(reasons)
    except (OSError, ValueError, KeyError, TypeError, Refused) as error:
        record.update(eligible=False, ineligible_reason=str(error))


def _start_time(pid):
    """Return when a process started, or None if it is gone or cannot be observed."""
    try:
        result = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=10,
                                env={**os.environ, "LC_ALL": "C", "TZ": "UTC"})
    except (OSError, subprocess.SubprocessError):
        return None
    return " ".join(result.stdout.split()) or None


def _group_lives(group, started):
    """Say if a check's process group is alive even though none of its members holds the lock.

    A check or its child can close the lock. The system gives this ID to no new process while the
    group exists. So a leader that started at another time belongs to other work, which came later.
    """
    if group is None:
        return False
    try:
        os.killpg(group, 0)
    except (ProcessLookupError, PermissionError):
        return False
    leader = _start_time(group)
    return leader is None or started is None or leader == started


def _unique_report_fields(pairs):
    report = {}
    for key, value in pairs:
        require(key not in report, "Duplicate worker report field: " + key)
        report[key] = value
    return report


def _validate_return(producer):
    """Read what the Factory uses from a report. The Coordinator reads a Builder report as written."""
    if producer.role == "builder":
        return
    report = json.loads(producer.data, object_pairs_hook=_unique_report_fields)
    require(isinstance(report, dict), "Worker report must be a JSON object.")
    if producer.role == "verifier":
        _validate_verifier_report(report)
    else:
        require(report.get("invocation_id") == producer.invocation_id, "Report invocation ID does not match its worker.")
        require(isinstance(report.get("evidence_references"), list)
                and all(isinstance(report.get(key), str) for key in
                        ("observed_discrepancy", "suspected_cause", "alternative_explanation",
                         "proposed_bounded_correction", "expected_check", "uncertainty")),
                "Observer report needs evidence references and diagnostic findings.")
        for claimed in (report.get("session_id"), report.get("session", {}).get("session_id")):
            require(claimed in (None, "unknown") or
                    (isinstance(claimed, str) and session_identity(claimed) == session_identity(producer.session_id)),
                    "Report claims a different worker session.")


def _validate_verifier_report(report):
    require(isinstance(report, dict), "Verifier report must be an object.")
    require(report.get("verdict") in {"pass", "fail", "inconclusive"}, "Invalid verifier verdict.")
    require(isinstance(report.get("omissions"), list), "Missing verifier omissions array.")
    for omission in report["omissions"]:
        require(isinstance(omission, dict) and isinstance(omission.get("description"), str)
                and omission["description"] and type(omission.get("blocking")) is bool,
                "Each omission needs a description and boolean blocking field.")
