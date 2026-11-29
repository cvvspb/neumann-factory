"""Stage and run the published SWE-bench Pro V2 Ansible verifier."""

import ast
import json
from pathlib import Path
import shutil
import subprocess
import time

INPUTS = Path("/case-inputs")
EVIDENCE = Path("/case-evidence")


def test_list(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            value = ast.literal_eval(value)
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError("The pinned configuration has an invalid named test list.")
    return value


def run():
    started = time.monotonic()
    tests = Path("/tests")
    shutil.copytree(INPUTS / "tests", tests)
    log = EVIDENCE / "verifier"
    log.mkdir()
    verifier_logs = Path("/logs/verifier")
    verifier_logs.parent.mkdir(exist_ok=True)
    if verifier_logs.is_dir():
        verifier_logs.rmdir()
    verifier_logs.symlink_to(log, target_is_directory=True)

    commands = []
    patch = Path("/submission.patch")
    if patch.stat().st_size:
        # The release's solve.sh uses these two commands to replay its reference diff.
        with (EVIDENCE / "patch-apply.txt").open("wb") as output:
            for argv in (["git", "apply", "--verbose", str(patch)],
                         ["patch", "--fuzz=5", "-p1", "-i", str(patch)]):
                commands.append(argv)
                if subprocess.run(argv, stdout=output, stderr=subprocess.STDOUT,
                                  check=False).returncode == 0:
                    break
            else:
                return {"candidate_rejected": True, "checks": {}, "upstream_resolved": False,
                        "evidence": {"commands": commands, "patch_log": "upstream/patch-apply.txt"},
                        "grading_seconds": time.monotonic() - started}

    argv = ["/bin/bash", "/tests/test.sh"]
    commands.append(argv)
    with (EVIDENCE / "test-output.txt").open("wb") as output:
        process = subprocess.run(argv, stdout=output, stderr=subprocess.STDOUT, check=False)
    result = {
        "checks": {}, "upstream_resolved": None,
        "grading_seconds": time.monotonic() - started,
        "evidence": {"commands": commands, "exit_code": process.returncode,
                     "output": "upstream/test-output.txt", "verifier": "upstream/verifier"},
    }
    try:
        reward = (log / "reward.txt").read_text().strip()
        parsed = json.loads((log / "output.json").read_text())
        if reward not in ("0", "1") or (process.returncode == 0) != (reward == "1"):
            raise ValueError("The upstream verifier exit and reward disagree.")
        if not all((log / name).is_file() for name in ("run-script-stdout.txt", "run-script-stderr.txt")):
            raise ValueError("The upstream verifier did not retain both runner logs.")
        observed = {row["name"]: row["status"] for row in parsed["tests"]}
    except (OSError, TypeError, KeyError, ValueError) as exc:
        return result | {"error": f"The upstream Ansible verifier did not retain complete evidence: {exc}"}
    config = json.loads((tests / "config.json").read_text())
    for name in test_list(config["fail_to_pass"]) + test_list(config["pass_to_pass"]):
        upstream = observed.get(name)
        status = {"PASSED": "passed", "FAILED": "failed"}.get(upstream, "ungraded")
        result["checks"][name] = {
            "status": status, "executed": upstream in ("PASSED", "FAILED", "ERROR"),
            "upstream_status": upstream, "evidence": "upstream/verifier/output.json",
        }
    result["upstream_resolved"] = reward == "1"
    result["grading_seconds"] = time.monotonic() - started
    return result


if __name__ == "__main__":
    print("evaluation:observations " + json.dumps(run()))
