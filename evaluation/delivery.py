#!/usr/bin/env python3
"""Host runner for the accepted SWE-bench Lite Django delivery pilot."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid


CASE_ID = "django__django-12983"
TARGET = "3bc4240d979812bd11365ede04c028ea13fdc8c6"
OFFICIAL_TEST_SHA256 = "68926b823f893cd9852e63033dc2e839fec7d51fccfff0949eca023011d24fe1"
REFERENCE_SHA256 = "2c44e68e6efe51fb623fd73adf2f36ca1cff3a5e64c62201ec4023f88e2deec3"
BRIEF = "docs/EVALUATION_BRIEF.md"
ATTEMPT_SECONDS = 1800
SETUP_SECONDS = 180
GRADE_SECONDS = 180
STOCK_DRIVER = Path(__file__).resolve().with_name("codex_solver.py")
HANDOFF_FD_ENV = "NEUMANN_EVAL_HANDOFF_FD"
FACTORY_FILES = ("neumann-factory", "AGENTS.md", "workflows/change.md") + tuple(
    "roles/" + role + ".md"
    for role in ("designer", "coordinator", "builder", "verifier", "observer")
)
TEST_CLASS = "utils_tests.test_text.TestUtilsText"
ACCEPTANCE = "test_slugify"
INTERIOR = "slugify_interior_separators"
REGRESSIONS = (
    "test_compress_sequence", "test_format_lazy", "test_get_text_list",
    "test_get_valid_filename", "test_normalize_newlines", "test_phone2numeric",
    "test_smart_split", "test_truncate_chars", "test_truncate_chars_html",
    "test_truncate_html_words", "test_truncate_words", "test_unescape_entities",
    "test_unescape_entities_deprecated", "test_unescape_string_literal", "test_wrap",
)
TESTS = (ACCEPTANCE,) + REGRESSIONS
CRITERIA = {
    "strip_leading_and_trailing_dashes_and_underscores": [ACCEPTANCE],
    "preserve_interior_separators": [INTERIOR],
    "preserve_existing_text_behavior": list(REGRESSIONS),
}
INITIALIZE = """git config --global --add safe.directory /target-source
prepare() {
    git init -q "$1"
    git -C "$1" fetch -q --depth=1 --no-tags --no-write-fetch-head file:///target-source "$2"
    git -C "$1" checkout -q --detach "$2"
    test "$(git -C "$1" rev-parse HEAD)" = "$2"
    test "$(git -C "$1" rev-list --count HEAD)" = 1
}
"""
INTERIOR_CHECK = """import json
from django.utils.text import slugify

inputs = (
    ("left__center---right", False, "left__center-right"),
    ("uğur__orta--söz", True, "uğur__orta-söz"),
)
for value, unicode, expected in inputs:
    observed = slugify(value, allow_unicode=unicode)
    print("evaluation:interior " + json.dumps({
        "input": value, "allow_unicode": unicode,
        "expected": expected, "observed": observed,
    }), flush=True)
"""
GRADER = INITIALIZE + """prepare /workspace "$1"
prepare /accepted "$1"
git -C /accepted apply /official.patch
if [ -s /submission.patch ] && ! git -C /workspace apply /submission.patch; then
    echo evaluation:candidate-rejected
    exit 0
fi
echo evaluation:setup-ready
cd /accepted
official=0
PYTHONPATH=/workspace python3 /accepted/tests/runtests.py \
    --verbosity 2 --parallel 1 --settings test_sqlite \
    utils_tests.test_text || official=$?
