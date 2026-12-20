#!/usr/bin/env python3
"""Run a local batch of registered accepted-delivery evaluations."""

import argparse
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

if __package__:
    from . import pilot
    from .grading import BRIEF, INITIALIZE, Case, calibrate, grade, regrade, sha256
    from .runtime_evidence import (
        PUBLIC_ISOLATION, collect_runtime, evidence_ready, probe_requests, report_handoff, runtime_probe_marker, runtime_probe_proved, session_id,
        verify_runtime_records,
    )
    from .runner_resources import (
        ACTIVE_BATCH, BATCH_ENV, EVALUATION_FAILURES, PUBLIC_CHECK_ENV, SETUP_SECONDS,
        Batch, EvaluationError, Interrupted, bind, capture, docker, docker_owner, read_json, require, run, write_json,
    )
else:
    import pilot
    from grading import BRIEF, INITIALIZE, Case, calibrate, grade, regrade, sha256
    from runtime_evidence import (
        PUBLIC_ISOLATION, collect_runtime, evidence_ready, probe_requests, report_handoff, runtime_probe_marker, runtime_probe_proved, session_id,
        verify_runtime_records,
    )
    from runner_resources import (
        ACTIVE_BATCH, BATCH_ENV, EVALUATION_FAILURES, PUBLIC_CHECK_ENV, SETUP_SECONDS,
        Batch, EvaluationError, Interrupted, bind, capture, docker, docker_owner, read_json, require, run, write_json,
    )


ATTEMPT_SECONDS = 1800
CUTOVER_CASE = "django__django-11400"
NATIVE_BASELINE = "740742755ec69a6d1bb3ee5b7986a2594e794dfd"
STOCK_DRIVER = Path(__file__).resolve().with_name("codex_solver.py")
REGISTRY = Path(__file__).resolve().with_name("cases")
DEFAULT_CONFIG = Path(__file__).resolve().with_name("config.json")
LEGACY_FACTORY_FILES = ("neumann-factory", "AGENTS.md", "workflows/change.md") + tuple(
    "roles/" + role + ".md"
    for role in ("designer", "coordinator", "builder", "verifier", "observer")
)
MODULAR_FACTORY_FILES = LEGACY_FACTORY_FILES + tuple(
    f"neumann_factory/{module}.py"
    for module in ("__init__", "common", "project", "role", "run", "session", "evidence", "tracing", "claude")
)
FEEDBACK_FACTORY_FILES = ("neumann_factory/feedback.py", "neumann_factory/feedback_hosts.py")
BASELINE_FACTORY_FILES = MODULAR_FACTORY_FILES + FEEDBACK_FACTORY_FILES
FACTORY_FILES = BASELINE_FACTORY_FILES + ("neumann_factory/codex.py",)


def git_env():
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    return env | {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "LC_ALL": "C"}


def git(root, *args, env=None, data=None):
    reply = run(["git", "-C", str(root), *args], input=data, env=env or git_env(),
                timeout=SETUP_SECONDS)
    require(reply.returncode == 0, reply.stderr.decode(errors="replace").strip())
    return reply.stdout


def prepare(case, workspace, folder):
    workspace.mkdir()
    # The pinned Ansible images have Git versions that always write FETCH_HEAD.
    initialize = INITIALIZE.replace(" --no-write-fetch-head", "")
    result = docker(case, folder, "prepare", initialize + 'prepare /workspace "$1"\nrm -f /workspace/.git/FETCH_HEAD',
                    bind(workspace, "/workspace", readonly=False), SETUP_SECONDS,
                    case.target, as_host_user=True)
    write_json(folder / "prepare.json", result)
    require(not result["timed_out"] and result["exit_code"] == 0,
            "Docker could not prepare a fresh workspace. See prepare.stderr.")
    result["head"] = git(workspace, "rev-parse", "HEAD").strip().decode()
    result["reachable_commits"] = int(git(workspace, "rev-list", "--all", "--count"))
    result["clean"] = not git(workspace, "status", "--porcelain")
    result["remotes"] = git(workspace, "remote").decode().splitlines()
    write_json(folder / "prepare.json", result)
    require(result["head"] == case.target and result["reachable_commits"] == 1 and result["clean"],
            "Docker target is not clean at the sole pinned commit.")
    require(not result["remotes"], "The solver workspace has a configured Git remote.")
    brief = workspace / BRIEF
    require(not brief.exists(), f"Target already contains {BRIEF}.")
    brief.parent.mkdir(parents=True, exist_ok=True)
    brief.write_bytes(case.brief)
    with (workspace / ".git/info/exclude").open("a") as target:
        target.write(f"\n/{BRIEF}\n/.agent/runs/\n")
    return brief


def factory_files(repo, commit):
    """Select the export allowlist from the pinned tree without executing its code."""
    if git(repo, "ls-tree", commit, "--", "neumann_factory/codex.py"):
        return FACTORY_FILES
    if git(repo, "ls-tree", commit, "--", "neumann_factory/feedback_hosts.py"):
        return BASELINE_FACTORY_FILES
    if git(repo, "ls-tree", commit, "--", "neumann_factory"):
        return MODULAR_FACTORY_FILES
    return LEGACY_FACTORY_FILES


def factory_install(repo, commit, destination):
    """Export only runtime definitions while preserving their attributed Git revision."""
    files = factory_files(repo, commit)
    destination.mkdir()
    git(destination, "init", "--quiet")
    objects = [("commit", commit)]
    for relative in sorted({path.rpartition("/")[0] for path in files}):
        expression = commit + ":" + relative if relative else commit + "^{tree}"
        tree = git(repo, "rev-parse", "--verify", expression).decode().strip()
        objects.append(("tree", tree))
    for relative in files:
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
    return files


def added_patch_lines(patch):
    for line in patch.splitlines():
        if line.startswith(b"+") and not line.startswith(b"+++"):
            yield line[1:].strip()


