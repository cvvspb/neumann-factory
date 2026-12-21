"""Admission and freeze receipts for the accepted six-case comparison."""

import ast
from enum import Enum
import json
from pathlib import Path
import math
import re
import shutil
import sys
import tempfile
from typing import Any

if __package__:
    from .cases._upstream.django import named_failures
    from .grading import Case, identity_digest, observations, result_status, sha256
    from .runner_resources import SETUP_SECONDS, read_json, require, run, write_json
    from .runtime_evidence import PUBLIC_ISOLATION, PUBLIC_RELAY_SCRIPT, runtime_probe_marker, runtime_probe_proved
else:
    from cases._upstream.django import named_failures
    from grading import Case, identity_digest, observations, result_status, sha256
    from runner_resources import SETUP_SECONDS, read_json, require, run, write_json
    from runtime_evidence import PUBLIC_ISOLATION, PUBLIC_RELAY_SCRIPT, runtime_probe_marker, runtime_probe_proved


EVALUATION = Path(__file__).resolve().parent
FIXTURES = EVALUATION.parent / "openspec/changes/extend-delivery-evaluation-pilot/fixtures.json"
SUITE_SIZE = 6
SETTINGS_ENV = "NEUMANN_EVAL_FROZEN_SETTINGS"
SOLVER_MODES = ("standalone", "factory")


def checked(argv):
    process = run(argv, timeout=SETUP_SECONDS)
    require(process.returncode == 0, f"{argv[0]} probe failed: " + process.stderr.decode(errors="replace"))
    return process.stdout.decode().strip()


def runtime_version():
    executable = shutil.which("codex")
    require(executable, "The scored pilot needs the bundled driver and Codex CLI.")
    return checked([executable, "--version"])


def runtime_environment():
    return {
        "docker": json.loads(checked(["docker", "version", "--format", "{{json .}}"])),
        "docker_daemon": checked(["docker", "info", "--format", "{{.ID}}"]),
        "codex": runtime_version(),
    }


def validate_settings(settings):
    require(isinstance(settings, dict)
            and all(isinstance(settings.get(key), str) and settings[key].strip()
                    for key in ("runtime", "model", "effort", "rate_basis")),
            "Comparison settings must pin the runtime, concrete model, effort and rate basis.")
    require(re.fullmatch(r"[A-Za-z0-9_.-]+", settings["model"])
            and settings["effort"] in ("minimal", "low", "medium", "high", "xhigh", "max", "ultra"),
            "Comparison settings must select a concrete model ID and supported reasoning effort.")
    rates = settings.get("rates")
    if rates is not None:
        require(isinstance(rates, dict) and isinstance(rates.get("currency"), str)
                and all(type(rates.get(key)) in (int, float) and math.isfinite(rates[key]) and rates[key] >= 0
                        for key in ("input_per_million", "cached_input_per_million", "output_per_million")),
                "Token rates must supply an input, cached input and output rate per million with currency.")
    return settings


def fixture_path():
    if FIXTURES.is_file():
        return FIXTURES
    archive = FIXTURES.parent.parent / "archive"
    archived = sorted(archive.glob("????-??-??-extend-delivery-evaluation-pilot/fixtures.json"))
    return archived[-1] if archived else FIXTURES


def candidates():
    manifest = read_json(fixture_path())
    fixtures = manifest.get("scored_candidates")
    require(isinstance(fixtures, list) and len(fixtures) == SUITE_SIZE
            and len({item["id"] for item in fixtures}) == SUITE_SIZE,
            "The accepted fixture manifest must declare six distinct scored cases.")
    return fixtures, manifest["sources"], manifest["scored_platform"]


