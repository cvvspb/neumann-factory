"""Registered case inputs and the version 1 independent Docker grading contract."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

if __package__:
    from .runner_resources import (
        ACTIVE_BATCH, EVALUATION_FAILURES, SETUP_SECONDS, bind, docker, read_json,
        require, run, write_json,
    )
else:
    from runner_resources import (
        ACTIVE_BATCH, EVALUATION_FAILURES, SETUP_SECONDS, bind, docker, read_json,
        require, run, write_json,
    )


GRADE_SECONDS = 180
# The original contract-1 path retains its grading identity for saved submissions.
LEGACY_GRADER_SHA256 = "5bac98b4c6ab57d76cfd9d002afb6bf2f64fae903c20d429f6e8019b0760e5d3"
SHARED_UPSTREAM = Path(__file__).resolve().parent / "cases" / "_upstream"
TEST_GROUPS = ("fail_to_pass", "pass_to_pass")
BRIEF = "docs/EVALUATION_BRIEF.md"
INITIALIZE = """git config --global --add safe.directory /target-source
git config --global --add safe.directory /target-source/.git
prepare() {
    git init -q "$1"
    git -C "$1" fetch -q --depth=1 --no-tags --no-write-fetch-head file:///target-source "$2"
    git -C "$1" checkout -q --detach "$2"
    test "$(git -C "$1" rev-parse HEAD)" = "$2"
    test "$(git -C "$1" rev-list --count HEAD)" = 1
}
"""
GRADER = INITIALIZE + """prepare /workspace "$1"
shift
if [ -s /submission.patch ] && ! git -C /workspace apply /submission.patch; then
    echo evaluation:candidate-rejected
    exit 0
fi
echo evaluation:setup-ready
cd /workspace
exec "$@"
"""

NATIVE_GRADER = """workspace="$1"
base="$2"
shift 2
cd "$workspace"
git config --global --add safe.directory "$workspace"
test -z "$(git status --porcelain --untracked-files=no)"
head=$(git rev-parse HEAD)
if [ "$head" != "$base" ]; then
    test "$workspace" = /testbed
    test "$(git show -s --format=%s HEAD)" = SWE-bench
    test "$(git show -s --format=%P HEAD)" = "$base"
    test "$(git rev-parse 'HEAD^{tree}')" = "$(git rev-parse "$base^{tree}")"
    git checkout --quiet --detach "$base"