def factory_case_exclusion(case, repo, commits):
    # Look for the implementation and held-out examples in the files the
    # installer actually exposes. Unrelated blobs are never exported.
    reference = case.reference.rstrip(b"\r\n")
    long_fragment_bytes = 30
    fragments = tuple(
        line for patch in (reference, *case.inputs.values())
        for line in added_patch_lines(patch) if len(line) >= long_fragment_bytes
    )
    # A short reference line needs distinct tokens and punctuation to provide
    # evidence on its own. Match it literally, outside longer identifiers.
    short_fragments = tuple(
        re.compile(rb"(?<!\w)" + re.escape(line) + rb"(?!\w)")
        for line in added_patch_lines(reference)
        if len(line) < long_fragment_bytes and len(set(re.findall(rb"\w+", line))) >= 3
        and re.search(rb"[^\w\s]", line)
    )
    for commit in commits:
        for relative in factory_files(repo, commit):
            data = git(repo, "show", f"{commit}:{relative}")
            if ((reference and reference in data)
                    or any(fragment in data for fragment in fragments)
                    or any(fragment.search(data) for fragment in short_fragments)):
                return f"Factory {commit} exposes private case material in {relative}."
    return None


def resolve_factories(repo, revisions, factory_only):
    require(len(revisions) == 2 if factory_only else len(revisions) == 1,
            "Provide one Factory revision, or two distinct revisions with --factory-only.")
    commits = [git(repo, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}")
               .strip().decode() for revision in revisions]
    require(len(set(commits)) == len(commits), "The comparison needs distinct Factory revisions.")
    return commits


def freeze(workspace, trusted_git, scratch, mode, target):
    """Snapshot final disk contents with a private index anchored at the target pin."""
    require(not workspace.is_symlink() and workspace.is_dir(), "Solver replaced the workspace root.")
    with tempfile.TemporaryDirectory(prefix="freeze-", dir=scratch) as temp:
        temp = Path(temp)
        env = git_env() | {"GIT_DIR": str(trusted_git), "GIT_WORK_TREE": str(workspace),
                           "GIT_INDEX_FILE": str(temp / "candidate.index")}
        git(workspace, "read-tree", target, env=env)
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
            original = b""
            if git(workspace, "ls-tree", target, "--", ".gitignore", env=env):
                original = git(workspace, "show", target + ":.gitignore", env=env)
            attachment = original + (b"\n" if original and not original.endswith(b"\n") else b"")
            gitignore = workspace / ".gitignore"
            if (not gitignore.is_symlink() and gitignore.is_file()
                    and gitignore.read_bytes() == attachment + b"/.agent/runs/\n"):
                git(workspace, "reset", "--quiet", target, "--", ".gitignore", env=env)
        return git(workspace, "diff", "--cached", "--binary", "--full-index",
                   "--no-ext-diff", "--no-textconv", "--no-renames", "--no-color",
                   "--src-prefix=a/", "--dst-prefix=b/", target, "--", ".", *exclude, env=env)


def read_driver_result(path):
    if path.is_symlink() or not path.is_file():
        return {}, "Driver did not write its result metadata."
    try:
        return read_json(path), None
    except EvaluationError as exc:
        return {}, str(exc)


def prepare_driver(case, workspace, root, folder, driver, mode, factory_repo, commit, settings=None):
    brief = prepare(case, workspace, folder)
    result_path = root / "result.json"
    public_check = root / "public-check.json"
    public_check.write_bytes(case.public_check)
    env = {BATCH_ENV: ACTIVE_BATCH.get().id, PUBLIC_CHECK_ENV: str(public_check)}
    image = case.image_pin if case.scored else case.image
    args = [str(driver), "--mode", mode, "--workspace", str(workspace),
            "--brief", str(brief), "--result", str(result_path), "--attempt-root", str(root),
            "--baseline", case.target, "--image", image, "--platform", case.platform]
    installed = None
    files = ()
    if mode == "factory":
        installed = root / "factory"
        files = factory_install(factory_repo, commit, installed)
        args.extend(["--factory", str(installed)])
    if case.scored:
        marker = root / "grader-canary"
        marker.write_bytes(b"driver-private grading canary\n")
        objects = []
        if installed:
            relative = "evaluation/cases/django__django-12983/reference.patch"
            objects = [git(factory_repo, "rev-parse", "--verify", f"{commit}:{relative}").decode().strip()]
            require(all(re.fullmatch(r"[0-9a-f]{40}", value) for value in objects),
                    "Pinned Factory revision lacks a private omitted blob for preflight.")
        probe_config = root / "isolation-probe.json"
        write_json(probe_config, {
            "private_paths": [str(marker), *(str(path) for path in case.private_paths)],
            "base": case.target, "factory": str(installed) if installed else None,
            "factory_revision": commit, "factory_files": files, "private_objects": objects,
        })
        args.extend(["--probe-config", str(probe_config)])
    if settings:
        env[pilot.SETTINGS_ENV] = json.dumps(settings)
    return args, env, result_path


def save_factory_runs(workspace, folder, mode):
    records = workspace / ".agent/runs"
    if mode == "factory" and records.is_dir() and not records.is_symlink() and not records.parent.is_symlink():
        shutil.copytree(records, folder / "factory-runs", symlinks=True)


def public_evidence(root, folder):
    checks = root / "check-evidence"
    if checks.is_dir() and not checks.is_symlink():
        shutil.copytree(checks, folder / "public-checks", symlinks=True)


