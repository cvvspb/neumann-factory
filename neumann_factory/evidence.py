"""Capture checks, record claims and decide what can count towards completion."""
import json
from pathlib import Path
import re
import subprocess
import uuid

from . import session
from .common import Refused, atomic, digest, intact, local, now, read_intact, require, stop_group
from .project import effective_check, read_candidate, require_check_directory

OUTPUT_SUFFIXES = (".stdout", ".stderr")


def _all_outputs_recorded(record):
    return len(record["outputs"]) == len(OUTPUT_SUFFIXES)


def has_unfinished_checks(state):
    """Detect an outstanding command even in a previous run record."""
    return any(c.get("outcome") == "running" for c in state.get("checks", []))


def valid_check_observation(observation):
    """Validate the recorded checkout that was observed before starting a check."""
    return (isinstance(observation, dict)
            and isinstance(observation.get("commit"), str)
            and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", observation["commit"]) is not None
            and isinstance(observation.get("status"), str)
            and isinstance(observation.get("dirty_fingerprint"), str)
            and re.fullmatch(r"[0-9a-f]{64}", observation["dirty_fingerprint"]) is not None)


def valid_check_status(check):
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
    """Manage one run's evidence in memory. Run persists changes under its lock."""

    def __init__(self, directory: Path, state: dict):
        self.directory = directory
        self._state = state

    def list_unfinished_checks(self) -> list[str]:
        """Return the captured command IDs still awaiting an outcome."""
        return [c["id"] for c in self._state["checks"] if c["outcome"] == "running"]

    def mark_unfinished_interrupted(self):
        """Record the interruption after the Coordinator has confirmed workers stopped."""
        for check in self._state["checks"]:
            if check["outcome"] == "running":
                outputs = []
                for path in check["output_paths"]:
                    try:
                        data = local(self.directory, path).read_bytes()
                    except (OSError, Refused) as error:
                        check["error"] = str(error)
                    else:
                        outputs.append({"path": path, "sha256": digest(data)})
                check.update(outcome="interrupted", finished_at=now(), exit_status=None,
                             eligible=False, outputs=outputs)

    def _clear_approval(self):
        self._state["active_verifier"] = None

    def invalidate(self, reason):
        """Withdraw approval and mark checks superseded without erasing their results."""
        for check in self._state["checks"]:
            check["eligible"] = False
            check.setdefault("invalidated_reason", reason)
        self._clear_approval()

    def validate_report(self, kind, data):
        """Parse the exact report bytes and verify a verdict's claimed context."""
        require(data.strip(), "Empty report.")
        if kind == "builder":
            return {"builder_return_id": session.builder_return_id(data)}
        if kind != "verifier":
            return {}
        require(self._state["phase"] == "verifying", "Record Verifier reports during verification.")
        report = json.loads(data, object_pairs_hook=_unique_report_fields)
        _validate_verifier_report(report)
        self._validate_review_evidence(report)
        return report

    def record_report(self, kind, data, producer):
        """Save a report once for its producer and current verification context."""
        run, state = self.directory, self._state
        session.require_current_producer(run, state, producer, kind)
        if kind == "builder":
            require(session.builder_return_id(data) == producer["builder_return_id"],
                    "Builder return ID does not match the producing invocation.")
        if kind == "verifier":
            report = json.loads(data, object_pairs_hook=_unique_report_fields)
            require(report["review_id"] == producer["review_id"],
                    "Verifier review ID does not match the producing invocation.")
        sha = digest(data)
        for metadata in state["reports"]:
            existing = state["sessions"][metadata["session_index"]]
            if existing is producer or (
                kind == "observer" and producer["session_id"] == "unknown"
                and metadata["kind"] == kind and metadata["sha256"] == sha
                and not session.find_producer_problem(run, state, metadata)
            ):
                require(metadata["sha256"] == sha and intact(run, metadata),
                        "Report bytes differ from the producer's recorded return.")
                return metadata["id"], False
        identity = kind + "-" + uuid.uuid4().hex[:12]
        folder = "artifacts" if kind == "builder" else "reviews"
        path = folder + "/" + identity + (".json" if kind == "verifier" else ".txt")
        atomic(local(run, path), data)
        if not any(item is producer for item in state["sessions"]):
            state["sessions"].append(producer)
        index = next(i for i, item in enumerate(state["sessions"]) if item is producer)
        state["reports"].append({
            "id": identity, "kind": kind, "path": path, "sha256": sha, "at": now(),
            "classification": "agent report; not a tool-captured check", "session_index": index,
            "assignment_id": producer["assignment_id"], "attempt": producer["attempt"],
        })
        if kind == "verifier":
            state["active_verifier"] = identity
        return identity, True

    def execute_check(self, root, check_id, save, checkout, fingerprint, read_checked_inputs):
        """Persist the running check, PID and final evidence through Run's save callback."""
        run, state = self.directory, self._state
        definitions = {c["id"]: c for c in state["config"]["checks"]}
        require(check_id in definitions, "Unknown configured check: " + check_id)
        definition = effective_check(definitions[check_id])
        assignment = state["assignments"][-1]
        identity = "check-" + uuid.uuid4().hex[:12]
        paths = ["artifacts/" + identity + suffix for suffix in OUTPUT_SUFFIXES]
        record = {"id": identity, "check_id": check_id, "command": definition["argv"],
                  "cwd": definition["cwd"], "timeout_seconds": definition["timeout_seconds"],
                  "started_at": now(), "finished_at": None, "outcome": "running", "exit_status": None,
                  "before": checkout, "after": None, "eligible": False, "pid": None,
                  "accepted_input_fingerprint": fingerprint,
                  "assignment_id": assignment["id"], "attempt": assignment["attempt"],
                  "required_check_ids": list(state["required_check_ids"]), "output_paths": paths, "outputs": []}
        state["checks"].append(record)
        self._clear_approval()
        save("check-running", identity + ": " + check_id)
        _run_command(root, run, record, definition, save)
        _record_result(root, run, record, definition, read_checked_inputs)
        save("check-finished", identity + ": " + record["outcome"])
        return {"id": identity, "check_id": check_id, "outcome": record["outcome"], "eligible": record["eligible"],
                "outputs": record["outputs"], "exit_code": 0 if record["eligible"] else 1}

    def _find_active_report(self):
        state = self._state
        return next(r for r in state["reports"] if r["id"] == state["active_verifier"])

    def find_integrity_problems(self) -> list[str]:
        """Inspect every eligible check output, then the active report if present."""
        run, state = self.directory, self._state
        problems = []
        for check in state["checks"]:
            if check["eligible"]:
                for output in check["outputs"]:
                    if not intact(run, output):
                        problems.append("Check output altered or missing: " + output["path"])
        if state["active_verifier"]:
            report = self._find_active_report()
            if not intact(run, report):
                problems.append("Verifier report altered or missing: " + report["path"])
        return problems

    def _latest_required_checks(self, required):
        return {c["check_id"]: c for c in self._state["checks"] if c["check_id"] in required}

    def _matches_candidate(self, record):
        state = self._state
        assignment = state["assignments"][-1]
        definition = next((effective_check(check) for check in state["config"]["checks"]
                           if check["id"] == record["check_id"]), None)
        return (definition is not None and state["candidate"] is not None and not state["candidate"]["status"]
                and record["before"] == state["candidate"] == record["after"]
                and record["accepted_input_fingerprint"] == state["accepted_input_fingerprint"]
                and record.get("assignment_id") == assignment["id"] and record.get("attempt") == assignment["attempt"]
                and sorted(record["required_check_ids"]) == state["required_check_ids"]
                and record["command"] == definition["argv"] and record["cwd"] == definition["cwd"]
                and record["timeout_seconds"] == definition["timeout_seconds"])

    def _validate_required_result(self, record):
        run = self.directory
        require(record["outcome"] == "passed" and record["exit_status"] == 0 and record["eligible"],
                "Required evidence is failed, unfinished or ineligible: " + record["id"])
        require(self._matches_candidate(record), "Required evidence is stale: " + record["id"])
        require(_all_outputs_recorded(record) and all(intact(run, x) for x in record["outputs"]),
                "Check output hash mismatch: " + record["id"])

    def outstanding_required_checks(self) -> list[str]:
        """List configured checks whose latest result cannot support completion."""
        required = set(self._state["required_check_ids"])
        latest = self._latest_required_checks(required)
        outstanding = list(required - latest.keys())
        for check_id, record in latest.items():
            try:
                self._validate_required_result(record)
            except Refused:
                outstanding.append(check_id)
        return sorted(outstanding)

    def has_current_builder_return(self) -> bool:
        """Recognise an intact Builder report for the current assignment attempt."""
        run, state = self.directory, self._state
        assignment = state["assignments"][-1]
        return any(report["kind"] == "builder" and report.get("assignment_id") == assignment["id"]
                   and report.get("attempt") == assignment["attempt"] and intact(run, report)
                   and not session.find_producer_problem(run, state, report) for report in state["reports"])

    def validate_for_completion(self) -> str:
        """Require a valid pass citing the latest required results and return its report ID."""
        run, state = self.directory, self._state
        require(state["active_verifier"], "Missing current verifier report.")
        require(state["active_verifier"] != state.get("verifier_dispatch_prior_report"),
                "The latest Verifier invocation is awaiting a valid return.")
        metadata = self._find_active_report()
        problem = session.find_producer_problem(run, state, metadata)
        require(not problem, problem)
        data = read_intact(run, metadata)
        require(data is not None, "Verifier report hash mismatch.")
        report = json.loads(data, object_pairs_hook=_unique_report_fields)
        _validate_verifier_report(report)
        require(report["review_id"] == state["sessions"][metadata["session_index"]].get("review_id"),
                "Verifier review ID does not match the recorded producer.")
        require(report["verdict"] == "pass", "Verifier is " + report["verdict"] + ", not pass.")
        require(not any(o["blocking"] for o in report["omissions"]), "Verifier lists an acceptance-blocking omission.")
        self._validate_review_evidence(report)
        return metadata["id"]

    def _validate_review_evidence(self, report):
        state = self._state
        require(report["candidate_commit"] == state["candidate"]["commit"], "Verifier candidate is stale.")
        require(report["accepted_input_fingerprint"] == state["accepted_input_fingerprint"], "Verifier inputs are stale.")
        required = set(state["required_check_ids"])
        require(set(report["required_check_ids"]) == required, "Verifier required-check set differs.")
        sources = {x["source"] for x in state["inputs"] if x["role"] in {"document", "change", "binding"}}
        for reference in report["requirement_references"]:
            require(reference in sources or any(reference.startswith(path + "#") for path in sources),
                    "Verifier requirement references must name accepted canonical inputs: " + reference)
        latest = self._latest_required_checks(required)
        require(set(latest) == required, "Missing required checks: " + ", ".join(sorted(required - set(latest))))
        require(set(report["evidence_ids"]) == {c["id"] for c in latest.values()},
                "Verifier evidence must identify the latest result for every required check.")
        if report["verdict"] == "pass":
            for record in latest.values():
                self._validate_required_result(record)

    def describe_results(self) -> list[str]:
        """Render check outcomes and separate agent claims for the recovery handoff."""
        state = self._state
        rows = []
        for check in state["checks"]:
            rows.append(f'- {check["id"]}: {check["check_id"]} {check["outcome"]}; eligible={check["eligible"]}; '
                        f'candidate={check["before"]["commit"]}; outputs=' +
                        ", ".join(check.get("output_paths", []))
                        + (f'; process group={check["pid"]}' if check.get("pid") else ""))
        for required in state["required_check_ids"]:
            if not any(c["check_id"] == required for c in state["checks"]):
                rows.append("- " + required + ": missing")
        rows += ["", "## Reports / claims", ""]
        rows += [f'- {r["kind"]}: {r["path"]} (sha256 {r["sha256"]})' for r in state["reports"]]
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
        require(key not in report, "Duplicate Verifier report field: " + key)
        report[key] = value
    return report


