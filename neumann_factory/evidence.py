"""Capture checks, record claims and decide what can count towards completion."""
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import uuid

from .common import (Refused, digest, intact, local, now, read_intact, require, require_record,
                     session_identity, stop_group)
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
    unfinished: tuple       # running checks with their process details
    outstanding: tuple      # required check IDs that cannot support completion
    latest_checks: dict     # execution ID and output paths by check ID
    review_context: dict    # what a review of the current candidate covers
    review_report: str | None
    last_review_path: str | None
    builder_returned: bool  # an intact Builder report covers the current attempt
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

    def run_check(self, check_id, progress, checkout, fingerprint, save, read_checked_inputs):
        """Persist the running check, PID and final evidence through Run's save callback."""
        root, run = Path(self._facts.checkout_root), self._directory
        definition = self._definition(check_id)
        require(definition is not None, "Unknown configured check: " + check_id)
        identity = "check-" + uuid.uuid4().hex[:12]
        paths = [f"checks/{identity}/{name}" for name in OUTPUT_NAMES]
        record = {"id": identity, "check_id": check_id, "command": definition["argv"],
                  "cwd": definition["cwd"], "timeout_seconds": definition["timeout_seconds"],
                  "started_at": now(), "finished_at": None, "outcome": "running", "exit_status": None,
                  "before": checkout, "after": None, "eligible": False, "pid": None,
                  "accepted_input_fingerprint": fingerprint,
                  "assignment_id": progress.assignment["id"], "attempt": progress.assignment["attempt"],
                  "required_check_ids": list(self._facts.required_check_ids), "output_paths": paths, "outputs": []}
        self._checks.append(record)
        self._review["report"] = None
        save("check-running", identity + ": " + check_id)
        _run_command(root, run, record, definition, save)
        _record_result(root, run, record, definition, read_checked_inputs)
        save("check-finished", identity + ": " + record["outcome"])
        return {"id": identity, "check_id": check_id, "outcome": record["outcome"], "eligible": record["eligible"],
                "outputs": record["outputs"], "exit_code": 0 if record["eligible"] else 1}

    def interrupt_unfinished(self):
        """Record the interruption after the Coordinator has confirmed workers stopped."""
        for check in self._checks:
            if check["outcome"] == "running":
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

    def accept_return(self, producer, progress):
        """Register a worker's report by path and hash, or say why it cannot count."""
        try:
            require(not producer.problem, producer.problem)
            self._validate_return(producer, progress)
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

    def integrity_problems(self) -> list[str]:
        """Inspect every eligible check output, then the current review if present."""
        problems = ["Check output altered or missing: " + output["path"]
                    for check in self._checks if check["eligible"]
                    for output in check["outputs"] if not intact(self._directory, output)]
        report = self._current_report()
        if report and not intact(self._directory, report):
            problems.append("Verifier report altered or missing: " + report["path"])
        return problems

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
        latest = self._latest_checks()
        reviews = [item for item in self._reports if item["kind"] == "verifier"]
        report = self._current_report()
        relied_on = [output for name in self._facts.required_check_ids if name in latest
                     for output in latest[name]["outputs"]]
        if report:
            relied_on += [{key: report[key] for key in ("path", "sha256")}, *report["capture"]]
        return EvidenceSummary(
            unfinished=tuple({key: item.get(key) for key in ("id", "check_id", "pid", "started_at", "output_paths")}
                             for item in self._checks if item["outcome"] == "running"),
            outstanding=tuple(self._outstanding(progress)),
            latest_checks={name: {"id": item["id"], "output_paths": item.get("output_paths", [])}
                           for name, item in latest.items()},
            review_context=self._review_context(progress),
            review_report=self._review["report"],
            last_review_path=reviews[-1]["path"] if reviews else None,
            builder_returned=self._builder_returned(progress),
            reports=tuple({key: item[key] for key in ("id", "kind", "path", "sha256", "invocation_id")}
                          for item in self._reports),
            relied_on=tuple(relied_on), lines=tuple(self._describe()))

    def _definition(self, check_id):
        return next((effective_check(check) for check in self._facts.config["checks"]
                     if check["id"] == check_id), None)

    def _latest_checks(self):
        return {check["check_id"]: check for check in self._checks}

    def _review_context(self, progress):
        """Identify the integration and check results that a review covers."""
        return {"candidate": progress.candidate, "integration": progress.integration,
                "accepted_input_fingerprint": progress.accepted_input_fingerprint,
                "checks": {name: check["id"] for name, check in self._latest_checks().items()}}

    def _current_report(self):
        return next((item for item in self._reports if item["id"] == self._review["report"]), None)

    def _validate_return(self, producer, progress):
        """Parse a role claim and bind it to this invocation."""
        kind = producer.role
        report = json.loads(producer.data, object_pairs_hook=_unique_report_fields)
        require(isinstance(report, dict), "Worker report must be a JSON object.")
        if kind == "verifier":
            require(progress.phase == "verifying", "Record Verifier reports during verification.")
            _validate_verifier_report(report)
            require(report["review_id"] == producer.invocation_id, "Verifier review ID does not match its invocation.")
            self._validate_review_evidence(report, progress)
        else:
            require(report.get("invocation_id") == producer.invocation_id, "Report invocation ID does not match its worker.")
            if kind == "builder":
                require(isinstance(report.get("summary"), str) and report["summary"].strip(),
                        "Builder report needs a summary.")
                require(all(isinstance(report.get(key), list) for key in
                            ("changes", "checks", "requirement_references", "unresolved_issues")),
                        "Builder report needs changes, checks, requirement references and unresolved issues arrays.")
            else:
                require(isinstance(report.get("evidence_references"), list)
                        and all(isinstance(report.get(key), str) for key in
                                ("observed_discrepancy", "suspected_cause", "alternative_explanation",
                                 "proposed_bounded_correction", "expected_check", "uncertainty")),
                        "Observer report needs evidence references and diagnostic findings.")
        for claimed in (report.get("session_id"), report.get("session", {}).get("session_id")):
            require(claimed in (None, "unknown") or
                    (isinstance(claimed, str) and session_identity(claimed) == session_identity(producer.session_id)),
                    "Report claims a different worker session.")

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

    def _builder_returned(self, progress):
        return any(report["kind"] == "builder" and self._covers_attempt(report, progress)
                   and intact(self._directory, report) and self._capture_intact(report) for report in self._reports)

    def _matches_candidate(self, record, progress):
        definition = self._definition(record["check_id"])
        return (definition is not None and progress.candidate is not None and not progress.candidate["status"]
                and record["before"] == progress.candidate == record["after"]
                and record["accepted_input_fingerprint"] == progress.accepted_input_fingerprint
                and self._covers_attempt(record, progress)
                and sorted(record["required_check_ids"]) == list(self._facts.required_check_ids)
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
        latest = self._latest_checks()
        outstanding = []
        for check_id in sorted(self._facts.required_check_ids):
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
        require(report["review_id"] == metadata["invocation_id"],
                "Verifier review ID does not match the recorded producer.")
        require(report["verdict"] == "pass", "Verifier is " + report["verdict"] + ", not pass.")
        require(not any(o["blocking"] for o in report["omissions"]), "Verifier lists an acceptance-blocking omission.")
        self._validate_review_evidence(report, progress)

    def _validate_review_evidence(self, report, progress):
        require(report["candidate_commit"] == progress.candidate["commit"], "Verifier candidate is stale.")
        require(report["accepted_input_fingerprint"] == progress.accepted_input_fingerprint,
                "Verifier inputs are stale.")
        required = set(self._facts.required_check_ids)
        require(set(report["required_check_ids"]) == required, "Verifier required-check set differs.")
        latest = {name: check for name, check in self._latest_checks().items() if name in required}
        require(set(latest) == required, "Missing required checks: " + ", ".join(sorted(required - set(latest))))
        require(set(report["evidence_ids"]) == {c["id"] for c in latest.values()},
                "Verifier evidence must identify the latest result for every required check.")
        if report["verdict"] == "pass":
            for record in latest.values():
                self._validate_required_result(record, progress)

    def _describe(self):
        """Render check outcomes and separate agent claims for the recovery handoff."""
        rows = []
        for check in self._checks:
            rows.append(f'- {check["id"]}: {check["check_id"]} {check["outcome"]}; eligible={check["eligible"]}; '
                        f'candidate={check["before"]["commit"]}; outputs=' +
                        ", ".join(check.get("output_paths", []))
                        + (f'; process group={check["pid"]}' if check.get("pid") else ""))
        latest = self._latest_checks()
        rows += ["- " + name + ": missing" for name in self._facts.required_check_ids if name not in latest]
        rows += ["", "## Reports / claims", ""]
        rows += [f'- {r["kind"]}: {r["path"]} (sha256 {r["sha256"]})' for r in self._reports]
        return rows


def _run_command(root, run, record, definition, save):
    process = None
    try:
        outpath, errpath = [local(run, p) for p in record["output_paths"]]
        outpath.parent.mkdir(parents=True, exist_ok=True)
        with outpath.open("xb") as out, errpath.open("xb") as err:
            process = subprocess.Popen(definition["argv"], cwd=require_check_directory(root, definition),
                                       stdout=out, stderr=err, start_new_session=True)
            record["pid"] = process.pid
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


def _record_result(root, run, record, definition, read_checked_inputs):
    for path in record["output_paths"]:
        try:
            record["outputs"].append({"path": path, "sha256": digest(local(run, path).read_bytes())})
        except (OSError, Refused) as error:
            record.update(outcome="capture_failed", error=str(error))
    try:
        record["after"] = read_candidate(root)
        _, fingerprint = read_checked_inputs(record["after"])
        require_check_directory(root, definition)
        record["eligible"] = (record["outcome"] == "passed" and _all_outputs_recorded(record)
                              and not record["before"]["status"] and not record["after"]["status"]
                              and record["before"] == record["after"]
                              and fingerprint == record["accepted_input_fingerprint"])
        if not record["eligible"]:
            record["ineligible_reason"] = "Failed/incomplete check, dirty or changed candidate, or changed inputs. Inspect before/after and output records. Unignored byproducts must be deliberately ignored and committed before rechecking."
    except (OSError, ValueError, KeyError, TypeError, Refused) as error:
        record.update(eligible=False, ineligible_reason=str(error))


def _unique_report_fields(pairs):
    report = {}
    for key, value in pairs:
        require(key not in report, "Duplicate worker report field: " + key)
        report[key] = value
    return report


def _validate_verifier_report(report):
    require(isinstance(report, dict), "Verifier report must be an object.")
    require(report.get("verdict") in {"pass", "fail", "inconclusive"}, "Invalid verifier verdict.")
    review_id = report.get("review_id")
    require(isinstance(review_id, str) and re.fullmatch(
        r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", review_id),
        "Missing/invalid Verifier review ID.")
    for name in ("candidate_commit", "accepted_input_fingerprint"):
        require(isinstance(report.get(name), str) and re.fullmatch(r"[0-9a-f]{40,64}", report[name]),
                "Missing/invalid verifier " + name)
    for name in ("required_check_ids", "evidence_ids", "requirement_references"):
        value = report.get(name)
        require(isinstance(value, list) and all(isinstance(x, str) and x for x in value)
                and len(value) == len(set(value)), "Missing/invalid verifier " + name)
    require(report["requirement_references"] and all(ref.strip() for ref in report["requirement_references"]),
            "Verifier must reference authoritative requirements.")
    require(isinstance(report.get("omissions"), list), "Missing verifier omissions array.")
    for omission in report["omissions"]:
        require(isinstance(omission, dict) and isinstance(omission.get("description"), str)
                and omission["description"] and type(omission.get("blocking")) is bool,
                "Each omission needs a description and boolean blocking field.")