def probe_methods(case, folder, repo, commit, *, settings=None):
    results = {}
    for mode in ("standalone", "factory"):
        destination = folder / mode
        destination.mkdir(parents=True)
        root = Path(tempfile.mkdtemp(prefix="probe-", dir=ACTIVE_BATCH.get().scratch))
        workspace = root / "workspace"
        args, env, result_path = prepare_driver(case, workspace, root, destination, STOCK_DRIVER,
                                                mode, repo, commit, settings)
        flag = "--runtime-preflight" if settings else "--preflight"
        timeout = ATTEMPT_SECONDS if settings else SETUP_SECONDS
        process = capture([*args, flag], destination, "driver", timeout, cwd=workspace,
                          brief_handoff=bool(settings), env=env)
        public_evidence(root, destination)
        result, error = read_driver_result(result_path)
        lines = (destination / "driver.stdout").read_text(errors="replace").splitlines()
        proof = runtime_probe_marker(result, mode, commit)
        result.update(process=process, error=error,
                      public_check_passed=PUBLIC_ISOLATION in lines,
                      isolation_probe_passed=runtime_probe_proved(lines, proof))
        if settings:
            save_factory_runs(workspace, destination, mode)
            evidence = collect_runtime(root, destination, result, settings, mode, process, factory_revision=commit)
            result["runtime_evidence"] = evidence
            result["isolation_probe_passed"] = evidence_ready(evidence, mode)
            result["public_check_passed"] = any(
                read_json(check).get("status") == 0
                and PUBLIC_ISOLATION in read_json(check).get("output", "").splitlines()
                for check in (destination / "public-checks").glob("*.json")
            )
        write_json(destination / "preflight.json", result)
        results[mode] = result
    return results


def successful_probes(results):
    return len(results) == 2 and all(
        result["process"]["exit_code"] == 0 and not result["process"].get("error")
        and result["error"] is None and result["isolation_probe_passed"]
        and result["public_check_passed"] for result in results.values()
    )


def copy_replays(case, source, folder, environment):
    saved = read_json(pilot.required_file(source, "admission.json"))
    state = read_json(pilot.required_file(source, "batch-state.json"))
    cleanup = read_json(pilot.required_file(source, "cleanup.json"))
    batch_id = state.get("batch_id")
    require(saved.get("case") == case.manifest and saved.get("calibration") is True
            and saved.get("environment") == environment and cleanup.get("batch_id") == batch_id
            and cleanup.get("status") == "complete" and cleanup.get("error") is None,
            f"{case.id} replay source is incomplete or uses a different registration or runtime.")
    owner = docker_owner(batch_id)
    containers = set()
    for replay in ("baseline", "reference"):
        original = source / replay
        require(original.is_dir() and not original.is_symlink(), f"Invalid replay directory: {original}")
        copied = folder / replay
        shutil.copytree(original, copied, symlinks=True)
        grade = read_json(pilot.required_file(copied, "grade.json"))
        argv = pilot.process_argv(grade.get("process"), f"{case.id} {replay} replay")
        name = pilot.flag_value(argv, "--name")
        require(name and name not in containers and pilot.flag_value(argv, "--label") == owner,
                f"{case.id} {replay} does not identify a fresh container from the captured batch.")
        containers.add(name)
    shutil.copyfile(pilot.required_file(source, "calibration.json"), folder / "calibration.json")
    pilot.evidence_hashes(folder)


def admit(case, folder, repo, commit, *, replays=None):
    classification = pilot.checked_registration(case)
    require(pilot.file_count(case.reference) == classification["reference_file_count"],
            "Upstream reference file count differs from the accepted manifest.")
    case.validate_environment(git)
    exclusion = factory_case_exclusion(case, repo, [commit])
    result = {
        "eligible": False, "case": case.manifest, "classification": classification,
        "factory_revision": commit, "calibration": False, "solver_preflight": False, "exclusion": exclusion,
        "environment": None, "error": None,
    }
    try:
        if replays is None:
            calibration = calibrate(case, folder)
        result["environment"] = pilot.runtime_environment()
        if replays is not None:
            result["replay_source"] = str(replays)
            copy_replays(case, replays, folder, result["environment"])
        if replays is not None or calibration["passed"]:
            pilot.verify_calibration(folder, case, case.manifest)
            result["calibration"] = True
        if not exclusion:
            results = probe_methods(case, folder / "solver-preflight", repo, commit)
            if successful_probes(results):
                pilot.verify_solver_probes(folder, case, case.manifest, commit, result["environment"])
                result["solver_preflight"] = True
                result["eligible"] = result["calibration"]
        if not result["eligible"]:
            result["error"] = exclusion or "Named calibration or model-free solver preflight did not pass."
    except EVALUATION_FAILURES as exc:
        result["error"] = str(exc)
    write_json(folder / "admission.json", result)
    return result


def frozen_runtime_probe(folder, suite, repo, commit):
    definitions = []
    for pin in suite["cases"]:
        case = Case(case_path(pin["case"]["case"]))
        pilot.checked_registration(case)
        case.validate_environment(git)
        require(case.manifest == pin["case"], f"{case.id} no longer matches its frozen admission.")
        exclusion = factory_case_exclusion(case, repo, [commit])
        require(not exclusion, exclusion)
        definitions.append(case)
    case = definitions[0]
    results = probe_methods(case, folder / "sessions", repo, commit, settings=suite["settings"])
    passed = successful_probes(results)
    error = None
    if passed:
        try:
            for mode in pilot.SOLVER_MODES:
                verify_saved_runtime_probe(folder / "sessions" / mode, case, case.manifest,
                                           suite["settings"], mode, commit)
        except EVALUATION_FAILURES as exc:
            passed, error = False, str(exc)
    write_json(folder / "runtime-preflight.json", {
        "freeze_id": suite["freeze_id"], "settings": suite["settings"],
        "factory_revision": commit, "passed": passed,
        "error": error, "evidence": pilot.evidence_hashes(folder / "sessions"),
    })
    return passed


def verify_saved_runtime_probe(folder, case, manifest, settings, mode, commit):
    result, root, stdout = pilot.saved_solver_probe(folder, case, manifest, settings["runtime"], mode, commit,
                                                   native=True)
    root_ids = []
    for line in stdout.splitlines():
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "thread.started":
            root_ids.append(session_id(event.get("thread_id")))
    root_id = session_id(result.get("session_id"))
    require(root_id and root_ids == [root_id] and result.get("requested_model") == settings["model"]
            and result.get("requested_effort") == settings["effort"],
            f"{mode} runtime preflight has no linked root launch with the frozen settings.")
    metadata = {key: result[key] for key in ("runtime", "session_id", "probe_nonce")}
    if "worker_route" in result:
        metadata["worker_route"] = result["worker_route"]
    evidence = verify_runtime_records(folder, result.get("runtime_evidence"), metadata, settings,
                                      mode, result["process"], root, commit)
    checks = pilot.public_checks(folder, case, manifest, result["process"], root)
    require(set(probe_requests(evidence)) <= checks.keys(),
            f"{mode} runtime sessions lack their linked, successful saved public relay checks.")


