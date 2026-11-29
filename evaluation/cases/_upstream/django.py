"""Replay a SWE-bench Django patch and resolve it with the pinned harness."""

import ast
from enum import Enum
import json
from pathlib import Path
import re
import shlex
import subprocess
import time
from typing import Any

INPUTS = Path("/case-inputs")
EVIDENCE = Path("/case-evidence")


def load_definitions(filename, names, scope):
    """Load exact upstream definitions without importing image-build dependencies."""
    path = INPUTS / "harness" / filename
    definitions = []
    for node in ast.parse(path.read_text(), filename=str(path)).body:
        name = getattr(node, "name", None)
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            name = getattr(node.targets[0], "id", None)
        if name in names:
            definitions.append(node)
    exec(compile(ast.Module(body=definitions, type_ignores=[]), str(path), "exec"), scope)
    if not names <= scope.keys():
        raise ValueError(f"Missing required upstream definitions in {path}: {names - scope.keys()}")


def named_failures(output, required):
    # unittest can interleave the verbose status lines when a test uses subtests.
    # Its separated traceback headers still name the executed test precisely.
    observed = {}
    blocks = re.split(r"(?m)^={5,}\r?$", output)
    for block in blocks:
        header = re.match(
            r"\r?\n(FAIL|ERROR): ([^\r\n]+)\r?\n-{5,}\r?\n"
            r"Traceback \(most recent call last\):\r?\n",
            block,
        )
        if not header:
            continue
        status, label = header.groups()
        for name in required:
            suffix = label.removeprefix(name)
            if suffix == label or suffix and not suffix.startswith((" (", " [")):
                continue
            if status == "ERROR":
                # Collection and setup errors lack a frame executing the named test method.
                method = re.escape(name.split(" ", 1)[0])
                if not re.search(r'(?m)^  File "[^"]*/tests/[^"]+\.py", line \d+, in '
                                 + method + r"\r?$", block[header.end():]):
                    continue
            observed[name] = {"header": header[2], "status": status}
            break
    return observed


def run():
    started = time.monotonic()
    scope = {"Enum": Enum, "Any": Any, "re": re, "TestSpec": object}
    load_definitions("constants.py", {
        "EvalType", "ResolvedStatus", "TestStatus", "FAIL_TO_PASS", "PASS_TO_PASS",
        "FAIL_TO_FAIL", "PASS_TO_FAIL", "START_TEST_OUTPUT", "END_TEST_OUTPUT",
    }, scope)
    load_definitions("run_evaluation.py", {"GIT_APPLY_CMDS"}, scope)
    load_definitions("log_parsers.py", {"parse_log_django"}, scope)
    load_definitions("grading.py", {
        "test_passed", "test_failed", "get_eval_tests_report", "compute_fail_to_pass",
        "compute_pass_to_pass", "get_resolution_status",
    }, scope)

    commands = []
    patch = Path("/submission.patch")
    if patch.stat().st_size:
        with (EVIDENCE / "patch-apply.txt").open("wb") as log:
            for command in scope["GIT_APPLY_CMDS"]:
                argv = [*shlex.split(command), str(patch)]
                commands.append(argv)
                process = subprocess.run(argv, stdout=log, stderr=subprocess.STDOUT, check=False)
                if process.returncode == 0:
                    break
            else:
                return {"candidate_rejected": True, "checks": {}, "upstream_resolved": False,
                        "evidence": {"commands": commands, "patch_log": "upstream/patch-apply.txt"},
                        "grading_seconds": time.monotonic() - started}

    argv = ["/bin/bash", str(INPUTS / "eval.sh")]
    commands.append(argv)
    raw_path = EVIDENCE / "test-output.txt"
    with raw_path.open("wb") as log:
        process = subprocess.run(argv, stdout=log, stderr=subprocess.STDOUT, check=False)
    raw = raw_path.read_text(errors="replace")
    start, end = scope["START_TEST_OUTPUT"], scope["END_TEST_OUTPUT"]
    before, begin, after = raw.partition(start)
    test_output, finish, _ = after.partition(end)
    tests = json.loads((INPUTS / "tests.json").read_text())
    required = tests["FAIL_TO_PASS"] + tests["PASS_TO_PASS"]
    statuses = scope["parse_log_django"](test_output, None) if begin and finish else {}
    # Upstream's combined-log fallback applies if its delimited parser found no results.
    if begin and finish and not statuses:
        statuses = scope["parse_log_django"](raw, None)
    report = scope["get_eval_tests_report"](
        statuses, tests, eval_type=scope["EvalType"].PASS_AND_FAIL,
    )
    resolution = scope["get_resolution_status"](report)
    failure_headers = named_failures(test_output, required)
    (EVIDENCE / "report.json").write_text(json.dumps({
        "reports": report, "resolution": resolution, "status_map": statuses,
        "exit_code": process.returncode, "commands": commands,
        "named_failure_headers": failure_headers,
    }, indent=2) + "\n")
    checks = {}
    for name in required:
        observed = statuses.get(name)
        status = {"PASSED": "passed", "FAILED": "failed"}.get(observed, "ungraded")
        check = {"status": status, "executed": observed in ("PASSED", "FAILED"),
                 "upstream_status": observed, "evidence": "upstream/test-output.txt"}
        if name in failure_headers:
            check.update(status="failed", executed=True, unittest_result=failure_headers[name])
        checks[name] = check
    result = {
        "checks": checks, "upstream_resolved": resolution == scope["ResolvedStatus"].FULL.value,
        "grading_seconds": time.monotonic() - started,
        "evidence": {"report": "upstream/report.json", "output": "upstream/test-output.txt",
                     "commands": commands, "exit_code": process.returncode},
    }
    if process.returncode or not (begin and finish) or re.search(
        r"(?mi)^error: .*?(?:patch|while searching)", before
    ):
        result["error"] = "The upstream Django evaluation did not complete its test and restoration sequence."
    return result


if __name__ == "__main__":
    print("evaluation:observations " + json.dumps(run()))
