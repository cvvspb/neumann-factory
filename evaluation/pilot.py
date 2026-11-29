"""Admission and freeze receipts for the accepted six-case comparison."""

import ast
import json
from pathlib import Path
import math
import re
import shutil

if __package__:
    from .grading import identity_digest, sha256
    from .runner_resources import SETUP_SECONDS, read_json, require, run, write_json
else:
    from grading import identity_digest, sha256
    from runner_resources import SETUP_SECONDS, read_json, require, run, write_json


EVALUATION = Path(__file__).resolve().parent
FIXTURES = EVALUATION.parent / "openspec/changes/extend-delivery-evaluation-pilot/fixtures.json"
SUITE_SIZE = 6
SETTINGS_ENV = "NEUMANN_EVAL_FROZEN_SETTINGS"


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
    return {name: sha256((EVALUATION / name).read_bytes()) for name in names}


def create_freeze(folder, admission_folders, review, settings, commit, current_cases):
    fixtures, _, _ = candidates()
    require(len(admission_folders) == SUITE_SIZE, "Provide six ordered admission directories.")
    require(set(review) == {item["id"] for item in fixtures},
            "Baseline review must cover the six cases in the accepted fixture manifest.")
    pins = []
    environment = runtime_environment()
    for item, source, case in zip(fixtures, admission_folders, current_cases):
        source = source.resolve()
        case_id = item["id"]
        admitted = read_json(source / "admission.json")
        calibration = read_json(source / "calibration.json")
        require(admitted.get("eligible") is True and admitted.get("case", {}).get("case") == case_id
                and admitted.get("factory_revision") == commit
                and calibration.get("passed") is True
                and calibration.get("case") == admitted["case"] == case.manifest
                and admitted.get("environment") == environment,
                f"Missing, rejected, stale or out-of-order admission for {case_id}.")
        baseline = calibration["observed_baseline"]
        failures = {name for name, status in baseline.items() if status == "failed"}
        explanations = review[case_id]
        require(isinstance(explanations, dict) and set(explanations) == failures
                and all(isinstance(value, str) and value.strip() for value in explanations.values()),
                f"The review for {case_id} must explain every baseline failure against the brief.")
        pins.append({
            "case": admitted["case"], "environment": admitted["environment"],
            "admission_directory": str(source), "admission_evidence": evidence_hashes(source),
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
    for pin in pins:
        require(pin["environment"] == environment, "The suite freeze is stale for the evaluation runtime.")
        require(evidence_hashes(Path(pin["admission_directory"])) == pin["admission_evidence"],
                f"Admission evidence has changed for {pin['case']['case']}.")
    return receipt | {"freeze_id": freeze_id}