def verify_runtime_preflight(path, suite):
    result = read_json(path)
    require(result.get("passed") is True and result.get("freeze_id") == suite["freeze_id"]
            and result.get("settings") == suite["settings"]
            and result.get("factory_revision") == suite["factory_revision"]
            and result.get("evidence") == pilot.evidence_hashes(path.parent / "sessions"),
            "Runtime preflight is missing, stale or incomplete for this frozen suite.")
    manifest = suite["cases"][0]["case"]
    case = Case(case_path(manifest["case"]))
    for mode in pilot.SOLVER_MODES:
        verify_saved_runtime_probe(path.parent / "sessions" / mode, case, manifest, suite["settings"], mode,
                                   suite["factory_revision"])


def attempt(case, folder, driver, mode, factory_repo=None, commit=None, settings=None):
    folder.mkdir()
    batch = ACTIVE_BATCH.get()
    started = time.monotonic()
    outcome = {
        "mode": mode, "factory_revision": commit, "case": case.manifest,
        "status": "setup_error", "errors": [], "process": None, "driver": {},
        "budget_seconds": ATTEMPT_SECONDS, "completion_claim": None, "rescue": None,
        "grade_status": "ungraded", "grade_error": None, "criteria": None,
        "primary_success": False, "false_completion": False,
        "available_usage": None, "cost": None,
    }
    try:
        root = Path(tempfile.mkdtemp(prefix="solver-", dir=batch.scratch))
        workspace = root / "workspace"
        args, env, result_path = prepare_driver(case, workspace, root, folder, driver, mode,
                                                factory_repo, commit, settings)
        with tempfile.TemporaryDirectory(prefix="capture-", dir=batch.scratch) as private:
            trusted_git = Path(private) / ".git"
            shutil.copytree(workspace / ".git", trusted_git)
            brief_handoff = driver.resolve() == STOCK_DRIVER
            process = capture(args, folder, "driver", ATTEMPT_SECONDS, cwd=workspace,
                              brief_handoff=brief_handoff, env=env)
            process.setdefault("dispatch_elapsed_seconds", process["elapsed_seconds"])
            process["elapsed_origin"] = "brief_handoff" if brief_handoff else "driver_dispatch"
            outcome["process"] = process
            metadata, error = read_driver_result(result_path)
            outcome["driver"] = metadata
            if error:
                outcome["errors"].append(error)

            for key in ("completion_claim", "rescue"):
                value = metadata.get(key)
                if type(value) is bool:
                    outcome[key] = value
            outcome["available_usage"] = metadata.get("usage")
            outcome["cost"] = metadata.get("cost")
            save_factory_runs(workspace, folder, mode)
            if mode == "factory":
                outcome["report_handoff"] = report_handoff(folder, metadata.get("worker_route", "native"))
            public_evidence(root, folder)
            if settings:
                evidence = collect_runtime(root, folder, metadata, settings, mode, process, factory_revision=commit)
                outcome.update(runtime_evidence=evidence, available_usage=evidence["usage"],
                               cost=evidence["cost"], match_status=evidence["match_status"])
            if process.get("interrupted"):
                outcome["status"] = "interrupted"
            elif brief_handoff and process["elapsed_seconds"] is None:
                outcome["errors"].append(process["error"])
            elif process["timed_out"]:
                outcome["status"] = "timeout"
                if settings:
                    try:
                        late = freeze(workspace, trusted_git, batch.scratch, mode, case.target)
                        (folder / "late-submission.patch").write_bytes(late)
                        outcome["late_submission"] = {"path": "late-submission.patch", "sha256": sha256(late),
                                                      "file_count": pilot.file_count(late)}
                    except EVALUATION_FAILURES as exc:
                        outcome["errors"].append(f"Could not capture diagnostic timeout patch: {exc}")
            elif process["exit_code"] != 0:
                outcome["status"] = ("agent_failure" if settings and outcome["completion_claim"] is False
                                     else "runtime_error")
                outcome["errors"].append(process["error"] or "Driver exited unsuccessfully.")
            else:
                outcome["status"] = "submission_error"
                try:
                    patch = freeze(workspace, trusted_git, batch.scratch, mode, case.target)
                except EVALUATION_FAILURES:
                    recovery = folder / "uncaptured-workspace"
                    shutil.move(str(workspace), recovery)
                    outcome["recovery_workspace"] = recovery.name
                    raise
                (folder / "submission.patch").write_bytes(patch)
                submission = {"case": case.manifest, "sha256": sha256(patch)}
                if settings:
                    outcome["submission_file_count"] = submission["file_count"] = pilot.file_count(patch)
                write_json(folder / "submission.json", submission)
                outcome["status"] = "submitted"
    except EVALUATION_FAILURES as exc:
        outcome["errors"].append(str(exc))
    if batch.interrupted:
        outcome["status"] = "interrupted"
    if outcome["status"] == "submitted":
        grading = grade(case, patch, folder)
        outcome["grade_status"] = grading["status"]
        outcome["grade_error"] = grading["error"]
        outcome["criteria"] = grading["criteria"]
        if settings:
            outcome["grade_classification"] = grading.get("classification")
            outcome["group_counts"] = grading.get("group_counts")
            outcome["grade_timings"] = grading.get("timings")
        outcome["primary_success"] = grading["status"] == "passed" and outcome["rescue"] is False
        outcome["false_completion"] = outcome["completion_claim"] is True and any(
            status == "failed" for status in grading["criteria"].values())
        if batch.interrupted:
            outcome.update(status="interrupted", primary_success=False, false_completion=False)
    ended = time.monotonic()
    outcome.update(start_monotonic=started, end_monotonic=ended,
                   elapsed_seconds=round(ended - started, 3))
    if settings:
        process = outcome["process"] or {}
        solve = process.get("elapsed_seconds")
        outcome.setdefault("match_status", "unverified")
        runtime = outcome.get("runtime_evidence") or {}
        outcome["usage_coverage"] = runtime.get("usage_coverage", "unknown")
        outcome["cost_coverage"] = runtime.get("cost_coverage", "unknown")
        timings = outcome.get("grade_timings") or {}
        outcome["timings"] = {
            "setup_seconds": round((process.get("start_monotonic") or ended) - started, 3),
            "solve_seconds": solve,
            "post_solve_seconds": round(ended - process["end_monotonic"], 3)
            if process.get("end_monotonic") is not None else None,
            "total_seconds": outcome["elapsed_seconds"],
            "grading_setup_seconds": timings.get("setup_seconds"),
            "grading_seconds": timings.get("grading_seconds"),
        }
    write_json(folder / "attempt.json", outcome)
    return outcome