def checked_registration(case):
    fixtures, sources, platform = candidates()
    item = next((item for item in fixtures if item["id"] == case.id), None)
    require(item is not None and case.scored, "The case is not a scored registration in the accepted fixture manifest.")
    source = sources[item["source"]]
    provenance = case.provenance or {}
    require(provenance.get("source") == item["source"]
            and provenance.get("task_repository") == source["task_repository"]
            and provenance.get("task_revision") == source["task_revision"]
            and provenance.get("task_directory") == source["task_directory"].format(id=case.id)
            and provenance.get("grader_revision") == source["grader"]["revision"]
            and case.repository == source["target_repository"]
            and case.native["workspace"] == source["workspace"],
            f"{case.id} registration differs from the accepted upstream source pins.")
    require(case.target == item["target_commit"] and case.platform == platform
            and case.image_pin == item["image"] and case.image_expected == item["image_id"],
            f"{case.id} registration differs from the accepted base, platform or image pins.")
    if item["source"] == "django":
        required_assets = {"eval.sh", "test.patch", "tests.json", "harness/constants.py",
                           "harness/grading.py", "harness/log_parsers.py", "harness/run_evaluation.py"}
    else:
        required_assets = {"tests/test.sh", "tests/test_patch.patch", "tests/config.json",
                           "tests/run_script.sh", "tests/parser.py", "task.toml", "solve.sh"}
    require(required_assets <= case.inputs.keys(), f"{case.id} is missing pinned grading assets.")
    if item["source"] == "ansible":
        verifier = re.search(rb"(?ms)^\[verifier\]$([^\[]+)", case.inputs["task.toml"])
        limit = re.search(rb"(?m)^timeout_sec\s*=\s*([0-9.]+)\s*$", verifier[1]) if verifier else None
        require(limit and case.native["timeout_seconds"] == float(limit[1]),
                f"{case.id} must use the pinned upstream verifier time limit.")
    expected_name = source["expected_tests"]
    require(expected_name in case.inputs, f"{case.id} must register the exact upstream test list.")
    expected = case.inputs[expected_name]
    require({"brief": sha256(case.brief), "reference_patch": sha256(case.reference),
             "expected_tests": sha256(expected)} == item["sha256"],
            f"{case.id} brief, reference or expected tests differ from the accepted pins.")
    lists = json.loads(expected)
    for group, names in case.criteria.items():
        upstream = lists[group.upper() if item["source"] == "django" else group]
        if isinstance(upstream, str):
            try:
                upstream = json.loads(upstream)
            except ValueError:
                upstream = ast.literal_eval(upstream)
        require(names == upstream and len(names) == item["required_test_counts"][group],
                f"{case.id} {group} names differ from the pinned upstream list.")
    return {key: item[key] for key in
            ("completeness", "coverage", "coupling", "dependency", "reference_file_count")}


def file_count(patch):
    if not patch:
        return 0
    out = run(["git", "-C", str(EVALUATION.parent), "apply", "--numstat", "-z"], input=patch, timeout=SETUP_SECONDS)
    require(out.returncode == 0, "Could not count paths in patch: " + out.stderr.decode(errors="replace"))
    entries = iter(out.stdout.split(b"\0"))
    paths = set()
    for entry in entries:
        if not entry:
            continue
        path = entry.split(b"\t", 2)[-1]
        if path:
            paths.add(path)
        else:
            paths.update((next(entries), next(entries)))
    for line in patch.splitlines():
        if line.startswith(b"rename from "):
            original = line.removeprefix(b"rename from ")
            paths.add(ast.literal_eval("b" + original.decode("ascii")) if original.startswith(b'"') else original)
    return len(paths)


def evidence_hashes(folder):
    paths = [p for p in sorted(folder.rglob("*"))
             if p.name != ".batch.lock" and ".scratch" not in p.relative_to(folder).parts]
    require(all(not p.is_symlink() for p in paths), f"Evaluation evidence cannot include symlinks: {folder}")
    return {p.relative_to(folder).as_posix(): sha256(p.read_bytes()) for p in paths if p.is_file()}


def runner_pins():
    names = ("codex_solver.py", "delivery.py", "grading.py", "pilot.py",
             "runner_resources.py", "runtime_evidence.py")
    # The evaluator reads run records through the package beside it.
    package = sorted((EVALUATION.parent / "neumann_factory").glob("*.py"))
    paths = [*(EVALUATION / name for name in names), *package]
    return {(path.name if path.parent == EVALUATION else "neumann_factory/" + path.name): sha256(path.read_bytes())
            for path in paths}


def required_file(folder, relative, *, nonempty=True):
    path = folder / relative
    require(path.is_file() and path.resolve() == folder.resolve() / relative
            and (not nonempty or path.stat().st_size), f"Missing or invalid evaluation evidence: {path}")
    return path


