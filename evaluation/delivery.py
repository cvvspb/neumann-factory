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
    from .grading import BRIEF, INITIALIZE, Case, calibrate, grade, regrade, sha256
    from .runner_resources import (
        ACTIVE_BATCH, BATCH_ENV, EVALUATION_FAILURES, PUBLIC_CHECK_ENV, SETUP_SECONDS,
        Batch, EvaluationError, Interrupted, bind, capture, docker, read_json, require, run, write_json,
    )
else:
    from grading import BRIEF, INITIALIZE, Case, calibrate, grade, regrade, sha256
    from runner_resources import (
        ACTIVE_BATCH, BATCH_ENV, EVALUATION_FAILURES, PUBLIC_CHECK_ENV, SETUP_SECONDS,
        Batch, EvaluationError, Interrupted, bind, capture, docker, read_json, require, run, write_json,
    )


ATTEMPT_SECONDS = 1800
STOCK_DRIVER = Path(__file__).resolve().with_name("codex_solver.py")
REGISTRY = Path(__file__).resolve().with_name("cases")
DEFAULT_CONFIG = Path(__file__).resolve().with_name("config.json")
FACTORY_FILES = ("neumann-factory", "AGENTS.md", "workflows/change.md") + tuple(
    "roles/" + role + ".md"
    for role in ("designer", "coordinator", "builder", "verifier", "observer")
)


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
    result = docker(case, folder, "prepare", INITIALIZE + 'prepare /workspace "$1"',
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
        for relative in FACTORY_FILES:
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


def attempt(case, folder, driver, mode, factory_repo=None, commit=None):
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
        brief = prepare(case, workspace, folder)
        result_path = root / "result.json"
        public_check = root / "public-check.json"
        public_check.write_bytes(case.public_check)
        env = {BATCH_ENV: batch.id, PUBLIC_CHECK_ENV: str(public_check)}
        args = [str(driver), "--mode", mode, "--workspace", str(workspace),
                "--brief", str(brief), "--result", str(result_path), "--attempt-root", str(root),
                "--baseline", case.target, "--image", case.image, "--platform", case.platform]
        if mode == "factory":
            installed = root / "factory"
            factory_install(factory_repo, commit, installed)
            args.extend(["--factory", str(installed)])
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
            records = workspace / ".agent/runs"
            if (mode == "factory" and records.is_dir()
                    and not records.is_symlink() and not records.parent.is_symlink()):
                shutil.copytree(records, folder / "factory-runs", symlinks=True)
            checks = root / "check-evidence"
            if checks.is_dir() and not checks.is_symlink():
                shutil.copytree(checks, folder / "public-checks", symlinks=True)
            if process.get("interrupted"):
                outcome["status"] = "interrupted"
            elif brief_handoff and process["elapsed_seconds"] is None:
                outcome["errors"].append(process["error"])
            elif process["timed_out"]:
                outcome["status"] = "timeout"
            elif process["exit_code"] != 0:
                outcome["status"] = "runtime_error"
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
                write_json(folder / "submission.json", {"case": case.manifest, "sha256": sha256(patch)})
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
        outcome["primary_success"] = grading["status"] == "passed" and outcome["rescue"] is False
        outcome["false_completion"] = outcome["completion_claim"] is True and any(
            status == "failed" for status in grading["criteria"].values())
        if batch.interrupted:
            outcome.update(status="interrupted", primary_success=False, false_completion=False)
    ended = time.monotonic()
    outcome.update(start_monotonic=started, end_monotonic=ended,
                   elapsed_seconds=round(ended - started, 3))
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


def case_gate(case, folder, repo, commits):
    started = time.monotonic()
    result = {"error": None, "exclusion": None, "calibration": None}
    try:
        case.validate_environment(git)
        result["exclusion"] = factory_case_exclusion(case, repo, commits)
        if not result["exclusion"]:
            result["calibration"] = calibrate(case, folder / "calibration")
            if not result["calibration"]["passed"]:
                result["error"] = "Calibration did not observe the required baseline and reference results."
    except EVALUATION_FAILURES as exc:
        result["error"] = str(exc)
    result["eligible"] = not (result["error"] or result["exclusion"])
    result.update(start_monotonic=started, end_monotonic=time.monotonic())
    return result


def dispatch(batch, cases, solvers, jobs, driver, repo, commits):
    pending = deque((index, None) for index, case in enumerate(cases) if case["definition"])
    ready = deque()

    def execute(index, solver):
        with batch.activate():
            batch.check_interrupted()
            entry = cases[index]
            case, folder = entry["definition"], entry["folder"]
            if solver is None:
                return case_gate(case, folder, repo, commits)
            name, mode, commit = solver
            return attempt(case, folder / name, driver, mode, repo, commit)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        active = {}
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
                        if result["eligible"]:
                            ready.extend((index, item) for item in solvers)
                    else:
                        entry["attempts"][solver[0]] = result
        except BaseException:
            batch.stopping = True
            batch.stop_workers()
            raise


def write_comparisons(batch, cases, solvers):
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
    return entries


def solver_evidence(row, relative, name, mode, commit):
    row = row or {}
    return {
        "solver": solver_label({"mode": mode, "factory_revision": commit}),
        "status": row.get("status", "not_started"), "grade_status": row.get("grade_status", "ungraded"),
        "primary_success": row.get("primary_success"), "cost": row.get("cost"),
        "elapsed_seconds": (row.get("process") or {}).get("elapsed_seconds"),
        "attempt": str(relative / name / "attempt.json") if row else None,
    }


def write_batch_summary(batch, entries, jobs, source, started, cleanup, error):
    result = {
        "batch_id": batch.id, "jobs": jobs, "jobs_source": source,
        "wall_seconds": round(time.monotonic() - started, 3), "cases": entries,
        "interrupted": bool(batch.interrupted), "error": error, "cleanup": cleanup["status"],
    }
    write_json(batch.folder / "batch.json", result)
    lines = ["# Delivery evaluation batch", "",
             f"{jobs if jobs is not None else 'Unknown'} jobs ({source}), {result['wall_seconds']} s wall time", ""]
    if error:
        lines.extend([display(error), ""])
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


def compare(batch, selections, driver, repo, revisions, factory_only, jobs):
    commits = resolve_factories(repo, revisions, factory_only)
    require(driver.is_file() and os.access(driver, os.X_OK), "Driver must be an executable file.")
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
        name = case.id if case else f"case-error-{index}"
        require(name not in names, f"Case selected more than once: {name}.")
        names.add(name)
        folder = parent / name
        folder.mkdir()
        cases.append({"id": name, "definition": case, "folder": folder,
                      "error": error, "gate": None, "attempts": {}})
    dispatch(batch, cases, solvers, jobs, driver, repo, commits)
    return write_comparisons(batch, cases, solvers)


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
    compare_args.add_argument("--case", action="append", help="registered case ID or case manifest")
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
    commands.add_parser("cleanup").add_argument("output", type=Path)
    args = parser.parse_args()

    command = args.command
    if command == "compare":
        if len(args.paths) != (1 if args.case else 2):
            compare_args.error("use OUTPUT with at least one --case, or CASE OUTPUT")
        args.output = Path(args.paths[-1])
        selections = args.case or args.paths[:1]
        if args.jobs is not None and args.jobs < 1:
            compare_args.error("--jobs must be a positive integer")
    try:
        output = args.output.resolve()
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
                                      args.factory_revision, args.factory_only, jobs)
                    if any(entry["status"] == "ungraded" or any(
                        row["status"] in ("setup_error", "runtime_error", "submission_error")
                        or row["status"] == "submitted" and row["grade_status"] == "ungraded"
                        for row in entry["solvers"]
                    ) for entry in entries):
                        code = 2
                    elif any(entry["status"] != "graded" for entry in entries):
                        code = 1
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
                if command != "compare":
                    write_setup_error(command, output, error, case)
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