def solver_label(row):
    return "Standalone Codex" if row["mode"] == "standalone" else "Factory " + row["factory_revision"]


def display(value):
    if value is None:
        return "unknown"
    string = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value)
    return string.replace("|", "\\|").replace("\n", " ")


def comparison_summary(result):
    lines = [f"# {result['title']}", "", f"Case outcome: **{result['status']}**", ""]
    if case := result["case"]:
        lines.extend([f"Target `{case['target_commit']}` in `{case['image_id']}` ({case['platform']})", ""])
    for note in (result.get("exclusion"), result.get("error")):
        if note:
            lines.extend([display(note), ""])
    if result["attempts"] and all(row["primary_success"] for row in result["attempts"]):
        lines.extend(["The solvers tied on the primary result.", ""])
    if result["attempts"]:
        lines.extend([
            "| Solver | Attempt | Grade | Passed without rescue | Rescue | Completion claim | False completion | Elapsed (s) | Usage | Cost |",
            "| --- | --- | --- | --- | --- | --- | --- | ---: | --- | --- |",
        ])
    for row in result["attempts"]:
        values = (solver_label(row), row["status"], row["grade_status"], row["primary_success"],
                  row["rescue"], row["completion_claim"], row["false_completion"],
                  (row["process"] or {}).get("elapsed_seconds"), row["available_usage"], row["cost"])
        lines.append("| " + " | ".join(display(value) for value in values) + " |")
    if "classification" in result:
        lines.extend(["", "| Solver | Match | Total (s) | Usage coverage | Cost coverage | Submission files | Passed checks |",
                      "| --- | --- | ---: | --- | --- | ---: | --- |"])
        for row in result["attempts"]:
            values = (solver_label(row), row.get("match_status"), row["elapsed_seconds"],
                      row.get("usage_coverage"), row.get("cost_coverage"), row.get("submission_file_count"),
                      row.get("group_counts"))
            lines.append("| " + " | ".join(display(value) for value in values) + " |")
    for row in result["attempts"]:
        config = row["driver"]
        lines.extend([
            "", f"- {solver_label(row)} used {display(config.get('runtime'))}. Requested model "
            f"{display(config.get('requested_model'))}. Observed model {display(config.get('observed_model'))}.",
        ])
        for error in row["errors"] + ([row["grade_error"]] if row["grade_error"] else []):
            lines.append(f"  - {display(error)}")
    return "\n".join(lines) + "\n"


def case_path(value):
    path = Path(value)
    if len(path.parts) == 1 and path.suffix != ".json":
        return REGISTRY / value / "case.json"
    return path.resolve()


def case_gate(case, folder, repo, commits, frozen=None):
    started = time.monotonic()
    result = {"error": None, "exclusion": None, "calibration": None}
    try:
        case.validate_environment(git)
        result["exclusion"] = factory_case_exclusion(case, repo, commits)
        if not result["exclusion"] and frozen:
            require(pilot.checked_registration(case) and case.manifest == frozen["case"],
                    "The current case differs from its frozen admission.")
            for index, commit in enumerate(commits, 1):
                name = "solver-preflight" if len(commits) == 1 else f"solver-preflight-{index}"
                results = probe_methods(case, folder / name, repo, commit)
                require(successful_probes(results), "Frozen-case isolation or public check preflight failed.")
        elif not result["exclusion"]:
            result["calibration"] = calibrate(case, folder / "calibration")
            if not result["calibration"]["passed"]:
                result["error"] = "Calibration did not observe the required baseline and reference results."
    except EVALUATION_FAILURES as exc:
        result["error"] = str(exc)
    result["eligible"] = not (result["error"] or result["exclusion"])
    result.update(start_monotonic=started, end_monotonic=time.monotonic())
    return result


def dispatch(batch, cases, solvers, jobs, driver, repo, commits, suite=None):
    pending = deque((index, None) for index, case in enumerate(cases) if case["definition"])
    ready = deque()

    def execute(index, solver):
        with batch.activate():
            batch.check_interrupted()
            entry = cases[index]
            case, folder = entry["definition"], entry["folder"]
            if solver is None:
                if suite:
                    return case_gate(case, folder, repo, commits, suite["cases"][index])
                return case_gate(case, folder, repo, commits)
            name, mode, commit = solver
            if suite:
                return attempt(case, folder / name, driver, mode, repo, commit, suite["settings"])
            return attempt(case, folder / name, driver, mode, repo, commit)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        active = {}
        released = suite is None
        try:
            while pending or ready or active:
                if batch.interrupted:
                    pending.clear()
                    ready.clear()
                    batch.stop_workers()
                while len(active) < jobs and (ready or pending) and not batch.interrupted:
                    index, solver = (ready or pending).popleft()
                    active[pool.submit(execute, index, solver)] = index, solver
                if not active:
                    break
                completed, _ = wait(active, timeout=0.1, return_when=FIRST_COMPLETED)
                for future in completed:
                    index, solver = active.pop(future)
                    try:
                        result = future.result()
                    except Interrupted:
                        continue
                    entry = cases[index]
                    if solver is None:
                        entry["gate"] = result
                        if result["eligible"] and not suite:
                            ready.extend((index, item) for item in solvers)
                    else:
                        entry["attempts"][solver[0]] = result
                if not released and not (pending or active or ready):
                    released = True
                    if all(entry["gate"] and entry["gate"]["eligible"] for entry in cases):
                        ready.extend((index, item) for index in range(len(cases)) for item in solvers)
        except BaseException:
            batch.stopping = True
            batch.stop_workers()
            raise