def _validate_verifier_report(report):
    require(isinstance(report, dict), "Verifier report must be an object.")
    require(report.get("verdict") in {"pass", "fail", "inconclusive"}, "Invalid verifier verdict.")
    review_id = report.get("review_id")
    require(isinstance(review_id, str) and re.fullmatch(
        r"(?:native-[0-9a-f]{64}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})", review_id),
        "Missing/invalid Verifier review ID.")
    for name in ("candidate_commit", "accepted_input_fingerprint"):
        require(isinstance(report.get(name), str) and re.fullmatch(r"[0-9a-f]{40,64}", report[name]),
                "Missing/invalid verifier " + name)
    for name in ("required_check_ids", "evidence_ids", "requirement_references"):
        value = report.get(name)
        require(isinstance(value, list) and all(isinstance(x, str) and x for x in value)
                and len(value) == len(set(value)), "Missing/invalid verifier " + name)
    require(report["requirement_references"], "Verifier must reference authoritative requirements.")
    require(isinstance(report.get("omissions"), list), "Missing verifier omissions array.")
    for omission in report["omissions"]:
        require(isinstance(omission, dict) and isinstance(omission.get("description"), str)
                and omission["description"] and type(omission.get("blocking")) is bool,
                "Each omission needs a description and boolean blocking field.")