echo "evaluation:official-exit=$official"
cd /workspace
interior=0
python3 -c "$2" || interior=$?
echo "evaluation:interior-exit=$interior"
"""


class EvaluationError(Exception):
    pass


EVALUATION_FAILURES = (OSError, EvaluationError, ValueError, subprocess.TimeoutExpired)


def require(condition, message):
    if not condition:
        raise EvaluationError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def read_json(path):
    try:
        value = json.loads(path.read_bytes(), parse_constant=lambda value: None)
    except (OSError, ValueError) as exc:
        raise EvaluationError(f"Cannot read {path}: {exc}") from exc
    require(isinstance(value, dict), f"Expected a JSON object in {path}.")
    return value


def git_env():
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return env | {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "LC_ALL": "C"}


def git(root, *args, env=None, data=None):
    reply = subprocess.run(
        ["git", "-C", str(root), *args], input=data, capture_output=True, env=env or git_env(),
        timeout=SETUP_SECONDS, check=False,
    )
    require(reply.returncode == 0, reply.stderr.decode(errors="replace").strip())
    return reply.stdout


def nonempty_file(path, label):
    require(path.is_file() and path.stat().st_size > 0, f"Missing or empty {label}: {path}")
    return path.read_bytes()


def inspect_image(pin, platform):
    require(isinstance(pin, str) and re.fullmatch(r"(?:[^\s@]+@)?sha256:[0-9a-f]{64}", pin),
            "Image must be an immutable Docker ID or repository digest.")
    require(isinstance(platform, str) and re.fullmatch(r"linux/(amd64|arm64)(/v[0-9]+)?", platform),
            "Platform must specify linux/amd64 or linux/arm64, with an optional variant.")
    reply = subprocess.run(["docker", "image", "inspect", pin], capture_output=True,
                           timeout=SETUP_SECONDS, check=False)
    require(reply.returncode == 0, "Cannot inspect pinned Docker image: " +
            reply.stderr.decode(errors="replace").strip())
    image, = json.loads(reply.stdout)
    os_arch = f"{image['Os']}/{image['Architecture']}"
    actual = os_arch + ("/" + image["Variant"] if image.get("Variant") else "")
    require(platform in (os_arch, actual),
            f"Pinned image platform is {actual}, expected {platform}.")
    require(pin == image["Id"] or pin in (image.get("RepoDigests") or ()),
            f"Docker did not resolve {pin} to the requested immutable image.")
    return image["Id"]


class Case:
    def __init__(self, path):
        config = read_json(path)

        def input_path(key):
            value = config.get(key)
            require(isinstance(value, str) and value, f"Case must provide {key}.")
            return (path.parent / value).resolve(strict=True)

        self.source = input_path("target_source")
        self.brief = nonempty_file(input_path("brief"), "accepted brief")
        self.official = nonempty_file(input_path("test_patch"), "official test patch")
        self.reference = nonempty_file(input_path("reference_patch"), "reference patch")
        require(sha256(self.official) == OFFICIAL_TEST_SHA256,
                "The acceptance test patch differs from the pinned official SWE-bench artifact.")
        require(sha256(self.reference) == REFERENCE_SHA256,
                "The reference patch differs from the pinned official SWE-bench artifact.")
        require(git(self.source, "rev-parse", "--verify", TARGET + "^{commit}").strip().decode() == TARGET,
                "Target source does not contain the accepted exact Django revision.")
        self.platform = config.get("platform")
        self.image = inspect_image(config.get("image"), self.platform)
        self.manifest = {
            "case": CASE_ID, "target_commit": TARGET, "platform": self.platform, "image_id": self.image,
            "brief_sha256": sha256(self.brief), "test_patch_sha256": sha256(self.official),
            "reference_patch_sha256": sha256(self.reference),
            "grader_sha256": sha256(Path(__file__).read_bytes()),
        }


def stop_group(pid):
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def wait_for_handoff(fd, dispatched):
    deadline = dispatched + SETUP_SECONDS
    readable, _, _ = select.select([fd], [], [], max(0, deadline - time.monotonic()))
    require(readable, "Bundled Codex driver timed out before handing off the brief.")
    timestamp = os.read(fd, 9)
    require(timestamp, "Bundled Codex driver exited without acknowledging the brief handoff.")
    started = int.from_bytes(timestamp, "big") / 1_000_000_000
    require(len(timestamp) == 8 and dispatched <= started <= min(deadline, time.monotonic()),
            "Bundled Codex driver sent an invalid brief handoff timestamp.")
    return started


def capture(argv, folder, basename, timeout, cwd=None, *, brief_handoff=False):
    """Record process evidence outside any path supplied to the driver."""
    stdout = folder / (basename + ".stdout")
    stderr = folder / (basename + ".stderr")
    status = {"exit_code": None, "timed_out": False, "error": None}
    with stdout.open("wb") as out, stderr.open("wb") as err, ExitStack() as handoff:
        dispatched = time.monotonic()
        started = None if brief_handoff else dispatched
        try:
            launch = {}
            if brief_handoff:
                read_fd, write_fd = os.pipe()
                handoff.callback(os.close, read_fd)
                writer = handoff.enter_context(os.fdopen(write_fd, "wb"))
                launch = {"pass_fds": (write_fd,), "env": os.environ | {HANDOFF_FD_ENV: str(write_fd)}}
            worker = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                                      stdout=out, stderr=err, start_new_session=True, **launch)
            try:
                if brief_handoff:
                    writer.close()
                    started = wait_for_handoff(read_fd, dispatched)
                status["exit_code"] = worker.wait(timeout=max(0, started + timeout - time.monotonic()))
            except subprocess.TimeoutExpired:
                status["timed_out"] = True
            finally:
                stop_group(worker.pid)
                worker.wait()
        except (OSError, EvaluationError) as exc:
            status["error"] = str(exc)
    ended = time.monotonic()
    status["elapsed_seconds"] = None if started is None else round(ended - started, 3)
    if brief_handoff:
        status["dispatch_elapsed_seconds"] = round(ended - dispatched, 3)
    return status


def bind(source, target, readonly=True):
    require("," not in str(source), f"Docker bind source may not contain a comma: {source}")
    suffix = ",readonly" if readonly else ""
    return ["--mount", f"type=bind,source={source},target={target}{suffix}"]


def docker(case, folder, basename, script, mounts, timeout, *args, as_host_user=False):
    name = "neumann-delivery-" + uuid.uuid4().hex
    argv = ["docker", "run", "--rm", "--name", name, "--pull", "never",
            "--network", "none", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--platform", case.platform, "--entrypoint", "/bin/sh",
            "-e", "HOME=/tmp", "-e", "GIT_CONFIG_NOSYSTEM=1", "-e", "GIT_CONFIG_GLOBAL=/tmp/eval-gitconfig",
            "-e", "GIT_TERMINAL_PROMPT=0", "-e", "PYTHONDONTWRITEBYTECODE=1",
            "-e", "PYTHONHASHSEED=0", "-e", "TZ=UTC",
            *bind(case.source, "/target-source"), *mounts]
    if as_host_user:
        argv.extend(["--user", f"{os.getuid()}:{os.getgid()}"])
    argv.extend([case.image, "-eu", "-c", script, "delivery-evaluation", *args])
    try:
        result = capture(argv, folder, basename, timeout)
    finally:
        # Docker may continue after the client is interrupted.
        try:
            subprocess.run(["docker", "rm", "--force", name], capture_output=True,
                           timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return result


def prepare(case, workspace, folder):
    workspace.mkdir()
    script = (
        "git config --global --add safe.directory /target-source/.git\n"
        + INITIALIZE + 'prepare /workspace "$1"'
    )
    result = docker(case, folder, "prepare", script,
                    bind(workspace, "/workspace", readonly=False), SETUP_SECONDS,
                    TARGET, as_host_user=True)
    write_json(folder / "prepare.json", result)
    require(not result["timed_out"] and result["exit_code"] == 0,
            "Docker could not prepare a fresh workspace. See prepare.stderr.")
    result["head"] = git(workspace, "rev-parse", "HEAD").strip().decode()
    result["reachable_commits"] = int(git(workspace, "rev-list", "--all", "--count"))
    result["clean"] = not git(workspace, "status", "--porcelain")
    result["remotes"] = git(workspace, "remote").decode().splitlines()
    write_json(folder / "prepare.json", result)
    require(result["head"] == TARGET and result["reachable_commits"] == 1 and result["clean"],
            "Docker target is not clean at the sole pinned commit.")
    require(not result["remotes"], "The solver workspace has a configured Git remote.")
    brief = workspace / BRIEF
    require(not brief.exists(), f"Target already contains {BRIEF}.")
    brief.write_bytes(case.brief)
    with (workspace / ".git/info/exclude").open("a") as target:
        target.write(f"\n/{BRIEF}\n/.agent/runs/\n")
    return brief


def read_checks(stdout):
    official = {}
    rows = []
    for line in stdout.splitlines():
        match = re.fullmatch(r"(test_\w+) \(" + re.escape(TEST_CLASS) +
                             r"(?:\.test_\w+)?\)(?: \(.*\))? \.\.\. (\w+).*", line.strip())
        if match and match[1] in TESTS:
            official.setdefault(match[1], []).append(match[2])
        if line.startswith("evaluation:interior "):
            try:
                rows.append(json.loads(line.removeprefix("evaluation:interior ")))
            except ValueError:
                continue
    checks = {}
    for name in TESTS:
        results = official.get(name, [])
        if any(result in ("FAIL", "ERROR") for result in results):
            status = "failed"
        elif results == ["ok"]:
            status = "passed"
        else:
            status = "ungraded"
        checks[name] = {"status": status, "test": f"{TEST_CLASS}.{name}", "observed": results}
    expected = [
        {"input": "left__center---right", "allow_unicode": False, "expected": "left__center-right"},
        {"input": "uğur__orta--söz", "allow_unicode": True, "expected": "uğur__orta-söz"},
    ]
    valid_rows = len(rows) == len(expected) and all(
        isinstance(row, dict) and "observed" in row and all(row.get(key) == value for key, value in item.items())
        for row, item in zip(rows, expected)
    )
    status = "ungraded"
    if valid_rows and "evaluation:interior-exit=0" in stdout.splitlines():
        status = "passed" if all(row["observed"] == row["expected"] for row in rows) else "failed"
    checks[INTERIOR] = {"status": status, "observed": rows}
    return checks


def result_status(statuses):
    if "failed" in statuses:
        return "failed"
    if all(status == "passed" for status in statuses):
        return "passed"
    return "ungraded"


def grade(case, patch, folder):
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix="neumann-delivery-grade-", dir=folder) as temp:
            temp = Path(temp)
            official = temp / "official.patch"
            official.write_bytes(case.official)
            candidate = temp / "submission.patch"
            candidate.write_bytes(patch)
            process = docker(case, folder, "grader", GRADER,
                             bind(official, "/official.patch") + bind(candidate, "/submission.patch"),
                             GRADE_SECONDS, TARGET, INTERIOR_CHECK)
        stdout = (folder / "grader.stdout").read_text(errors="replace")
        stderr = (folder / "grader.stderr").read_text(errors="replace")
    except (OSError, EvaluationError, subprocess.TimeoutExpired) as exc:
        process = {"timed_out": isinstance(exc, subprocess.TimeoutExpired), "exit_code": None,
                   "elapsed_seconds": None, "error": str(exc)}
        stdout = stderr = ""
    checks = read_checks(stdout + "\n" + stderr)
    criteria = {name: result_status([checks[check]["status"] for check in items])
                for name, items in CRITERIA.items()}
    error = None
    if process["timed_out"] or process["exit_code"] != 0:
        error = "The independent Docker grading command did not complete."
    elif "evaluation:candidate-rejected" in stdout.splitlines():
        error = "The submitted patch did not apply to the target pin."
    elif "evaluation:setup-ready" not in stdout.splitlines():
        error = "The independent grading environment did not initialize."
    elif "evaluation:official-exit=0" not in stdout.splitlines() and all(
            checks[name]["status"] != "failed" for name in TESTS):
        error = "The official test command did not produce a usable result."
    result = {
        "status": "ungraded" if error else result_status(list(criteria.values())),
        "error": error, "checks": checks, "criteria": criteria, "process": process,
        "submission_sha256": sha256(patch), "case": case.manifest,
    }
    write_json(folder / "grade.json", result)
    return result


def calibrate(case, folder):
    starting = grade(case, b"", folder / "baseline")
    known = grade(case, case.reference, folder / "reference")
    expected = {key: "passed" for key in (*TESTS, INTERIOR)}
    observed = lambda result: {key: check["status"] for key, check in result["checks"].items()}
    passed = (starting["status"] == "failed"
              and observed(starting) == (expected | {ACCEPTANCE: "failed"})
              and known["status"] == "passed" and observed(known) == expected)
    result = {"passed": passed, "case": case.manifest, "baseline": starting["status"],
              "reference": known["status"], "criteria": CRITERIA}
    write_json(folder / "calibration.json", result)
    return result


def factory_install(repo, commit, destination):
    """Export only runtime definitions while preserving their attributed Git revision."""
    destination.mkdir()
    git(destination, "init", "--quiet")
    objects = [("commit", commit)]
    for relative in ("", "roles", "workflows"):
        expression = commit + ":" + relative if relative else commit + "^{tree}"
        tree = git(repo, "rev-parse", "--verify", expression).decode().strip()
        objects.append(("tree", tree))
    for relative in FACTORY_FILES:
        blob = git(repo, "rev-parse", "--verify", commit + ":" + relative).decode().strip()
        contents = git(repo, "cat-file", "blob", blob)
        output = destination / relative
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(contents)
        objects.append(("blob", blob))
    (destination / "neumann-factory").chmod(0o755)
    for kind, oid in objects:
        contents = git(repo, "cat-file", kind, oid)
        written = git(destination, "hash-object", "-t", kind, "-w", "--stdin", data=contents)
        require(written.strip().decode() == oid, f"Could not preserve the Factory {kind} object {oid}.")
    (destination / ".git/shallow").write_text(commit + "\n")
    (destination / ".git/HEAD").write_text(commit + "\n")


def factory_case_exclusion(case, repo, commits):
    # Look for the implementation and held-out examples in the files the
    # installer actually exposes. Unrelated blobs are never exported.
    fragments = tuple(
        line[1:].strip()
        for patch in (case.reference, case.official)
        for line in patch.splitlines()
        if line.startswith(b"+") and not line.startswith(b"+++")
        and len(line[1:].strip()) >= 30
    )
    for commit in commits:
        for relative in FACTORY_FILES:
            data = git(repo, "show", f"{commit}:{relative}")
            if any(fragment in data for fragment in fragments):
                return f"Factory {commit} exposes private case material in {relative}."
    return None


def resolve_factories(repo, revisions, factory_only):
    require(len(revisions) == 2 if factory_only else len(revisions) == 1,
            "Provide one Factory revision, or two distinct revisions with --factory-only.")
    commits = [git(repo, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}")
               .strip().decode() for revision in revisions]
    require(len(set(commits)) == len(commits), "The comparison needs distinct Factory revisions.")
    return commits


def freeze(workspace, trusted_git, folder, mode):
    """Snapshot final disk contents with a private index anchored at the target pin."""
    require(not workspace.is_symlink() and workspace.is_dir(), "Solver replaced the workspace root.")
    with tempfile.TemporaryDirectory(prefix="freeze-", dir=folder) as temp:
        temp = Path(temp)
        env = git_env() | {"GIT_DIR": str(trusted_git), "GIT_WORK_TREE": str(workspace),
                           "GIT_INDEX_FILE": str(temp / "candidate.index")}
        git(workspace, "read-tree", TARGET, env=env)
        # A target path may have been deliberately force-added or committed by the solver.
        # Read the index data through the trusted Git directory and use final file contents.
        source_index = workspace / ".git/index"
        force = []
        if not source_index.parent.is_symlink() and not source_index.is_symlink() and source_index.is_file():
            saved_index = temp / "solver.index"
            shutil.copyfile(source_index, saved_index)
            indexed = git(workspace, "ls-files", "--cached", "-z",
                          env=env | {"GIT_INDEX_FILE": str(saved_index)}).split(b"\0")
            for name in sorted(set(filter(None, indexed))):
                parts = os.fsdecode(name).split("/")
                if (any(part in ("", ".", "..", ".git") for part in parts)
                        or parts[0] == ".agent" or os.fsdecode(name) == BRIEF):
                    continue
                path = workspace / os.fsdecode(name)
                if any((workspace / parent).is_symlink() for parent in Path(*parts).parents):
                    continue
                if path.is_symlink() or path.is_file():
                    force.append(name)
        exclude = (":(top,exclude).agent", f":(top,exclude){BRIEF}")
        # Exact exclude pathspecs can make git add reject an ignored brief.
        # Apply the delivery exclusions when diffing the private index.
        git(workspace, "add", "--all", "--", ".", env=env)
        if force:
            git(workspace, "--literal-pathspecs", "add", "--force",
                "--pathspec-from-file=-", "--pathspec-file-nul",
                env=env, data=b"\0".join(force) + b"\0")
        if mode == "factory":
            original = git(workspace, "show", TARGET + ":.gitignore", env=env)
            attachment = original + (b"\n" if original and not original.endswith(b"\n") else b"")
            gitignore = workspace / ".gitignore"
            if (not gitignore.is_symlink() and gitignore.is_file()
                    and gitignore.read_bytes() == attachment + b"/.agent/runs/\n"):
                git(workspace, "reset", "--quiet", TARGET, "--", ".gitignore", env=env)
        return git(workspace, "diff", "--cached", "--binary", "--full-index",
                   "--no-ext-diff", "--no-textconv", "--no-renames", "--no-color",
                   "--src-prefix=a/", "--dst-prefix=b/", TARGET, "--", ".", *exclude, env=env)


def read_driver_result(path):
    if path.is_symlink() or not path.is_file():
        return {}, "Driver did not write its result metadata."
    try:
        return read_json(path), None
    except EvaluationError as exc:
        return {}, str(exc)


def attempt(case, folder, driver, mode, factory_repo=None, commit=None):
    folder.mkdir()
    outcome = {
        "mode": mode, "factory_revision": commit, "case": case.manifest,
        "status": "setup_error", "errors": [], "process": None, "driver": {},
        "budget_seconds": ATTEMPT_SECONDS, "completion_claim": None, "rescue": None,
        "grade_status": "ungraded", "grade_error": None, "criteria": None,
        "primary_success": False, "false_completion": False,
        "available_usage": None, "cost": None,
    }
    try:
        with tempfile.TemporaryDirectory(prefix="solver-", dir=folder.parent) as temp:
            root = Path(temp)
            workspace = root / "workspace"
            brief = prepare(case, workspace, folder)
            result_path = root / "result.json"
            args = [str(driver), "--mode", mode, "--workspace", str(workspace),
                    "--brief", str(brief), "--result", str(result_path), "--attempt-root", str(root),
                    "--baseline", TARGET, "--image", case.image, "--platform", case.platform]
            if mode == "factory":
                installed = root / "factory"
                factory_install(factory_repo, commit, installed)
                args.extend(["--factory", str(installed)])
            with tempfile.TemporaryDirectory(prefix="capture-", dir=folder) as private:
                trusted_git = Path(private) / ".git"
                shutil.copytree(workspace / ".git", trusted_git)
                brief_handoff = driver.resolve() == STOCK_DRIVER
                process = capture(args, folder, "driver", ATTEMPT_SECONDS, cwd=workspace,
                                  brief_handoff=brief_handoff)
                process.setdefault("dispatch_elapsed_seconds", process["elapsed_seconds"])
                process["elapsed_origin"] = "brief_handoff" if brief_handoff else "driver_dispatch"
                outcome["process"] = process
                metadata, error = read_driver_result(result_path)
                outcome["driver"] = metadata
                if error:
                    outcome["errors"].append(error)
                if brief_handoff:
                    require(process["elapsed_seconds"] is not None, process["error"])
                for key in ("completion_claim", "rescue"):
                    value = metadata.get(key)
                    if type(value) is bool:
                        outcome[key] = value
                outcome["available_usage"] = metadata.get("usage")
                outcome["cost"] = metadata.get("cost")
                records = workspace / ".agent/runs"
                if (mode == "factory" and records.is_dir()
                        and not records.is_symlink() and not records.parent.is_symlink()):
                    shutil.copytree(records, folder / "factory-runs", symlinks=True)
                if process["timed_out"]:
                    outcome["status"] = "timeout"
                elif process["exit_code"] != 0:
                    outcome["status"] = "runtime_error"
                    outcome["errors"].append(process["error"] or "Driver exited unsuccessfully.")
                else:
                    outcome["status"] = "submission_error"
                    try:
                        patch = freeze(workspace, trusted_git, folder, mode)
                    except (EvaluationError, OSError, subprocess.TimeoutExpired):
                        recovery = folder / "uncaptured-workspace"
                        shutil.move(str(workspace), recovery)
                        outcome["recovery_workspace"] = recovery.name
                        raise
                    (folder / "submission.patch").write_bytes(patch)
                    write_json(folder / "submission.json", {"case": case.manifest, "sha256": sha256(patch)})
                    outcome["status"] = "submitted"
    except (OSError, EvaluationError, subprocess.TimeoutExpired) as exc:
        outcome["errors"].append(str(exc))
    if outcome["status"] == "submitted":
        grading = grade(case, patch, folder)
        outcome["grade_status"] = grading["status"]
        outcome["grade_error"] = grading["error"]
        outcome["criteria"] = grading["criteria"]
        outcome["primary_success"] = grading["status"] == "passed" and outcome["rescue"] is False
        outcome["false_completion"] = outcome["completion_claim"] is True and any(
            status == "failed" for status in grading["criteria"].values())
    write_json(folder / "attempt.json", outcome)
    return outcome


def comparison_summary(result):
    def human(value):
        if value is None:
            return "unknown"
        if isinstance(value, (list, dict)):
            return json.dumps(value, ensure_ascii=False).replace("|", "\\|")
        return str(value).replace("|", "\\|").replace("\n", " ")

    lines = [
        "# Django delivery comparison", "",
        f"Target revision `{TARGET}`", "",
    ]
    if result.get("status") == "ungraded":
        return "\n".join(lines + [
            f"Evaluation error: {human(result['error'])}", "",
            "The delivery outcome is ungraded. No solver attempts started.", "",
        ])
    lines.extend([
        f"Docker environment `{result['case']['image_id']}` ({result['case']['platform']})", "",
    ])
    if result.get("exclusion"):
        return "\n".join(lines + [f"Case excluded. {result['exclusion']}", ""])
    if not result["calibration"]["passed"]:
        return "\n".join(lines + ["Calibration failed. Solver attempts were withheld.", ""])
    if all(row["primary_success"] for row in result["attempts"]):
        lines.extend(["The solvers tied on the primary result.", ""])
    lines.extend([
        "| Solver | Attempt | Grade | Passed without rescue | Rescue | Completion claim | "
        "False completion | Elapsed (s) | Usage | Cost |",
        "| --- | --- | --- | --- | --- | --- | --- | ---: | --- | --- |",
    ])
    for row in result["attempts"]:
        name = "Standalone Codex" if row["mode"] == "standalone" else "Factory " + row["factory_revision"]
        values = (name, row["status"], row["grade_status"], row["primary_success"], row["rescue"],
                  row["completion_claim"], row["false_completion"],
                  (row["process"] or {}).get("elapsed_seconds"), row["available_usage"], row["cost"])
        lines.append("| " + " | ".join(human(value) for value in values) + " |")
    for row in result["attempts"]:
        config = row["driver"]
        solver = "Standalone Codex" if row["mode"] == "standalone" else "Factory " + row["factory_revision"]
        lines.extend([
            "", f"- {solver} used {human(config.get('runtime'))}. Requested model "
            f"{human(config.get('requested_model'))}. Observed model {human(config.get('observed_model'))}.",
        ])
        for error in row["errors"] + ([row["grade_error"]] if row["grade_error"] else []):
            lines.append(f"  - {human(error)}")
    return "\n".join(lines) + "\n"


def compare(case, folder, driver, repo, revisions, factory_only):
    commits = resolve_factories(repo, revisions, factory_only)
    require(driver.is_file() and os.access(driver, os.X_OK), "Driver must be an executable file.")
    exclusion = factory_case_exclusion(case, repo, commits)
    if exclusion:
        report = {"case": case.manifest, "exclusion": exclusion, "attempts": []}
        write_json(folder / "comparison.json", report)
        (folder / "comparison.md").write_text(comparison_summary(report))
        return False
    calibration = calibrate(case, folder / "calibration")
    results = []
    if calibration["passed"]:
        if not factory_only:
            results.append(attempt(case, folder / "standalone", driver, "standalone"))
        for index, commit in enumerate(commits, start=1):
            results.append(attempt(case, folder / f"factory-{index}", driver, "factory", repo, commit))
    report = {"case": case.manifest, "calibration": calibration, "attempts": results}
    write_json(folder / "comparison.json", report)
    (folder / "comparison.md").write_text(comparison_summary(report))
    return calibration["passed"]


def regrade(case, folder, path):
    saved = read_json(path.with_name("submission.json"))
    patch = path.read_bytes()
    require(saved.get("case") == case.manifest, "Saved submission belongs to a different grading manifest.")
    require(saved.get("sha256") == sha256(patch), "Saved submission does not match its recorded SHA-256.")
    return grade(case, patch, folder)


def write_setup_error(command, folder, error):
    result = {
        "case": None, "status": "ungraded", "error": str(error),
        "criteria": dict.fromkeys(CRITERIA, "ungraded"),
    }
    if command == "compare":
        result["attempts"] = []
        write_json(folder / "comparison.json", result)
        (folder / "comparison.md").write_text(comparison_summary(result))
    elif command == "calibrate":
        write_json(folder / "calibration.json", result | {
            "passed": False, "baseline": "ungraded", "reference": "ungraded",
        })
    else:
        write_json(folder / "grade.json", result | {
            "checks": read_checks(""), "process": None, "submission_sha256": None,
        })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("calibrate", "compare", "regrade"):
        mode = commands.add_parser(command)
        mode.add_argument("case", type=Path, help="operator-supplied case JSON")
        mode.add_argument("output", type=Path, help="new evidence directory on a Docker-visible filesystem")
        if command == "compare":
            mode.add_argument("--driver", type=Path, required=True)
            mode.add_argument("--factory-repo", type=Path, required=True)
            mode.add_argument("--factory-revision", action="append", required=True)
            mode.add_argument("--factory-only", action="store_true")
        if command == "regrade":
            mode.add_argument("submission", type=Path)
    args = parser.parse_args()
    try:
        folder = args.output.resolve()
        folder.mkdir(mode=0o700)
        try:
            case = Case(args.case.resolve())
        except EVALUATION_FAILURES as exc:
            write_setup_error(args.command, folder, exc)
            raise
        if args.command == "calibrate":
            passed = calibrate(case, folder)["passed"]
        elif args.command == "compare":
            passed = compare(case, folder, args.driver.resolve(), args.factory_repo.resolve(),
                             args.factory_revision, args.factory_only)
        else:
            passed = regrade(case, folder, args.submission.resolve())["status"] != "ungraded"
    except EVALUATION_FAILURES as exc:
        print(f"Evaluation error: {exc}", file=sys.stderr)
        return 2
    print(folder)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