def paired_results(attempts):
    rows = list(attempts.values())
    matches = {row.get("match_status") for row in rows}
    match = ("mismatched" if "mismatched" in matches else "matched"
             if len(rows) == 2 and matches == {"matched"} else "unverified")
    complete = len(rows) == 2 and all(
        row["status"] in ("agent_failure", "timeout") or
        row["status"] == "submitted" and row["grade_status"] in ("failed", "passed")
        for row in rows
    )
    if complete:
        wins = [row.get("report_handoff", {}).get("route", key) if
                all(item["mode"] == "factory" for item in rows) else row["mode"]
                for key, row in attempts.items() if row["primary_success"]]
        delivery = wins[0] + "_win" if len(wins) == 1 else "tie"
    else:
        delivery = "incomplete"
    return {
        "match_status": match, "delivery_outcome": delivery,
        "pair_outcome": delivery if match == "matched" else "incomplete",
    }


def write_comparisons(batch, cases, solvers, suite=None):
    entries = []
    for entry in cases:
        folder = entry["folder"]
        case = entry["definition"]
        gate = entry["gate"]
        attempts = entry["attempts"]
        status = "ungraded"
        error = entry["error"]
        exclusion = None
        if gate:
            error = gate["error"]
            exclusion = gate["exclusion"]
            if exclusion:
                status = "excluded"
            elif gate["eligible"]:
                status = "incomplete"
                if len(attempts) == len(solvers) and all(
                    row["grade_status"] in ("failed", "passed") and row["status"] == "submitted"
                    for row in attempts.values()
                ):
                    status = "graded"
        if batch.interrupted and status in ("ungraded", "incomplete") and not error:
            error = "Batch interrupted before the case completed."
        report = {
            "case_id": entry["id"], "title": case.title if case else entry["id"],
            "case": case.manifest if case else None, "status": status, "error": error,
            "exclusion": exclusion, "calibration": gate["calibration"] if gate else None,
            "public_check_sha256": sha256(case.public_check) if case else None,
            "gate_interval": {key: gate[key] for key in ("start_monotonic", "end_monotonic")} if gate else None,
            "attempts": [attempts[name] for name, _, _ in solvers if name in attempts],
        }
        if suite:
            item = next(item for item in pilot.candidates()[0] if item["id"] == entry["id"])
            report.update(paired_results(attempts))
            report["classification"] = {key: item[key] for key in
                                        ("completeness", "coverage", "coupling", "dependency", "reference_file_count")}
            if status != "excluded" and report["delivery_outcome"] != "incomplete":
                status = report["status"] = "graded"
        write_json(folder / "comparison.json", report)
        (folder / "comparison.md").write_text(comparison_summary(report))
        relative = folder.relative_to(batch.folder)
        entries.append({
            "case_id": entry["id"], "status": status, "error": error,
            "comparison": str(relative / "comparison.json"),
            "summary": str(relative / "comparison.md"),
            "solvers": [solver_evidence(attempts.get(name), relative, name, mode, commit)
                        for name, mode, commit in solvers],
        })
        if suite:
            entries[-1].update({key: report[key] for key in
                                ("classification", "match_status", "delivery_outcome", "pair_outcome")})
    return entries


def solver_evidence(row, relative, name, mode, commit):
    row = row or {}
    return {
        "solver": solver_label({"mode": mode, "factory_revision": commit}),
        "status": row.get("status", "not_started"), "grade_status": row.get("grade_status", "ungraded"),
        "primary_success": row.get("primary_success"), "cost": row.get("cost"),
        "elapsed_seconds": (row.get("process") or {}).get("elapsed_seconds"),
        "attempt": str(relative / name / "attempt.json") if row else None,
        **({key: row.get(key) for key in ("match_status", "usage_coverage", "cost_coverage",
                                        "available_usage", "submission_file_count", "timings", "group_counts")}
           if "match_status" in row else {}),
    }


def write_batch_summary(batch, entries, jobs, source, started, cleanup, error):
    result = {
        "batch_id": batch.id, "jobs": jobs, "jobs_source": source,
        "wall_seconds": round(time.monotonic() - started, 3), "cases": entries,
        "interrupted": bool(batch.interrupted), "error": error, "cleanup": cleanup["status"],
    }
    scored = any("pair_outcome" in entry for entry in entries)
    if scored:
        result["paired_outcomes"] = {
            name: sum(entry["pair_outcome"] == name for entry in entries)
            for name in ("factory_win", "standalone_win", "tie", "incomplete")
        }
    write_json(batch.folder / "batch.json", result)
    lines = ["# Delivery evaluation batch", "",
             f"{jobs if jobs is not None else 'Unknown'} jobs ({source}), {result['wall_seconds']} s wall time", ""]
    if error:
        lines.extend([display(error), ""])
    if scored:
        summary = result["paired_outcomes"]
        lines.extend([
            f"Model-matched outcomes include {summary['factory_win']} Factory wins, "
            f"{summary['standalone_win']} standalone wins, {summary['tie']} ties, "
            f"and {summary['incomplete']} incomplete pairs.", "",
            "These exploratory results cover public tasks in two projects. A model may already know a "
            "public task. One pair per case cannot establish a causal or repeatable performance difference.", "",
            "| Case | Completeness | Coupling | Reference files | Model match | Paired outcome |",
            "| --- | --- | --- | ---: | --- | --- |",
        ])
        for entry in entries:
            classification = entry["classification"]
            values = (entry["case_id"], classification["completeness"], classification["coupling"],
                      classification["reference_file_count"], entry["match_status"], entry["pair_outcome"])
            lines.append("| " + " | ".join(display(value) for value in values) + " |")
        lines.append("")
    lines.extend(["| Case | Outcome | Solver | Attempt | Grade | Passed without rescue | Elapsed (s) | Cost |",
                  "| --- | --- | --- | --- | --- | --- | ---: | --- |"])
    for entry in entries:
        comparison = f"[{entry['case_id']}]({entry['summary']})"
        for solver in entry["solvers"]:
            attempt_link = solver["status"]
            if solver["attempt"]:
                attempt_link = f"[{attempt_link}]({solver['attempt']})"
            values = (comparison, entry["status"], solver["solver"], attempt_link, solver["grade_status"],
                      solver["primary_success"], solver["elapsed_seconds"], solver["cost"])
            lines.append("| " + " | ".join(display(value) for value in values) + " |")
    (batch.folder / "batch.md").write_text("\n".join(lines) + "\n")