fi
test "$(git rev-parse HEAD)" = "$base"
echo evaluation:setup-ready
exec "$@"
"""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def identity_digest(manifest):
    return sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode())


def inspect_image(pin, platform):
    require(isinstance(pin, str) and re.fullmatch(r"(?:[^\s@]+@)?sha256:[0-9a-f]{64}", pin),
            "Image must be an immutable Docker ID or repository digest.")
    require(isinstance(platform, str) and re.fullmatch(r"linux/(amd64|arm64)(/v[0-9]+)?", platform),
            "Platform must specify linux/amd64 or linux/arm64, with an optional variant.")
    reply = run(["docker", "image", "inspect", pin], timeout=SETUP_SECONDS)
    require(reply.returncode == 0, "Cannot inspect pinned Docker image: " +
            reply.stderr.decode(errors="replace").strip())
    image, = json.loads(reply.stdout)
    os_arch = f"{image['Os']}/{image['Architecture']}"
    actual = os_arch + ("/" + image["Variant"] if image.get("Variant") else "")
    require(platform in (os_arch, actual),
            f"Pinned image platform is {actual}, expected {platform}.")
    digests = {name.removeprefix("docker.io/") for name in (image.get("RepoDigests") or ())}
    require(pin == image["Id"] or pin.removeprefix("docker.io/") in digests,
            f"Docker did not resolve {pin} to the requested immutable image.")
    return image["Id"]


def argv(value):
    return isinstance(value, list) and value and all(
        isinstance(arg, str) and arg and "\0" not in arg for arg in value)


class Case:
    def __init__(self, path):
        config = read_json(path)
        self.path = path
        self.private_paths = []
        self.id = config.get("case")
        require(isinstance(self.id, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", self.id),
                "Case ID must be a single identifier with letters, digits, dashes or underscores.")
        self.title = config.get("title", self.id)
        self.target = config.get("target_commit")
        require(isinstance(self.target, str) and re.fullmatch(r"[0-9a-f]{40}", self.target),
                "Case must provide an exact SHA-1 target commit.")
        self.repository = config.get("target_repository")
        require(isinstance(self.repository, str) and self.repository,
                "Case must identify its target repository.")
        require(isinstance(config.get("target_source"), str) and config["target_source"],
                "Case must provide its prepared target source path.")
        self.source = (path.parent / config["target_source"]).resolve()
        self.platform = config.get("platform")
        self.image_pin = config.get("image")
        self.image_expected = config.get("image_id")
        self.scored = config.get("scored") is True
        self.provenance = config.get("provenance")
        self.config_sha256 = sha256(path.read_bytes())
        self.image = None

        def pinned_file(pin, label, *, shared=False, private=False):
            require(isinstance(pin, dict) and isinstance(pin.get("path"), str),
                    f"Case must provide a path and SHA-256 for its {label}.")
            source = (path.parent / pin["path"]).resolve()
            require(source.is_relative_to(path.parent.resolve())
                    or shared and source.is_relative_to(SHARED_UPSTREAM),
                    f"Case {label} must stay in the case directory or the shared upstream adapter directory.")
            data = source.read_bytes()
            if private:
                self.private_paths.append(source)
            require(data and sha256(data) == pin.get("sha256"), f"Case {label} does not match its pin.")
            return data

        self.image_manifest = None
        if self.scored:
            require(isinstance(self.image_pin, str) and "@sha256:" in self.image_pin
                    and isinstance(self.image_expected, str),
                    "Scored images require a registry manifest digest and image configuration ID.")
            self.image_manifest = pinned_file(config.get("image_manifest"), "image manifest")
            require("sha256:" + sha256(self.image_manifest) == self.image_pin.split("@")[-1]
                    and json.loads(self.image_manifest).get("config", {}).get("digest") == self.image_expected,
                    "The pinned registry manifest must attest the image digest and configuration ID.")
        self.brief = pinned_file(config.get("brief"), "brief")
        self.public_check = pinned_file(config.get("public_check"), "public check")
        require(isinstance(check := json.loads(self.public_check), dict) and argv(check.get("argv")),
                "Public check must declare a nonempty argv array.")
        self.reference = pinned_file(config.get("reference_patch"), "reference patch", private=True)
        grading = config.get("grading")
        require(isinstance(grading, dict) and grading.get("contract") == 1,
                "Case must declare grading contract version 1.")
        self.native = grading.get("native_replay")
        if self.native is not None:
            require(isinstance(self.native, dict)
                    and self.native.get("workspace") in ("/testbed", "/app")
                    and type(self.native.get("timeout_seconds")) is int
                    and self.native["timeout_seconds"] > 0,
                    "Native replay needs a supported workspace and positive grading timeout.")
        require(not self.scored or self.native, "Scored cases require native upstream replay.")
        self.recipe = pinned_file(grading.get("recipe"), "private grading recipe",
                                  shared=bool(self.native), private=True)
        self.recipe_argv = grading.get("argv")
        require(argv(self.recipe_argv), "Grading recipe must declare a nonempty argv array.")
        inputs = grading.get("inputs", {})
        require(isinstance(inputs, dict) and all(
            (self.native or "/" not in key)
            and all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", part) for part in key.split("/"))
            and key.split("/")[0] not in ("recipe", "submission.patch")
            for key in inputs), "Grading input names must be safe paths other than recipe and submission.patch.")
        self.inputs = {
            key: pinned_file(pin, f"grading input {key}", shared=bool(self.native), private=True)
            for key, pin in inputs.items()
        }
        self.criteria = grading.get("criteria")
        require(isinstance(self.criteria, dict) and self.criteria and all(
            key and argv(value) and len(set(value)) == len(value) for key, value in self.criteria.items()
        ), "Each grading criterion must identify at least one distinct required check.")
        self.checks = tuple(dict.fromkeys(check for checks in self.criteria.values() for check in checks))
        self.baseline = grading.get("baseline")
        if self.native:
            require(set(self.criteria) == set(TEST_GROUPS)
                    and len(self.checks) == sum(map(len, self.criteria.values())),
                    "Native replay requires disjoint fail-to-pass and pass-to-pass lists.")
        require(self.native and self.baseline is None
                or isinstance(self.baseline, dict) and self.baseline.keys() == set(self.checks)
                and all(value in ("passed", "failed") for value in self.baseline.values())
                and "failed" in self.baseline.values(),
                "Baseline must declare passed or failed for each check, with at least one failure.")
        self.legacy = grading.get("legacy_submission")
        self.manifest = None

    def validate_environment(self, git):
        require(git(self.source, "rev-parse", "--verify", self.target + "^{commit}").strip().decode()
                == self.target, "Target source does not contain the exact pinned commit.")
        self.image = inspect_image(self.image_pin, self.platform)
        if self.image_expected is not None:
            accepted = {self.image_expected}
            if self.image_manifest:
                accepted.add(self.image_pin.split("@")[-1])
            require(self.image in accepted, "Effective container image ID differs from its pins.")
        self.manifest = {
            "case": self.id, "target_repository": self.repository, "target_commit": self.target,
            "platform": self.platform, "image_id": self.image, "image_pin": self.image_pin,
            "brief_sha256": sha256(self.brief), "reference_patch_sha256": sha256(self.reference),
            "grading": {
                "contract": 1, "grader_sha256": LEGACY_GRADER_SHA256,
                "recipe_sha256": sha256(self.recipe), "argv": self.recipe_argv,
                "inputs": {key: sha256(value) for key, value in self.inputs.items()},
                "criteria": self.criteria, "baseline": self.baseline,
            },
        }
        if self.native:
            self.manifest.update(scored=self.scored, registration_sha256=self.config_sha256,
                                 public_check_sha256=sha256(self.public_check),
                                 provenance=self.provenance)
            if self.image_manifest:
                self.manifest.update(image_config_id=self.image_expected,
                                     image_manifest_sha256=sha256(self.image_manifest))
            self.manifest["grading"].update(
                native_replay=self.native, grader_sha256=sha256(Path(__file__).read_bytes()),
                docker_runner_sha256=sha256(Path(__file__).with_name("runner_resources.py").read_bytes()),
            )

    def saved_identity(self, recorded):
        if recorded == self.manifest:
            return recorded
        if (isinstance(self.legacy, dict) and recorded == self.legacy.get("case")
                and identity_digest(self.manifest) == self.legacy.get("registered_sha256")):
            return recorded
        require(False, "Saved submission belongs to a different grading manifest.")


def result_status(statuses):
    if "failed" in statuses:
        return "failed"
    if all(status == "passed" for status in statuses):
        return "passed"
    return "ungraded"


def observations(stdout, check_names, *, native=False):
    marker = "evaluation:observations "
    records = [line.removeprefix(marker) for line in stdout.splitlines() if line.startswith(marker)]
    if len(records) != 1:
        return {}, "Grading recipe did not emit exactly one observations record.", {}
    try:
        record = json.loads(records[0], parse_constant=lambda value: None)
    except ValueError:
        return {}, "Grading recipe emitted invalid JSON observations.", {}
    if not isinstance(record, dict) or not isinstance(record.get("checks"), dict):
        return {}, "Grading recipe observations did not include a checks object.", {}
    checks = {}
    for name in check_names:
        check = record["checks"].get(name)
        if isinstance(check, dict) and check.get("status") in ("passed", "failed", "ungraded"):
            if native and (check.get("executed") is not True or not check.get("evidence")):
                check = check | {"status": "ungraded"}
            checks[name] = check
    error = record.get("error")
    if error is not None and not isinstance(error, str):
        error = "Grading recipe emitted an invalid infrastructure error."
    return checks, error, record


def grade(case, patch, folder, *, recorded_identity=None):
    folder.mkdir(parents=True, exist_ok=True)
    native = getattr(case, "native", None)
    checks = dict.fromkeys(case.checks, {"status": "ungraded"})
    upstream = {}
    rejected = False
    timings = {}
    try:
        batch = ACTIVE_BATCH.get()
        staging = Path(tempfile.mkdtemp(prefix="grade-", dir=batch.scratch))
        inputs = staging / "inputs"
        inputs.mkdir()
        for name, data in (case.inputs | {"recipe": case.recipe}).items():
            destination = inputs / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)
        submission = staging / "submission.patch"
        submission.write_bytes(patch)
        private = bind(inputs, "/case-inputs") + bind(submission, "/submission.patch")
        if native:
            evidence = folder / "upstream"
            evidence.mkdir()
            process = docker(
                case, folder, "grader", NATIVE_GRADER,
                private + bind(evidence, "/case-evidence", readonly=False),
                native["timeout_seconds"] + SETUP_SECONDS,
                native["workspace"], case.target, *case.recipe_argv, native=True,
            )
        else:
            process = docker(case, folder, "grader", GRADER, private, GRADE_SECONDS,
                             case.target, *case.recipe_argv)
        stdout = (folder / "grader.stdout").read_text(errors="replace")
        if process.get("interrupted"):
            error = "Independent grading was interrupted."
        elif process["timed_out"] or process["exit_code"] != 0:
            error = "The independent Docker grading command did not complete."
        elif "evaluation:candidate-rejected" in stdout.splitlines():
            rejected = True
            error = "The submitted patch did not apply to the target pin."
        elif "evaluation:setup-ready" not in stdout.splitlines():
            error = "The independent grading environment did not initialize."
        else:
            observed, error, upstream = observations(stdout, case.checks, native=bool(native))
            if native:
                for name, observation in observed.items():
                    path = observation.get("evidence")
                    if not isinstance(path, str) or not (folder / path).resolve().is_relative_to(evidence.resolve()) \
                            or not (folder / path).is_file():
                        observation["status"] = "ungraded"
                rejected = upstream.get("candidate_rejected") is True
                resolved = upstream.get("upstream_resolved")
                if type(resolved) is not bool and not rejected and not error:
                    error = "The upstream grader did not supply a resolution verdict."
                elapsed = upstream.get("grading_seconds")
                total = process["elapsed_seconds"]
                if type(elapsed) in (int, float) and total is not None and 0 <= elapsed <= total + 0.001:
                    timings = {"setup_seconds": round(max(0, total - elapsed), 3),
                               "grading_seconds": round(elapsed, 3)}
            checks.update(observed)
    except EVALUATION_FAILURES as exc:
        process = {"timed_out": isinstance(exc, subprocess.TimeoutExpired), "exit_code": None,
                   "elapsed_seconds": None, "error": str(exc)}
        error = str(exc)
    criteria = {
        name: "ungraded" if error else result_status([checks[check]["status"] for check in items])
        for name, items in case.criteria.items()
    }
    status = result_status(list(criteria.values()))
    if native and rejected:
        status = "failed"
    elif native and status == "passed" and upstream.get("upstream_resolved") is not True:
        status = "failed"
    result = {
        "status": status,
        "error": error, "checks": checks, "criteria": criteria, "process": process,
        "submission_sha256": sha256(patch), "case": recorded_identity or case.manifest,
    }
    if native:
        result.update(
            classification="rejected" if rejected else "infrastructure" if status == "ungraded" else status,
            upstream_resolved=upstream.get("upstream_resolved"),
            upstream_evidence=upstream.get("evidence"),
            timings={"setup_seconds": None, "grading_seconds": None} | timings,
            group_counts={
                group: {"passed": sum(checks[name]["status"] == "passed" for name in names),
                        "required": len(names)}
                for group, names in case.criteria.items()
            },
        )
    if recorded_identity and recorded_identity != case.manifest:
        result["registered_grading_identity"] = case.manifest
    write_json(folder / "grade.json", result)
    return result


def calibrate(case, folder):
    native = getattr(case, "native", None)
    starting = grade(case, b"", folder / "baseline")
    known = grade(case, case.reference, folder / "reference")
    expected = dict.fromkeys(case.checks, "passed")
    baseline = {key: check["status"] for key, check in starting["checks"].items()}
    observed_reference = {key: check["status"] for key, check in known["checks"].items()}
    expected_baseline = case.baseline
    passed = (starting["status"] == "failed" and baseline == expected_baseline
              and known["status"] == "passed" and observed_reference == expected)
    if native:
        named_baseline = (
            all(status in ("passed", "failed") for status in baseline.values())
            and any(baseline[name] == "failed" for name in case.criteria["fail_to_pass"])
            and all(baseline[name] == "passed" for name in case.criteria["pass_to_pass"])
        )
        passed = (
            starting["status"] == "failed" and starting["upstream_resolved"] is False
            and named_baseline and (expected_baseline is None or baseline == expected_baseline)
            and known["status"] == "passed" and observed_reference == expected
            and all(value is not None for replay in (starting, known) for value in replay["timings"].values())
        )
    result = {"passed": passed, "case": case.manifest, "baseline": starting["status"],
              "reference": known["status"], "criteria": case.criteria,
              "expected_baseline": case.baseline}
    if native:
        result.update(observed_baseline=baseline, observed_reference=observed_reference,
                      timings={"baseline": starting["timings"], "reference": known["timings"]})
    write_json(folder / "calibration.json", result)
    return result


def regrade(case, folder, path):
    saved = read_json(path.with_name("submission.json"))
    patch = path.read_bytes()
    identity = case.saved_identity(saved.get("case"))
    require(saved.get("sha256") == sha256(patch), "Saved submission does not match its recorded SHA-256.")
    return grade(case, patch, folder, recorded_identity=identity)