def nonnegative(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def process_argv(record, context):
    require(isinstance(record, dict) and type(record.get("exit_code")) is int
            and record["exit_code"] == 0 and record.get("timed_out") is False
            and not record.get("error") and not record.get("interrupted")
            and nonnegative(record.get("elapsed_seconds")),
            f"{context} did not record a successful process with elapsed time.")
    argv = record.get("argv")
    require(isinstance(argv, list) and argv and all(isinstance(arg, str) for arg in argv),
            f"{context} did not record its command arguments.")
    return argv


def flag_value(argv, flag):
    if flag in argv and argv.index(flag) + 1 < len(argv):
        return argv[argv.index(flag) + 1]
    return None


def docker_pins(argv, case):
    return (argv[:2] == ["docker", "run"] and flag_value(argv, "--platform") == case["platform"]
            and flag_value(argv, "--network") == "none" and case["image_pin"] in argv)


def django_results(case, raw, report, evidence, resolved):
    scope = {"Any": Any, "Enum": Enum, "re": re, "TestSpec": object}
    definitions = []
    for file, required in (
        ("constants.py", {"EvalType", "ResolvedStatus", "TestStatus", "FAIL_TO_PASS", "PASS_TO_PASS",
                          "FAIL_TO_FAIL", "PASS_TO_FAIL", "START_TEST_OUTPUT", "END_TEST_OUTPUT"}),
        ("log_parsers.py", {"parse_log_django"}),
        ("grading.py", {"test_passed", "test_failed", "get_eval_tests_report", "compute_fail_to_pass",
                        "compute_pass_to_pass", "get_resolution_status"}),
    ):
        for node in ast.parse(case.inputs["harness/" + file]).body:
            name = getattr(node, "name", None)
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                name = getattr(node.targets[0], "id", None)
            if name in required:
                definitions.append(node)
    exec(compile(ast.Module(body=definitions, type_ignores=[]), "<pinned Django parser>", "exec"), scope)
    _, begin, after = raw.partition(scope["START_TEST_OUTPUT"])
    tests, end, _ = after.partition(scope["END_TEST_OUTPUT"])
    require(begin and end and evidence.get("exit_code") == report.get("exit_code") == 0,
            f"{case.id} replay lacks complete Django test output.")
    parser = scope["parse_log_django"]
    statuses = parser(tests, None) or parser(raw, None)
    failures = named_failures(tests, case.checks)
    groups = scope["get_eval_tests_report"](statuses, json.loads(case.inputs["tests.json"]))
    resolution = scope["get_resolution_status"](groups)
    require(statuses == report.get("status_map") and failures == report.get("named_failure_headers")
            and evidence["commands"] == report.get("commands") and groups == report.get("reports")
            and resolution == report.get("resolution")
            and (resolution == scope["ResolvedStatus"].FULL.value) is resolved,
            f"{case.id} Django verdict disagrees with the captured test output.")
    return statuses, failures


def ansible_results(case, folder, raw, evidence, resolved):
    verifier = "upstream/verifier/"
    parsed = read_json(required_file(folder, verifier + "output.json"))
    reward = required_file(folder, verifier + "reward.txt").read_text().strip()
    stdout = required_file(folder, verifier + "run-script-stdout.txt")
    stderr = required_file(folder, verifier + "run-script-stderr.txt", nonempty=False)
    with tempfile.TemporaryDirectory(prefix="ansible-replay-parser-") as directory:
        parser = Path(directory) / "parser.py"
        output = parser.with_name("output.json")
        parser.write_bytes(case.inputs["tests/parser.py"])
        process = run([sys.executable, "-I", str(parser), str(stdout), str(stderr), str(output)],
                      timeout=SETUP_SECONDS)
        require(process.returncode == 0 and output.is_file() and read_json(output) == parsed,
                f"{case.id} saved Ansible results disagree with the pinned parser and raw runner output.")
    rows = parsed.get("tests")
    verdict = "PASSED" if resolved else "FAILED"
    require(evidence.get("verifier") == "upstream/verifier" and reward == ("1" if resolved else "0")
            and type(evidence.get("exit_code")) is int and evidence["exit_code"] == (0 if resolved else 1)
            and [line for line in raw.splitlines() if line.startswith("RESULT: ")] == ["RESULT: " + verdict]
            and isinstance(rows, list)
            and all(isinstance(row, dict) and isinstance(row.get("name"), str)
                    and isinstance(row.get("status"), str) for row in rows),
            f"{case.id} Ansible replay lacks a consistent verifier verdict and named results.")
    return {row["name"]: row["status"] for row in rows}, {}


def replay_vector(folder, case, manifest, resolved):
    replay = "reference" if resolved else "baseline"
    context = f"{case.id} {replay} replay"
    grade = read_json(required_file(folder, "grade.json"))
    status = "passed" if resolved else "failed"
    submission = sha256(case.reference if resolved else b"")
    require(grade.get("case") == manifest and grade.get("submission_sha256") == submission
            and grade.get("classification") == grade.get("status") == status
            and grade.get("upstream_resolved") is resolved and grade.get("error") is None,
            f"{context} has a stale case, patch or upstream outcome.")
    process = grade.get("process")
    argv = process_argv(process, context)
    native_args = [case.native["workspace"], case.target, *case.recipe_argv]
    require(docker_pins(argv, manifest) and argv[-len(native_args) - 1:] == ["delivery-evaluation", *native_args],
            f"{context} command did not use the pinned grader, image and base.")
    stdout = required_file(folder, "grader.stdout").read_text(errors="replace")
    required_file(folder, "grader.stderr", nonempty=False)
    checks, error, record = observations(stdout, case.checks, native=True)
    evidence = grade.get("upstream_evidence")
    timings = grade.get("timings")
    elapsed = record.get("grading_seconds")
    total = process["elapsed_seconds"]
    require("evaluation:setup-ready" in stdout.splitlines() and error is None
            and record.get("upstream_resolved") is resolved and not record.get("candidate_rejected")
            and isinstance(evidence, dict) and record.get("evidence") == evidence
            and checks == grade.get("checks") and checks.keys() == set(case.checks)
            and nonnegative(elapsed) and elapsed <= total + 0.001
            and timings == {"setup_seconds": round(max(0, total - elapsed), 3),
                            "grading_seconds": round(elapsed, 3)},
            f"{context} is missing recorded named observations, upstream verdict or timings.")
    commands = evidence.get("commands")
    is_django = case.native["workspace"] == "/testbed"
    test_command = ["/bin/bash", "/case-inputs/eval.sh" if is_django else "/tests/test.sh"]
    require(isinstance(commands, list) and bool(commands) and commands[-1] == test_command
            and all(isinstance(cmd, list) and "/submission.patch" in cmd for cmd in commands[:-1])
            and (len(commands) > 1) is resolved and evidence.get("output") == "upstream/test-output.txt",
            f"{context} did not record the expected patch replay and upstream command.")
    if resolved:
        required_file(folder, "upstream/patch-apply.txt")
    raw = required_file(folder, evidence["output"]).read_text(errors="replace")
    if is_django:
        require(evidence.get("report") == "upstream/report.json", f"{context} did not record a Django report.")
        report = read_json(required_file(folder, evidence["report"]))
        statuses, failures = django_results(case, raw, report, evidence, resolved)
        check_source = evidence["output"]
    else:
        statuses, failures = ansible_results(case, folder, raw, evidence, resolved)
        check_source = "upstream/verifier/output.json"
    vector = {}
    for name, observed in checks.items():
        upstream = statuses.get(name)
        status = "failed" if name in failures else {"PASSED": "passed", "FAILED": "failed"}.get(upstream)
        require(status is not None and observed.get("executed") is True and observed.get("status") == status
                and observed.get("upstream_status") == upstream and observed.get("evidence") == check_source
                and observed.get("unittest_result") == failures.get(name),
                f"{context} lacks raw execution evidence for {name}.")
        vector[name] = status
    groups = {group: result_status([vector[name] for name in names]) for group, names in case.criteria.items()}
    require(grade.get("criteria") == groups, f"{context} criteria disagree with the named results.")
    return vector, timings


def saved_solver_probe(folder, case, manifest, runtime, mode, commit, *, native=False):
    context = f"{case.id} {mode} preflight"
    result = read_json(required_file(folder, "preflight.json"))
    prepared = read_json(required_file(folder, "prepare.json"))
    prepare_argv = process_argv(prepared, context + " workspace setup")
    process = result.get("process")
    argv = process_argv(process, context)
    stdout = required_file(folder, "driver.stdout").read_text(errors="replace")
    lines = stdout.splitlines()
    required_file(folder, "driver.stderr", nonempty=False)
    required_file(folder, "prepare.stdout", nonempty=False)
    required_file(folder, "prepare.stderr", nonempty=False)
    nonce = result.get("probe_nonce")
    root = flag_value(argv, "--attempt-root")
    require(docker_pins(prepare_argv, manifest) and prepare_argv[-2:] == ["delivery-evaluation", case.target]
            and prepared.get("head") == case.target
            and prepared.get("clean") is True and prepared.get("reachable_commits") == 1
            and prepared.get("remotes") == []
            and result.get("runtime") == runtime and result.get("error") is None
            and result.get("isolation_probe_passed") is True and result.get("public_check_passed") is True
            and isinstance(nonce, str) and re.fullmatch(r"[0-9a-f]{32}", nonce)
            and "brief readable; public network and private paths unavailable" in lines
            and root and Path(root).is_absolute() and Path(argv[0]).name == "codex_solver.py"
            and argv[-1] == ("--runtime-preflight" if native else "--preflight")
            and flag_value(argv, "--mode") == mode and flag_value(argv, "--baseline") == case.target
            and flag_value(argv, "--image") == manifest["image_pin"]
            and flag_value(argv, "--platform") == manifest["platform"]
            and flag_value(argv, "--workspace") == str(Path(root) / "workspace")
            and flag_value(argv, "--probe-config") == str(Path(root) / "isolation-probe.json")
            and flag_value(argv, "--factory") == (str(Path(root) / "factory") if mode == "factory" else None),
            f"{context} lacks evidence of isolation in the pinned workspace.")
    if not native:
        require(runtime_probe_proved(lines, runtime_probe_marker(result, mode, commit))
                and PUBLIC_ISOLATION in lines,
                f"{context} lacks model-free isolation, Factory revision or public relay proof.")
    return result, Path(root), stdout


def public_checks(folder, case, manifest, process, attempt_root):
    checks = {}
    public_argv = json.loads(case.public_check)["argv"]
    expected_tail = ["--tmpfs", "/app", "--tmpfs", "/testbed", "--entrypoint", "/bin/sh",
                     manifest["image_pin"], "-eu", "-c", PUBLIC_RELAY_SCRIPT, "public-check", *public_argv]
    checks_folder = folder / "public-checks"
    for path in sorted(checks_folder.glob("*.json")):
        saved = read_json(required_file(checks_folder, path.name))
        argv = saved.get("argv")
        start, end = saved.get("start_monotonic"), saved.get("end_monotonic")
        if (re.fullmatch(r"[0-9a-f]{32}", path.stem) and type(saved.get("status")) is int
                and saved["status"] == 0 and saved.get("timed_out") is False
                and isinstance(saved.get("output"), str) and PUBLIC_ISOLATION in saved["output"].splitlines()
                and isinstance(argv, list) and docker_pins(argv, manifest)
                and argv[-len(expected_tail):] == expected_tail and "--read-only" in argv
                and flag_value(argv, "--mount") ==
                f"type=bind,source={attempt_root / 'workspace'},target=/workspace,readonly"
                and nonnegative(start) and nonnegative(end)
                and nonnegative(process.get("dispatch_monotonic")) and nonnegative(process.get("end_monotonic"))
                and process["dispatch_monotonic"] <= start <= end <= process["end_monotonic"]):
            checks[path.stem] = saved
    require(checks, f"{case.id} {folder.name} preflight lacks a successful saved public relay check.")
    return checks


def verify_calibration(folder, case, manifest):
    calibration = read_json(required_file(folder, "calibration.json"))
    require(calibration.get("passed") is True and calibration.get("case") == manifest
            and calibration.get("criteria") == case.criteria and calibration.get("expected_baseline") == case.baseline
            and calibration.get("baseline") == "failed" and calibration.get("reference") == "passed",
            f"{case.id} admission is missing a complete calibration summary for the current registration.")
    baseline, baseline_times = replay_vector(folder / "baseline", case, manifest, False)
    reference, reference_times = replay_vector(folder / "reference", case, manifest, True)
    require(baseline == calibration.get("observed_baseline") and reference == calibration.get("observed_reference")
            and calibration.get("timings") == {"baseline": baseline_times, "reference": reference_times}
            and (case.baseline is None or baseline == case.baseline)
            and any(baseline[name] == "failed" for name in case.criteria["fail_to_pass"])
            and all(baseline[name] == "passed" for name in case.criteria["pass_to_pass"])
            and all(status == "passed" for status in reference.values()),
            f"{case.id} calibration does not establish the pinned baseline and pristine reference outcomes.")
    return baseline


def verify_solver_probes(folder, case, manifest, commit, environment):
    for mode in SOLVER_MODES:
        probe = folder / "solver-preflight" / mode
        result, root, stdout = saved_solver_probe(probe, case, manifest, environment["codex"], mode, commit)
        checks = public_checks(probe, case, manifest, result["process"], root)
        require(any(check["output"].strip() in stdout for check in checks.values()),
                f"{case.id} {mode} model-free probe is missing its linked public relay output.")


def verify_admission(folder, case, manifest, commit, environment):
    context = f"Missing, rejected, stale or out-of-order admission for {case.id}."
    evidence = evidence_hashes(folder)
    admitted = read_json(required_file(folder, "admission.json"))
    require(admitted.get("eligible") is True and admitted.get("case") == manifest
            and admitted.get("factory_revision") == commit and admitted.get("environment") == environment
            and manifest["case"] == case.id and manifest["reference_patch_sha256"] == sha256(case.reference)
            and manifest["public_check_sha256"] == sha256(case.public_check), context)
    require(admitted.get("calibration") is True and admitted.get("solver_preflight") is True
            and admitted.get("exclusion") is None and admitted.get("error") is None,
            f"{case.id} admission is missing complete calibration and model-free preflight summaries.")
    baseline = verify_calibration(folder, case, manifest)
    verify_solver_probes(folder, case, manifest, commit, environment)
    return baseline, evidence


def verify_failure_review(case_id, baseline, explanations):
    failures = {name for name, status in baseline.items() if status == "failed"}
    require(isinstance(explanations, dict) and set(explanations) == failures
            and all(isinstance(value, str) and value.strip() for value in explanations.values()),
            f"The review for {case_id} must explain every baseline failure against the brief.")


def create_freeze(folder, admission_folders, review, settings, commit, current_cases):
    fixtures, _, _ = candidates()
    require(len(admission_folders) == len(current_cases) == SUITE_SIZE, "Provide six ordered admission directories.")
    require(set(review) == {item["id"] for item in fixtures},
            "Baseline review must cover the six cases in the accepted fixture manifest.")
    pins = []
    environment = runtime_environment()
    for item, source, case in zip(fixtures, admission_folders, current_cases):
        source = source.resolve()
        case_id = item["id"]
        require(case.id == case_id, f"Missing, rejected, stale or out-of-order admission for {case_id}.")
        baseline, evidence = verify_admission(source, case, case.manifest, commit, environment)
        explanations = review[case_id]
        verify_failure_review(case_id, baseline, explanations)
        pins.append({
            "case": case.manifest, "environment": environment,
            "admission_directory": str(source), "admission_evidence": evidence,
            "baseline": baseline, "failure_review": explanations,
        })
    settings = validate_settings(settings)
    require(all(item["environment"]["codex"] == settings["runtime"] for item in pins),
            "Admission and frozen settings must use the same Codex runtime version.")
    receipt = {
        "version": 1, "fixtures_sha256": sha256(fixture_path().read_bytes()),
        "settings": settings, "factory_revision": commit, "cases": pins, "runner": runner_pins(),
    }
    write_json(folder / "freeze.json", receipt | {"freeze_id": identity_digest(receipt)})
    return receipt


def open_freeze(path, commit):
    receipt = read_json(path)
    freeze_id = receipt.pop("freeze_id", None)
    require(freeze_id == identity_digest(receipt) and receipt.get("version") == 1,
            "The suite freeze has an invalid identity or version.")
    require(receipt.get("fixtures_sha256") == sha256(fixture_path().read_bytes())
            and receipt.get("factory_revision") == commit and receipt.get("runner") == runner_pins(),
            "The suite freeze is stale for the accepted fixture manifest or Factory revision.")
    validate_settings(receipt.get("settings"))
    fixtures, _, _ = candidates()
    pins = receipt.get("cases", [])
    require([item["case"]["case"] for item in pins] == [item["id"] for item in fixtures],
            "The freeze must contain the full ordered six-case suite.")
    environment = runtime_environment()
    require(receipt["settings"]["runtime"] == environment["codex"],
            "The suite freeze is stale for the evaluation runtime.")
    for pin in pins:
        require(pin["environment"] == environment, "The suite freeze is stale for the evaluation runtime.")
        case_id = pin["case"]["case"]
        source = Path(pin["admission_directory"])
        require(evidence_hashes(source) == pin["admission_evidence"], f"Admission evidence has changed for {case_id}.")
        case = Case(EVALUATION / "cases" / case_id / "case.json")
        baseline, _ = verify_admission(source, case, pin["case"], commit, environment)
        require(baseline == pin.get("baseline"), f"The frozen baseline differs from the evidence for {case_id}.")
        verify_failure_review(case_id, baseline, pin.get("failure_review"))
    return receipt | {"freeze_id": freeze_id}