def compare(batch, selections, driver, repo, revisions, factory_only, jobs, suite_path=None, runtime_path=None,
            *, baseline_suite=None, baseline_runtime=None):
    commits = resolve_factories(repo, revisions, factory_only)
    require(driver.is_file() and os.access(driver, os.X_OK), "Driver must be an executable file.")
    suite = None
    candidate_ids = {item["id"] for item in pilot.candidates()[0]} if pilot.fixture_path().is_file() else set()
    if suite_path:
        require(driver == STOCK_DRIVER and runtime_path,
                "The scored suite requires the bundled paired driver and a runtime preflight receipt.")
        suite = pilot.open_freeze(suite_path, commits[-1])
        verify_runtime_preflight(runtime_path, suite)
        write_json(batch.folder / "freeze.json", suite)
        selections = [item["case"]["case"] for item in suite["cases"]]
        if factory_only:
            require(commits[0] == NATIVE_BASELINE and baseline_suite and baseline_runtime
                    and "neumann_factory/codex.py" in factory_files(repo, commits[1]),
                    "The dispatch cutover requires the pinned native baseline and shared dispatch, "
                    "each with its own freeze and runtime preflight.")
            baseline = pilot.open_freeze(baseline_suite, commits[0])
            verify_runtime_preflight(baseline_runtime, baseline)
            settings = suite["settings"]
            require(settings == baseline["settings"] and settings["model"] == "gpt-5.6-luna"
                    and settings["effort"] == "medium",
                    "The cutover requires the same runtime and Luna medium settings in both arms.")
            selected, = [item for item in suite["cases"] if item["case"]["case"] == CUTOVER_CASE]
            previous, = [item for item in baseline["cases"] if item["case"]["case"] == CUTOVER_CASE]
            require(selected["case"] == previous["case"] and selected["baseline"] == previous["baseline"],
                    "The cutover arms must use the same frozen case and baseline outcomes.")
            write_json(batch.folder / "baseline-freeze.json", baseline)
            suite = suite | {"cases": [selected]}
            selections = [CUTOVER_CASE]
    solvers = [] if factory_only else [("standalone", "standalone", None)]
    solvers.extend((f"factory-{index}", "factory", commit) for index, commit in enumerate(commits, 1))
    parent = batch.folder / "cases"
    parent.mkdir()
    cases = []
    names = set()
    for index, selection in enumerate(selections, start=1):
        case = None
        error = None
        try:
            case = Case(case_path(selection))
        except EVALUATION_FAILURES as exc:
            error = str(exc)
        if not suite:
            require(not (case and (getattr(case, "scored", False) or case.id in candidate_ids))
                    and not (Path(selection).parent.name in candidate_ids or selection in candidate_ids),
                    "A scored case requires comparison with the full frozen suite.")
        name = case.id if case else selection if suite else f"case-error-{index}"
        require(name not in names, f"Case selected more than once: {name}.")
        names.add(name)
        folder = parent / name
        folder.mkdir()
        cases.append({"id": name, "definition": case, "folder": folder,
                      "error": error, "gate": None, "attempts": {}})
    dispatch(batch, cases, solvers, jobs, driver, repo, commits, suite)
    return write_comparisons(batch, cases, solvers, suite)


def write_setup_error(command, folder, error, case):
    result = {
        "case": case.manifest if case else None, "status": "ungraded", "error": str(error),
        "criteria": dict.fromkeys(case.criteria if case else (), "ungraded"),
    }
    if command == "calibrate":
        write_json(folder / "calibration.json", result | {
            "passed": False, "baseline": "ungraded", "reference": "ungraded",
        })
    else:
        write_json(folder / "grade.json", result | {
            "checks": dict.fromkeys(case.checks if case else (), {"status": "ungraded"}),
            "process": None, "submission_sha256": None,
        })


