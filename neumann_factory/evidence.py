"""Capture checks and judge what supports completion. What counts is worked out on request and never saved."""
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import uuid

from .common import (PROBLEMS, Refused, digest, hold_lock, intact, is_held, local, now, read_intact, read_signer,
                     require, require_record, sign_locks, stop_group)
from .project import effective_check, read_candidate, require_check_directory

OUTPUT_NAMES = ("stdout", "stderr")


@dataclass(frozen=True)
class EvidenceSummary:
    """What other modules and outside readers can know about the checks and the review of them."""
    unfinished: tuple       # checks without a recorded end, and if they still run
    outstanding: tuple      # required check IDs that cannot support completion
    current_checks: dict    # current result of each required check, or that it is missing
    executions: dict        # ID of the current execution of each check, which a review covers
    alterations: int        # how many executions were found altered in this run so far, which dates a review
    unsuccessful: tuple     # every check run that failed, did not finish or could not count, with its output files
    altered_outputs: tuple  # problems with the saved output of current results, passed or not
    altered_report: tuple   # the problem with the saved report of the current review, if any
    lines: tuple            # handoff lines


@dataclass(frozen=True)
class Completion:
    """Either what blocks completion or the saved files that it rests on."""
    problem: str | None = None
    relied_on: tuple = ()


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
    """One run's checks, each with the number of the integration it ran for. Run persists them under its lock.

    The `review` that a judgement takes is the run's latest Verifier invocation, as Sessions reports it.
    """

    def __init__(self, directory: Path, record: dict, facts):
        self._directory = directory
        self._facts = facts
        self._checks = record["checks"]
        self._alterations = record["alterations"]

    @classmethod
    def load(cls, directory, record, facts):
        """Validate a saved section, or start an empty one from None."""
        if record is None:
            record = {"checks": [], "alterations": []}
        require_record(isinstance(record, dict), directory, "evidence")
        checks = record.get("checks")
        require_record(isinstance(checks, list) and all(
            isinstance(item, dict) and item.keys() >= {"id", "check_id", "outcome", "outputs"}
            and type(item.get("integration")) is int for item in checks), directory, "checks")
        for check in checks:
            require_record(_valid_check_status(check), directory, f"checks: invalid saved status for {check['id']}")
            require_record(_valid_check_observation(check.get("before")), directory,
                           f"checks: invalid saved before observation for {check['id']}")
        alterations, saved = record.get("alterations"), [check["id"] for check in checks]
        require_record(isinstance(alterations, list) and all(
            isinstance(item, dict) and item.get("execution") in saved
            and isinstance(item.get("problems"), list) and item["problems"]
            and all(isinstance(problem, str) for problem in item["problems"]) for item in alterations),
            directory, "alterations")
        return cls(directory, record, facts)

    def to_record(self):
        return {"checks": self._checks, "alterations": self._alterations}

    def run_check(self, check_id, progress, checkout, save, verify_checkout):
        """Persist the running check and final evidence through Run's save callback.

        `verify_checkout` refuses a checkout or inputs that differ from the pin.
        """
        root, run = Path(self._facts.checkout_root), self._directory
        definition = next((effective_check(check) for check in progress.config["checks"] if check["id"] == check_id), None)
        require(definition is not None, "Unknown configured check: " + check_id)
        identity = "check-" + uuid.uuid4().hex[:12]
        paths = [f"checks/{identity}/{name}" for name in OUTPUT_NAMES]
        record = {"id": identity, "check_id": check_id, "integration": progress.integration,
                  "command": definition["argv"], "cwd": definition["cwd"],
                  "timeout_seconds": definition["timeout_seconds"],
                  "started_at": now(), "finished_at": None, "outcome": "running", "exit_status": None,
                  "before": checkout, "after": None, "output_paths": paths, "outputs": []}
        lock_path = local(run, _lock_path(identity))
        lock_path.parent.mkdir(parents=True)
        # Hold the lock before the record names the check. A command that looks for its holder cannot then take it first.
        with hold_lock(lock_path, "The check is already running.") as lock:
            self._checks.append(record)
            save("check-running", identity + ": " + check_id)
            run_command(root, run, record, definition, (lock,))
            _record_result(root, run, record, definition, verify_checkout)
            save("check-finished", identity + ": " + record["outcome"])
        eligible = self._result_problem(record) is None
        return {"id": identity, "check_id": check_id, "outcome": record["outcome"], "eligible": eligible,
                "outputs": record["outputs"], "exit_code": 0 if eligible else 1}

    def interrupt_stopped(self) -> list[str]:
        """Record checks that lost their command as interrupted. Refuse while one still runs."""
        stopped = []
        for check in self._checks:
            if check["outcome"] == "running":
                require(not self._still_runs(check),
                        f"Check {check['check_id']} is still running as process group {self._process_group(check)} after its "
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
                check.update(outcome="interrupted", finished_at=now(), exit_status=None, outputs=outputs)
        return stopped

    def record_alterations(self, progress) -> list[str]:
        """Record each current execution whose output is altered or missing, and what is wrong. Return their IDs."""
        found = [{"execution": check["id"], "problems": problems} for check in self._current_checks(progress).values()
                 if (problems := self._find_altered_output(check))]
        self._alterations += found
        return [item["execution"] for item in found]

    def summary(self, progress, review) -> EvidenceSummary:
        latest, required = self._current_checks(progress), progress.required_check_ids
        eligible = {check["id"] for check in latest.values() if self._result_problem(check) is None}
        report_altered = self._is_current(review, progress) and not intact(self._directory, review["report"])
        return EvidenceSummary(
            unfinished=tuple({**{key: item.get(key) for key in ("id", "check_id", "started_at", "output_paths")},
                              "pid": self._process_group(item), "running": self._still_runs(item)} for item in self._checks if item["outcome"] == "running"),
            outstanding=tuple(name for name in required if name not in latest or latest[name]["id"] not in eligible),
            current_checks={name: _describe_result(latest.get(name), eligible) for name in required},
            executions=self._name_executions(progress),
            alterations=len(self._alterations),
            unsuccessful=tuple(
                {**{key: item.get(key) for key in ("id", "check_id", "outcome", "timeout_seconds")},
                 "output_paths": item.get("output_paths", []), "problem": item.get("error") or item.get("ineligible_reason")}
                for item in self._checks if "ineligible_reason" in item or _find_capture_problems(item)),
            altered_outputs=tuple(problem for check in latest.values() for problem in self._find_altered_output(check)),
            altered_report=(("Verifier report altered or missing: " + review["report"]["path"],) if report_altered else ()),
            lines=tuple(self._describe(required, latest, eligible)))

    def judge_completion(self, progress, review) -> Completion:
        """Say what keeps the latest review and results from completing the run, or what completion rests on."""
        try:
            return Completion(relied_on=tuple(self._require_completion(progress, review)))
        except PROBLEMS as error:
            return Completion(problem=str(error) or repr(error))

    def _still_runs(self, check):
        return is_held(local(self._directory, _lock_path(check["id"])))

    def _process_group(self, check):
        return read_signer(local(self._directory, _lock_path(check["id"])))

    def _current_checks(self, progress):
        """Return the latest execution of each check under the pin, unless it was found altered. Without a pin there is none."""
        latest = {check["check_id"]: check for check in self._checks if check["integration"] == progress.integration}
        altered = {item["execution"] for item in self._alterations}
        return {name: check for name, check in latest.items() if check["id"] not in altered}

    def _name_executions(self, progress):
        return {name: check["id"] for name, check in self._current_checks(progress).items()}

    def _is_current(self, review, progress):
        """Say if the review registered a report on the current executions, and none was found altered since it began."""
        return bool(review and review["outcome"] == "registered" and review["integration"] == progress.integration
                    and review["checks"] == self._name_executions(progress)
                    and review["alterations"] == len(self._alterations))

    def _find_altered_output(self, check):
        return ["Check output altered or missing: " + output["path"]
                for output in check["outputs"] if not intact(self._directory, output)]

    def _result_problem(self, check):
        """Say why a current result cannot support completion, or return None."""
        if check["outcome"] != "passed" or "ineligible_reason" in check:
            return "Required evidence is failed, unfinished or ineligible: " + check["id"]
        if problems := _find_capture_problems(check):
            return f"The record of check {check['id']} contradicts its pass. " + " ".join(problems)
        if self._find_altered_output(check):
            return "Check output hash mismatch: " + check["id"]
        return None

    def _require_completion(self, progress, review):
        """Require a valid pass on the latest required results. Return every file that this rests on."""
        if review and not review["settled"]:
            raise Refused(f"Verifier invocation {review['invocation_id']} is awaiting reconciliation.")
        latest = self._current_checks(progress)
        require(self._is_current(review, progress), "Missing current Verifier report.")
        manifest = read_intact(self._directory, review["capture"])
        capture = json.loads(manifest).get("capture_outputs") if manifest else None
        require(capture and all(intact(self._directory, item) for item in capture),
                f"Worker capture was altered, removed or left incomplete for {review['report_id']}.")
        data = read_intact(self._directory, review["report"])
        require(data is not None, "Verifier report hash mismatch.")
        report = json.loads(data)
        require(report["verdict"] == "pass", "Verifier is " + report["verdict"] + ", not pass.")
        require(not any(o["blocking"] for o in report["omissions"]), "Verifier lists an acceptance-blocking omission.")
        missing = [name for name in progress.required_check_ids if name not in latest]
        require(not missing, "Missing required checks: " + ", ".join(missing))
        results = [latest[name] for name in progress.required_check_ids]
        for problem in map(self._result_problem, results):
            require(problem is None, problem)
        return [*progress.agreement, *(output for check in results for output in check["outputs"]),
                review["report"], review["capture"], *capture]

    def _describe(self, required, latest, eligible):
        """Render check outcomes for the recovery handoff."""
        rows = []
        for check in self._checks:
            rows.append(f'- {check["id"]}: {check["check_id"]} {check["outcome"]}; eligible={check["id"] in eligible}; '
                        f'candidate={check["before"]["commit"]}; outputs=' +
                        ", ".join(check.get("output_paths", []))
                        + (f"; process group={self._process_group(check)}" if check["outcome"] == "running" else ""))
        return rows + ["- " + name + ": missing" for name in required if name not in latest]


def _find_capture_problems(check):
    """Say what in a check's own record keeps it from showing a pass on an unchanged clean checkout."""
    return [reason for holds, reason in (
        (check["outcome"] == "passed", f"The check outcome is {check['outcome']}."),
        (len(check["outputs"]) == len(OUTPUT_NAMES), "The check output was not captured in full."),
        (not check["before"]["status"], "The checkout had uncommitted changes before the check."),
        (check.get("after") == check["before"], "The checkout after the check is missing or differs from the one before."),
    ) if not holds]


def _describe_result(check, eligible):
    if check is None:
        return {"outcome": "missing", "eligible": False, "output_paths": []}
    described = {"id": check["id"], "outcome": check["outcome"], "eligible": check["id"] in eligible,
                 "output_paths": check.get("output_paths", [])}
    if "ineligible_reason" in check:
        described["ineligible_reason"] = check["ineligible_reason"]
    return described


def _lock_path(identity):
    """The check's process holds this lock, so a later command can tell if it still runs."""
    return f"checks/{identity}/running.lock"


def run_command(root, directory, record, definition, locks, env=None):
    """Run a check's command in the checkout and put its outcome in the record, also if it cannot start or is stopped.

    Its output goes to the record's `output_paths` in the directory. It inherits and signs the `locks`,
    which stay held if it outlives this process.
    """
    process = None
    try:
        outpath, errpath = [local(directory, p) for p in record["output_paths"]]
        with outpath.open("xb") as out, errpath.open("xb") as err:
            process = subprocess.Popen(definition["argv"], cwd=require_check_directory(root, definition),
                                       stdout=out, stderr=err, start_new_session=True, pass_fds=locks, env=env,
                                       preexec_fn=sign_locks(locks))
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


def _record_result(root, run, record, definition, verify_checkout):
    for path in record["output_paths"]:
        try:
            record["outputs"].append({"path": path, "sha256": digest(local(run, path).read_bytes())})
        except (OSError, Refused) as error:
            record.update(outcome="capture_failed", error=str(error))
    try:
        record["after"] = read_candidate(root)
        verify_checkout(record["after"])
        require_check_directory(root, definition)
        if problems := _find_capture_problems(record):
            record["ineligible_reason"] = " ".join(problems)
    except (OSError, ValueError, KeyError, TypeError, Refused) as error:
        record["ineligible_reason"] = str(error)