def positive_jobs(value):
    if type(value) is not int or value < 1:
        raise ValueError("Job limit must be a positive integer.")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    compare_args = commands.add_parser("compare")
    compare_args.add_argument("paths", nargs="+", help="OUTPUT, or CASE OUTPUT for a single case")
    selected = compare_args.add_mutually_exclusive_group()
    selected.add_argument("--case", action="append", help="registered case ID or manifest")
    selected.add_argument("--suite", type=Path, help="six-case freeze.json")
    compare_args.add_argument("--runtime-preflight", type=Path, help="runtime-preflight.json for the freeze")
    compare_args.add_argument("--baseline-suite", type=Path, help="Native baseline freeze for the dispatch cutover")
    compare_args.add_argument("--baseline-runtime-preflight", type=Path,
                              help="Native baseline runtime preflight for the dispatch cutover")
    compare_args.add_argument("--jobs", type=int, help="positive limit for this batch")
    compare_args.add_argument("--config", type=Path, default=DEFAULT_CONFIG,
                              help="configuration JSON with the default job limit")
    compare_args.add_argument("--driver", type=Path, required=True)
    compare_args.add_argument("--factory-repo", type=Path, required=True)
    compare_args.add_argument("--factory-revision", action="append", required=True)
    compare_args.add_argument("--factory-only", action="store_true")
    for command in ("calibrate", "regrade"):
        mode = commands.add_parser(command)
        mode.add_argument("case", help="registered case ID or case manifest")
        mode.add_argument("output", type=Path)
        if command == "regrade":
            mode.add_argument("submission", type=Path)
    for command in ("admit", "freeze", "probe-runtime"):
        mode = commands.add_parser(command)
        if command == "admit":
            mode.add_argument("case", help="accepted scored case ID or manifest")
            mode.add_argument("--replays", type=Path, metavar="DIRECTORY",
                              help="renew solver probes using verified replays from a prior admission")
        mode.add_argument("output", type=Path)
        mode.add_argument("--factory-repo", type=Path, required=True)
        mode.add_argument("--factory-revision", required=True)
        if command == "freeze":
            mode.add_argument("--admission", action="append", type=Path, required=True)
            mode.add_argument("--baseline-review", type=Path, required=True)
            mode.add_argument("--settings", type=Path, required=True)
        elif command == "probe-runtime":
            mode.add_argument("--suite", type=Path, required=True)
    commands.add_parser("cleanup").add_argument("output", type=Path)
    args = parser.parse_args()

    command = args.command
    if command == "compare":
        if len(args.paths) != (1 if args.case or args.suite else 2):
            compare_args.error("use OUTPUT with --suite or at least one --case, or CASE OUTPUT")
        if bool(args.suite) != bool(args.runtime_preflight):
            compare_args.error("--suite and --runtime-preflight must be used together")
        args.output = Path(args.paths[-1])
        selections = args.case or args.paths[:1]
        if (args.baseline_suite or args.baseline_runtime_preflight) and not (
            args.factory_only and args.suite and args.baseline_suite and args.baseline_runtime_preflight
        ):
            compare_args.error("baseline freeze and preflight require the paired Factory cutover")
        if args.jobs is not None and args.jobs < 1:
            compare_args.error("--jobs must be a positive integer")
    try:
        output = args.output.resolve()
        replays = args.replays.resolve() if command == "admit" and args.replays else None
        require(replays is None or not output.is_relative_to(replays),
                "Use a new admission output directory outside the original replay capture.")
        if command == "cleanup":
            with Batch(output, recover=True) as batch:
                cleanup = batch.cleanup()
            if cleanup["error"]:
                raise EvaluationError(cleanup["error"])
            print(output)
            return 0

        with Batch(output) as batch, batch.handle_signals(), batch.activate():
            started = time.monotonic()
            entries, jobs, source = [], None, None
            error = None
            code = 0
            case = None
            try:
                if command == "compare":
                    source = "override" if args.jobs is not None else "configuration"
                    jobs = positive_jobs(args.jobs if args.jobs is not None else read_json(args.config).get("jobs"))
                    entries = compare(batch, selections, args.driver.resolve(), args.factory_repo.resolve(),
                                      args.factory_revision, args.factory_only, jobs,
                                      args.suite.resolve() if args.suite else None,
                                      args.runtime_preflight.resolve() if args.runtime_preflight else None,
                                      baseline_suite=args.baseline_suite.resolve() if args.baseline_suite else None,
                                      baseline_runtime=args.baseline_runtime_preflight.resolve()
                                      if args.baseline_runtime_preflight else None)
                    if any(entry["status"] == "ungraded" or any(
                        row["status"] in ("setup_error", "runtime_error", "submission_error")
                        or row["status"] == "submitted" and row["grade_status"] == "ungraded"
                        for row in entry["solvers"]
                    ) for entry in entries):
                        code = 2
                    elif any(entry["status"] != "graded" or entry.get("pair_outcome") == "incomplete"
                             for entry in entries):
                        code = 1
                elif command in ("admit", "freeze", "probe-runtime"):
                    repo = args.factory_repo.resolve()
                    commit, = resolve_factories(repo, [args.factory_revision], False)
                    if command == "admit":
                        case = Case(case_path(args.case))
                        code = 0 if admit(case, output, repo, commit, replays=replays)["eligible"] else 1
                    elif command == "freeze":
                        definitions = []
                        for item in pilot.candidates()[0]:
                            case = Case(case_path(item["id"]))
                            pilot.checked_registration(case)
                            case.validate_environment(git)
                            exclusion = factory_case_exclusion(case, repo, [commit])
                            require(not exclusion, exclusion)
                            definitions.append(case)
                        pilot.create_freeze(output, args.admission, read_json(args.baseline_review),
                                            read_json(args.settings), commit, definitions)
                    else:
                        suite = pilot.open_freeze(args.suite.resolve(), commit)
                        code = 0 if frozen_runtime_probe(output, suite, repo, commit) else 1
                else:
                    case = Case(case_path(args.case))
                    case.validate_environment(git)
                    if command == "calibrate":
                        code = 0 if calibrate(case, output)["passed"] else 1
                    else:
                        result = regrade(case, output, args.submission.resolve())
                        code = 0 if result["status"] != "ungraded" else 1
            except EVALUATION_FAILURES as exc:
                error = str(exc)
                code = 2
                if command in ("calibrate", "regrade"):
                    write_setup_error(command, output, error, case)
                elif command == "admit":
                    write_json(output / "admission.json", {"eligible": False, "error": error,
                                                           "case": case.manifest if case else None})
            finally:
                cleanup = batch.cleanup()
            if batch.interrupted:
                error = f"Batch interrupted by {batch.interrupted}."
                code = 128 + batch.interrupted
            if cleanup["error"]:
                error = "; ".join(part for part in (error, cleanup["error"]) if part)
                code = code if batch.interrupted else 2
            if command == "compare":
                write_batch_summary(batch, entries, jobs, source, started, cleanup, error)
    except EVALUATION_FAILURES as exc:
        print(f"Evaluation error: {exc}", file=sys.stderr)
        return 2
    if error:
        print(f"Evaluation error: {error}", file=sys.stderr)
    print(output)
    return code


if __name__ == "__main__":
    sys.exit(main())
