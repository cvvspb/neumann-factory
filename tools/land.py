#!/usr/bin/env python3
"""Prepare and deliver a completed Neumann Factory change to local main."""
import os
import sys

if __name__ == "__main__":
    # Python searches this folder first. Drop it, so that a stray file cannot replace a standard-library module.
    HERE = os.path.dirname(os.path.realpath(__file__))
    sys.path[:] = [entry for entry in sys.path if os.path.realpath(entry) != HERE]

import argparse
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import tempfile
import uuid

FACTORY = Path(__file__).resolve().parents[1]
MAIN = "refs/heads/main"
RUNS = Path(".agent/runs")
CONFIG = Path(".agent/project.json")
RUN_LOCKS = (".coordinator.lock", ".builder.lock")
PROPOSAL_REFERENCE = re.compile(
    r"(?<![\w./-])(?:\./)?openspec/changes/([a-zA-Z0-9][a-zA-Z0-9_-]*)/proposal\.md(?![\w/-]|\.[\w])"
)
GIT_ENV = {**os.environ, "GIT_NO_REPLACE_OBJECTS": "1", "GIT_TERMINAL_PROMPT": "0"}
CHECK_ENV = {**GIT_ENV, "PYTHONDONTWRITEBYTECODE": "1", "OPENSPEC_TELEMETRY": "0",
             "npm_config_verify_deps_before_run": "false", "pnpm_config_verify_deps_before_run": "false"}


class Refused(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Refused(message)


def slug(value):
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", value), f"Invalid identifier: {value}")
    return value


def safe(root, relative):
    path = root / relative
    require(path.is_relative_to(root) and path.resolve() == path, f"Unsafe path: {path}")
    return path


def read_bytes(path):
    require(stat.S_ISREG(path.lstat().st_mode), f"Expected a regular file: {path}")
    return path.read_bytes()


def read(path):
    return json.loads(read_bytes(path).decode())


def save(path, data):
    temporary = path.with_name(f".{path.name}-{uuid.uuid4().hex}")
    with temporary.open("x") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")
    temporary.replace(path)


def git(root, *args):
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, env=GIT_ENV)
    if result.returncode:
        detail = os.fsdecode(result.stderr or result.stdout).strip()
        raise Refused(f"Git {' '.join(map(str, args))} in {root} failed: {detail}")
    return os.fsdecode(result.stdout)


def oid(root, revision):
    return git(root, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}").strip()


def exact_commit(root, revision):
    require(re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", revision)
            and oid(root, revision) == revision, f"Expected a full commit ID: {revision}")
    return revision


def ancestor(root, older, newer):
    return not git(root, "rev-list", "-1", f"{newer}..{older}")


def linear(root, tip, candidate):
    require(ancestor(root, tip, candidate), "Candidate does not descend from the expected target tip.")
    require(not git(root, "rev-list", "-1", "--merges", f"{tip}..{candidate}"),
            "Candidate introduces merge commits.")


def observe(root):
    directory = git_dir(root)
    entries = git(root, "status", "--porcelain=v2", "--branch", "--no-ahead-behind", "-z",
                  "--untracked-files=all", "--ignore-submodules=none").split("\0")
    head = entries[0].removeprefix("# branch.oid ")
    branch = entries[1].removeprefix("# branch.head ")
    index = git(root, "ls-files", "-v", "-z").split("\0")
    return {"head": head, "ref": "" if branch == "(detached)" else "refs/heads/" + branch,
            "status": "\0".join(entry for entry in entries if not entry.startswith("# ")),
            "hidden_index_entries": any(entry and (entry[0] == "S" or entry[0].islower()) for entry in index),
            "operations": [name for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD",
                                             "rebase-merge", "rebase-apply", "sequencer", "BISECT_START")
                           if (directory / name).exists()]}


def git_dir(root):
    return Path(git(root, "rev-parse", "--absolute-git-dir").strip()).resolve()


def clean(observation):
    return (observation["head"] != "(initial)" and not observation["status"]
            and not observation["operations"] and not observation["hidden_index_entries"])


def worktrees(root):
    listing = git(root, "worktree", "list", "--porcelain", "-z")
    trees = {}
    for block in listing.rstrip("\0").split("\0\0"):
        row = dict(field.partition(" ")[::2] for field in block.split("\0"))
        trees[Path(row["worktree"]).resolve()] = row
    return trees


def owned(root, path, ref):
    trees = worktrees(root)
    row = trees.get(path, {})
    require(row and "locked" not in row and "prunable" not in row and "bare" not in row,
            f"Worktree is missing, locked or unsafe: {path}")
    require((row.get("branch") == ref if ref else "detached" in row)
            and Path(git(path, "rev-parse", "--show-toplevel").strip()).resolve() == path,
            f"Worktree has changed identity: {path}")
    if ref:
        require(sum(item.get("branch") == ref for item in trees.values()) == 1,
                f"Branch is checked out in multiple worktrees: {ref}")


def configuration(data):
    checks = []
    for entry in data["checks"]:
        check = {"cwd": ".", "timeout_seconds": 300, **entry}
        slug(check["id"])
        argv, cwd, timeout = (check[key] for key in ("argv", "cwd", "timeout_seconds"))
        require(isinstance(argv, list) and argv and all(
            isinstance(arg, str) and arg and "\0" not in arg for arg in argv),
            f"Invalid check command: {check['id']}")
        require(cwd and "\0" not in cwd and not Path(cwd).is_absolute() and ".." not in Path(cwd).parts,
                f"Invalid check directory: {cwd}")
        require(type(timeout) in (int, float) and math.isfinite(timeout) and timeout > 0,
                f"Invalid check timeout: {check['id']}")
        checks.append({key: check[key] for key in ("id", "argv", "cwd", "timeout_seconds")})
    require(checks and len({check["id"] for check in checks}) == len(checks),
            "Expected distinct required checks.")
    return checks


def fingerprint(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


@contextmanager
def source_locks(project):
    directory = safe(project, RUNS)
    with ExitStack() as stack:
        descriptors = []
        for name in RUN_LOCKS:
            path = safe(directory, name)
            builder = name == ".builder.lock"
            # The Coordinator lock already prevents a new dispatch. Older
            # helpers interpret an unexpected Builder lock as a run ID.
            if builder and not path.exists():
                continue
            require(not path.exists() or path.is_file(), f"Invalid checkout lock: {path}")
            lock = stack.enter_context(path.open("r+" if builder else "a"))
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Refused(f"Checkout is busy: {path}") from None
            descriptors.append(lock.fileno())
        yield descriptors


def judge_runs(project, ids):
    """Open the runs with the Factory's own modules, which decide whether the first is complete.

    The runs can be pinned to another Factory revision. The saved evidence is
    judged by the rules beside this script. Only preparation loads the Factory.
    Later steps compare the hashes it recorded, so they still work once main
    contains newer Factory sources.
    """
    # Avoid cached bytecode, as the Factory helper does.
    sys.dont_write_bytecode = True
    sys.pycache_prefix = os.devnull
    # Load the package beside this script and nothing else from the checkout.
    sys.path.insert(0, str(FACTORY))
    import neumann_factory
    sys.path.remove(str(FACTORY))
    from neumann_factory import common, run as factory_run

    try:
        runs = [factory_run.Run.read(project, run_id) for run_id in ids]
        for run in runs:
            active = [item["invocation_id"] for item in run.sessions.summary().unsettled
                      if item["outcome"] == "running"]
            require(run.progress.phase in common.TERMINAL and not run.captured.unfinished and not active,
                    f"Run {run.facts.run_id} must be complete or cancelled, with no unfinished check or live worker.")
        delivery = runs[0]
        require(delivery.progress.phase == "complete", "The delivery run must be complete.")
        agreement = "\n".join(delivery.read_agreement())
        problems = delivery.evidence.completion_problems(delivery.progress)
        require(not problems, "The delivery run no longer qualifies: " + "; ".join(problems))
    except common.Refused as error:
        raise Refused(str(error)) from error
    relied_on = [*delivery.progress.agreement, *delivery.captured.relied_on]
    return runs, agreement, {item["path"]: item["sha256"] for item in relied_on}


def select_changes(project, feature, agreement):
    """Return the OpenSpec changes that the agreement cites and that are still active in the feature."""
    cited = sorted(set(PROPOSAL_REFERENCE.findall(agreement)) - {"archive"})
    return [change for change in cited
            if git(project, "ls-tree", "-z", feature, "--", f"openspec/changes/{change}/proposal.md")]


def unseen_commits(primary, attempt):
    """List the commits on main that are absent from the history the Verifier reviewed."""
    return git(primary, "log", "--format=%h %s", f"{attempt['feature']}..{attempt['tip']}").splitlines()


def describe_unseen(commits):
    if not commits:
        return "The Verifier reviewed a commit that includes all of local main."
    return "\n  ".join([f"Commits on local main that the Verifier did not see: {len(commits)}", *commits])


def verify_source(attempt, *, verify_artifacts=True):
    """Require the clean feature, its exact run records and the evidence judged at preparation."""
    primary, project = (Path(attempt[key]) for key in ("primary", "project"))
    owned(primary, project, attempt["feature_ref"])
    observed = observe(project)
    require(clean(observed) and observed["head"] == attempt["feature"]
            and observed["ref"] == attempt["feature_ref"], "Feature checkout is dirty or has drifted.")
    directory = safe(project, RUNS)
    require(set(attempt["records"]) == {item.name for item in directory.iterdir() if item.name not in RUN_LOCKS},
            "A run was added to or removed from the feature checkout after preparation. Prepare again.")
    require(all(hashlib.sha256(read_bytes(safe(directory, Path(run_id) / "run.json"))).hexdigest() == expected
                for run_id, expected in attempt["records"].items()), "Run records changed after preparation.")
    if verify_artifacts:
        verify_evidence(directory, attempt)


def verify_evidence(runs, attempt):
    """Compare the files behind the completion decision, in the checkout or its archive."""
    for name, expected in attempt["evidence"].items():
        path = safe(runs / attempt["runs"][0], name)
        require(path.is_file() and fingerprint(path) == expected, f"Run evidence missing or changed: {path}")


def target(attempt, *, expected=True):
    primary = Path(attempt["primary"])
    require(next(iter(worktrees(primary))) == primary, "Use the primary worktree for main.")
    owned(primary, primary, MAIN)
    observed = observe(primary)
    require(observed["ref"] == MAIN and clean(observed), "The primary worktree must be clean on main.")
    if expected:
        require(observed["head"] == attempt["tip"], "Target moved. Prepare again, then check and name the new candidate.")
    return observed


def capture(root, directory, definition, locks, *, checkout=None):
    directory.mkdir()
    result = {**definition, "before": observe(root), "started_at": datetime.now(timezone.utc).isoformat(),
              "exit_status": None, "outcome": "running"}
    save(directory / "result.json", result)
    try:
        if checkout is not None:
            require(result["before"] == checkout, "Candidate changed before executing a check.")
        env = CHECK_ENV
        if definition["argv"][0] == "pnpm":
            # Detached worktrees share the primary's installed developer tools.
            binaries = next(iter(worktrees(root))) / "node_modules/.bin"
            env = {**CHECK_ENV, "PATH": os.pathsep.join([str(binaries), os.environ["PATH"]])}
        with (directory / "stdout").open("xb") as stdout, (directory / "stderr").open("xb") as stderr:
            cwd = safe(root, definition["cwd"])
            with subprocess.Popen(definition["argv"], cwd=cwd, stdout=stdout, stderr=stderr, env=env,
                                  start_new_session=True, pass_fds=locks) as process:
                try:
                    result["pid"] = process.pid
                    save(directory / "result.json", result)
                    result["exit_status"] = process.wait(timeout=definition["timeout_seconds"])
                    result["outcome"] = "passed" if result["exit_status"] == 0 else "failed"
                except BaseException:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait()
                    raise
    except subprocess.TimeoutExpired:
        result["outcome"] = "timeout"
    except (OSError, Refused) as error:
        result.update(outcome="unavailable", error=str(error))
    except KeyboardInterrupt:
        result["outcome"] = "interrupted"
        raise
    finally:
        result["finished_at"] = datetime.now(timezone.utc).isoformat()
        save(directory / "result.json", result)
        result["after"] = observe(root)
        save(directory / "result.json", result)
    return result


def preparation_step(root, folder, label, argv, locks):
    record = capture(root, folder / f"{label}-{uuid.uuid4().hex[:8]}",
                     {"argv": argv, "cwd": ".", "timeout_seconds": 120}, locks)
    require(record["outcome"] == "passed", f"{label} failed. Inspect {folder} and the candidate at {root}.")


def candidate_owner(attempt):
    primary, candidate = (Path(attempt[key]) for key in ("primary", "worktree"))
    owned(primary, candidate, "")
    require(str(git_dir(candidate)) == attempt["git_dir"], "Candidate worktree has changed identity.")
    return candidate


def finish_prepare(path, attempt):
    with source_locks(Path(attempt["project"])) as locks:
        verify_source(attempt)
        target(attempt)
        require("candidate" not in attempt, "This attempt is already prepared. Use a new attempt for changes.")
        candidate = candidate_owner(attempt)
        for change in attempt["changes"]:
            if not still_archived(candidate, attempt["archived"].get(change)):
                if attempt["archived"].pop(change, None):
                    # The checkout went back to before this archive, so the change starts over.
                    attempt.pop("replayed")
                    archive_start_path(path, change).unlink()
                    save(path, attempt)
                archive_change(path, attempt, candidate, change, locks)
        observed = observe(candidate)
        require(clean(observed) and not observed["ref"], "Finish the detached rebase and commit any resolution.")
        linear(candidate, attempt["tip"], observed["head"])
        require(observed["head"] != attempt["tip"], "Local main already contains the verified feature.")
        attempt["candidate"] = observed
        attempt.setdefault("replayed", observed["head"])
        save(path, attempt)
        print(f"Verified source: {attempt['feature']}\nExpected main: {attempt['tip']}\n"
              f"{describe_unseen(attempt['unseen'])}\n"
              f"OpenSpec changes archived: {', '.join(attempt['changes']) or 'none, the agreement cites no active change'}\n"
              f"Candidate: {observed['head']}\nReview checkout: {candidate}\nAttempt: {path}")


def archive_start_path(path, change):
    return path.parent / f"archive-start-{change}.json"


def still_archived(candidate, archived):
    """Say if the candidate still contains this archive commit and the archive it made."""
    if archived is None:
        return False
    commit, folders = archived["commit"], (archived["active"], archived["archive"])
    return (ancestor(candidate, commit, "HEAD")
            and git(candidate, "ls-tree", "-z", commit, "--", *folders)
            == git(candidate, "ls-tree", "-z", "HEAD", "--", *folders))


def archive_change(path, attempt, candidate, change, locks):
    """Sync and archive one delivered OpenSpec change in its own commit. A retry continues an interrupted one."""
    project, current = Path(attempt["project"]), observe(candidate)
    active = Path("openspec/changes") / change
    active_path = safe(candidate, active)
    archive = Path("openspec/changes/archive")
    archive_start = archive_start_path(path, change)
    started = archive_start.exists()
    recovering = started and not active_path.exists()
    require(not current["ref"] and (clean(current) or
            (recovering and not current["operations"] and not current["hidden_index_entries"])),
            "Finish the detached rebase and commit any resolution.")
    linear(candidate, attempt["tip"], current["head"])
    replay = read(archive_start)["replayed"] if started else current["head"]
    safe(candidate, archive)
    require(git(candidate, "ls-tree", "-z", replay, "--", active)
            == git(project, "ls-tree", "-z", attempt["feature"], "--", active),
            "The replayed OpenSpec change differs from the verified feature.")
    if active_path.is_dir():
        require(replay == current["head"], "Candidate changed during OpenSpec archival.")
        save(archive_start, {"replayed": replay})
        preparation_step(candidate, path.parent, "openspec-archive",
                         ["pnpm", "spec", "archive", change, "--yes"], locks)
    else:
        require(recovering, "Active OpenSpec change is missing from the candidate.")
    require(oid(candidate, "HEAD") == replay, "HEAD changed during OpenSpec archival.")
    archive_root = safe(candidate, archive)
    existing = {candidate / name for name in
                git(candidate, "ls-tree", "--name-only", "-z", replay, "--", f"{archive}/").split("\0")}
    archives = [entry.relative_to(candidate) for entry in archive_root.glob("*") if entry not in existing]
    date_prefix = r"[0-9]{4}-[0-9]{2}-[0-9]{2}-"
    archive_name = re.escape(change) if re.match(date_prefix, change) else date_prefix + re.escape(change)
    require(len(archives) == 1 and re.fullmatch(archive_name, archives[0].name)
            and safe(candidate, archives[0]).is_dir()
            and safe(candidate, archives[0] / "proposal.md").is_file()
            and not safe(candidate, active).exists(), "Expected a single OpenSpec change archive.")
    allowed = [active, archives[0]]
    allowed.extend(Path("openspec/specs") / item.parent.name / "spec.md"
                   for item in (project / active / "specs").glob("*/spec.md"))
    unstaged = git(candidate, "diff", "--name-only", "--no-renames", "-z", "--")
    staged = git(candidate, "diff", "--cached", "--name-only", "--no-renames", "-z", replay, "--")
    untracked = git(candidate, "ls-files", "--others", "--exclude-standard", "-z")
    pending = set((unstaged + untracked).split("\0")) - {""}
    changed = pending.union(staged.split("\0")) - {""}
    require(all(any(Path(name).is_relative_to(scope) for scope in allowed)
                for name in changed), "OpenSpec changed unrelated paths.")
    # During recovery a staged deletion is already absent from the index.
    if pending:
        git(candidate, "--literal-pathspecs", "add", "-A", "--", *sorted(pending))
    git(candidate, "commit", "-m", f"Archive OpenSpec change {change}")
    observed = observe(candidate)
    require(clean(observed) and not observed["ref"], "Candidate is dirty after archival.")
    attempt.setdefault("replayed", replay)
    attempt["archived"][change] = {"commit": observed["head"], "active": str(active), "archive": str(archives[0])}
    save(path, attempt)


def prepare(args):
    project = args.project.resolve(strict=True)
    primary = next(iter(worktrees(project)))
    require(project != primary and not primary.is_relative_to(project),
            "Use a dedicated feature worktree separate from the primary worktree.")
    require(os.environ.get("HOME") and Path.home().is_absolute(), "Use an absolute HOME for the external archive.")
    feature_ref = "refs/heads/" + args.feature_branch
    git(primary, "check-ref-format", feature_ref)
    require(feature_ref != MAIN and git(primary, "show-ref", "--verify", feature_ref),
            "Use a dedicated local feature branch.")
    owned(primary, project, feature_ref)
    with source_locks(project) as locks:
        saved = {item.name for item in safe(project, RUNS).iterdir() if item.name not in RUN_LOCKS}
        require(args.run in saved, f"Run not found in the feature checkout: {args.run}")
        runs = [slug(item) for item in [args.run, *sorted(saved - {args.run})]]
        records = {item: hashlib.sha256(read_bytes(safe(project, RUNS / item / "run.json"))).hexdigest()
                   for item in runs}
        judged, agreement, evidence = judge_runs(project, runs)
        feature = exact_commit(primary, judged[0].progress.candidate["commit"])
        changes = select_changes(project, feature, agreement)
        project_id = slug(read(safe(project, CONFIG))["project_id"])
        archive = (Path.home().resolve() / ".local/share/neumann-factory/archive"
                   / project_id / RUNS)
        require(not archive.is_relative_to(project) and not archive.is_relative_to(primary),
                "The evidence archive must be outside the project worktrees.")
        attempt = {"primary": str(primary), "project": str(project), "feature_ref": feature_ref,
                   "feature": feature, "runs": runs, "project_id": project_id,
                   "changes": changes, "archived": {}, "archive": str(archive), "records": records, "evidence": evidence}
        attempt["tip"] = target(attempt, expected=False)["head"]
        attempt["base"] = git(primary, "merge-base", attempt["tip"], feature).strip()
        attempt["unseen"] = unseen_commits(primary, attempt)
        require(not git(primary, "rev-list", "-1", "--merges", f"{attempt['tip']}..{feature}"),
                "The verified feature introduces merge commits.")
        require(all(run.facts.project_id == project_id for run in judged), "A run belongs to another project.")
        verify_source(attempt)
        checks = configuration(read(safe(project, CONFIG)))
        require(checks == configuration(judged[0].progress.config),
                "The feature's required checks differ from the completed run.")
        pinned = {commit for run in judged for commit in
                  (run.facts.starting_commit, (run.progress.candidate or {}).get("commit")) if commit}
        attempt.update(source_checks=checks, revisions=sorted(exact_commit(primary, item) for item in pinned))
        artifacts = safe(project, RUNS / runs[0] / "artifacts")
        artifacts.mkdir(exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="landing-", dir=artifacts))
        candidate = Path(tempfile.mkdtemp(prefix="neumann-candidate-")).resolve()
        require(not candidate.is_relative_to(project) and not candidate.is_relative_to(primary),
                "The candidate worktree must be outside the source and primary worktrees.")
        attempt["worktree"] = str(candidate)
        path = folder / "attempt.json"
        save(path, attempt)
        print(f"Attempt: {path}\nDetached candidate worktree: {candidate}", flush=True)
        git(primary, "worktree", "add", "--detach", candidate, feature)
        attempt["git_dir"] = str(git_dir(candidate))
        save(path, attempt)
        preparation_step(candidate, folder, "rebase",
                         ["git", "-c", "rebase.updateRefs=false", "rebase", "--no-autostash",
                          "--no-fork-point", "--no-rebase-merges", attempt["tip"]], locks)
    finish_prepare(path, attempt)


@contextmanager
def branch_lock(primary, run):
    common = Path(git(primary, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()).resolve()
    lock = safe(common, "neumann-factory/" + MAIN + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        lock.mkdir()
    except FileExistsError:
        raise Refused(f"Target lock is held at {lock}. Inspect its owner before retrying.") from None
    owner = lock / "owner"
    try:
        owner.write_text(f"update={run}\npid={os.getpid()}\n")
        yield
    finally:
        owner.unlink(missing_ok=True)
        lock.rmdir()


def land(path, attempt, args):
    primary, project = (Path(attempt[key]) for key in ("primary", "project"))
    candidate = attempt["candidate"]
    require(args.candidate == candidate["head"],
            f"Name the exact prepared candidate that you checked. This attempt prepared {candidate['head']}.")
    print(describe_unseen(attempt["unseen"]), flush=True)
    with source_locks(project) as locks:
        verify_source(attempt)
        target(attempt)
        checkout = candidate_owner(attempt)
        require(observe(checkout) == candidate, "Prepared candidate is dirty or has changed.")
        linear(primary, attempt["tip"], candidate["head"])
        config = read(safe(checkout, CONFIG))
        require(config["project_id"] == attempt["project_id"], "Combined project identity changed.")
        checks = attempt["source_checks"].copy()
        checks.extend(check for check in configuration(config) if check not in checks)
        run = Path(tempfile.mkdtemp(prefix="checks-", dir=path.parent))
        save(run / "request.json", {"candidate": candidate["head"], "expected_tip": attempt["tip"],
                                   "feature": attempt["feature"], "unseen": attempt["unseen"], "checks": checks})
        print(f"Check evidence: {run}", flush=True)
        passed = True
        for number, check in enumerate(checks, 1):
            result = capture(checkout, run / f"{number:02d}-{check['id']}", check, locks, checkout=candidate)
            require(result["after"] == candidate, "Candidate changed while running checks.")
            passed = passed and result["outcome"] == "passed"
        require(passed, f"Required checks failed. Inspect {run}.")
        verify_source(attempt)
        with branch_lock(primary, attempt["runs"][0]):
            verify_source(attempt, verify_artifacts=False)
            require(observe(candidate_owner(attempt)) == candidate, "Checked candidate has drifted.")
            before = target(attempt)
            linear(primary, attempt["tip"], candidate["head"])
            # Persist intent before the update so an interrupted merge can be reconciled.
            receipt = {"landing": candidate["head"], "checks": run.name, "before": before}
            save(path.parent / "update.json", receipt)
            git(primary, "merge", "--ff-only", "--no-overwrite-ignore", "--no-autostash", candidate["head"])
            print(f"Landed {candidate['head']} on local main.", flush=True)
            receipt["after"] = target(attempt, expected=False)
            save(path.parent / "update.json", receipt)
            require(receipt["after"]["head"] == candidate["head"], "Unexpected target after fast-forward.")
        # Keep the source available until the installed helper can inspect the checked landing.
        record_feedback(path, attempt, args.feedback_handoff)


def record_feedback(path, attempt, handoff):
    primary, project = (Path(attempt[key]) for key in ("primary", "project"))
    diagnostic = path.with_name("feedback-outcome.json")
    run_id = attempt["runs"][0]
    try:
        if not handoff:
            setting = subprocess.run(["git", "-C", str(project), "config", "--local", "--get-all",
                                      "neumannFactory.observerFeedback"], env=GIT_ENV, capture_output=True)
            require(setting.returncode in {0, 1} and not setting.stderr, "Cannot read Observer feedback opt-in.")
            if setting.stdout != b"true\n":
                return
        evidence = path.relative_to(project / RUNS / run_id / "artifacts")
        argv = [sys.executable, str(safe(primary, "neumann-factory")), "--project", str(project),
                "feedback", "outcome", "landing", "--run", run_id, "--evidence", str(evidence)]
        if handoff:
            argv += ["--handoff", handoff]
        result = subprocess.run(argv, cwd=project, env=CHECK_ENV, capture_output=True, text=True, timeout=15)
        report = {"status": "unavailable", "exit_code": result.returncode,
                  "stdout": result.stdout, "stderr": result.stderr}
        if result.returncode == 0:
            outcome = json.loads(result.stdout)
            require(outcome["outcome"] == "landing" and outcome["commit"] == attempt["candidate"]["head"],
                    "Observer feedback confirmed a different outcome.")
            report["status"] = "recorded"
    except (OSError, Refused, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        report = {"status": "unavailable", "error": str(error)}
    try:
        save(diagnostic, {**report, "handoff": handoff, "landing": attempt["candidate"]["head"]})
    except OSError as error:
        print(f"Observer feedback diagnostic unavailable: {error}", file=sys.stderr)
    if report["status"] != "recorded":
        print("Observer feedback outcome unavailable. Inspect feedback-outcome.json in the landing artifacts.",
              file=sys.stderr)


def inventory(directory):
    """Compare ordinary archive entries without following links or reading special files."""
    require(directory.is_dir() and directory.resolve() == directory, f"Unsafe evidence directory: {directory}")
    contents = {}
    for current, dirs, files in os.walk(directory, onerror=lambda error: require(False, str(error))):
        for name in dirs + files:
            path = Path(current) / name
            mode = path.lstat().st_mode
            require(stat.S_ISDIR(mode) or stat.S_ISREG(mode), f"Unsafe evidence entry: {path}")
            contents[path.relative_to(directory)] = (mode, fingerprint(path) if stat.S_ISREG(mode) else None)
    return contents


def archive_run(source, destination):
    expected = inventory(source)
    if not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".landing-", dir=destination.parent) as temporary:
            copy = Path(temporary) / "run"
            shutil.copytree(source, copy, symlinks=True)
            require(inventory(copy) == expected == inventory(source), f"Evidence changed during copy: {source}")
            copy.rename(destination)
    require(inventory(destination) == expected, f"Existing archive differs: {destination}")


def preserve_source(primary, attempt, bundle, *, create):
    landed, feature = attempt["candidate"]["head"], attempt["feature"]
    refs = {}
    if not ancestor(primary, feature, landed):
        refs[attempt["feature_ref"]] = feature
    for revision in attempt["revisions"]:
        if not ancestor(primary, revision, feature) and not ancestor(primary, revision, landed):
            refs[f"refs/neumann-factory/landing/{revision}"] = revision
    if not refs:
        return
    if not bundle.exists() and create:
        with tempfile.TemporaryDirectory(prefix=".bundle-", dir=bundle.parent) as temporary:
            directory = Path(temporary)
            storage = directory / "objects.git"
            # Name detached historical commits in an isolated object store, leaving
            # the delivery repository's refs untouched.
            object_format = git(primary, "rev-parse", "--show-object-format").strip()
            git(directory, "init", "-q", "--bare", "--object-format=" + object_format, storage)
            objects = git(primary, "rev-parse", "--path-format=absolute", "--git-path", "objects")
            (storage / "objects/info/alternates").write_text(objects)
            for ref, revision in refs.items():
                git(storage, "update-ref", ref, revision)
            path = directory / "feature.bundle"
            git(storage, "bundle", "create", path, *refs, "^" + landed)
            path.rename(bundle)
    require(not bundle.is_symlink() and bundle.is_file(), f"Missing or unsafe source bundle: {bundle}")
    git(primary, "bundle", "verify", bundle)
    require(set(git(primary, "bundle", "list-heads", bundle).splitlines())
            == {f"{revision} {ref}" for ref, revision in refs.items()},
            "Bundle does not preserve the recorded original commits.")


def removable(primary, path, *, allowed=None):
    nested = [tree for tree in worktrees(primary) if tree != path and tree.is_relative_to(path)]
    require(not nested, f"Nested worktrees prevent removal: {path}")
    ignored = git(path, "ls-files", "--others", "--ignored", "--exclude-standard", "-z")
    require(all(Path(name).is_relative_to(allowed) for name in ignored.split("\0") if name)
            if allowed else not ignored, f"Ignored files prevent removal: {path}")


def remove_candidates(primary, artifacts, project, landed):
    for path in sorted(artifacts.glob("landing-*/attempt.json")):
        attempt = read(safe(artifacts, path.relative_to(artifacts)))
        require(attempt["primary"] == str(primary) and attempt["project"] == str(project),
                f"Candidate attempt belongs to another delivery: {path}")
        candidate = Path(attempt["worktree"])
        if not candidate.exists() and not candidate.is_symlink():
            require(candidate not in worktrees(primary), f"Missing registered worktree: {candidate}")
            continue
        candidate_owner(attempt)
        observation = observe(candidate)
        known = (observation == attempt["candidate"] if "candidate" in attempt else
                 observation["head"] == attempt["feature"] or ancestor(primary, observation["head"], landed))
        require(clean(observation) and known,
                f"Candidate has unresolved work or has changed: {candidate}")
        removable(primary, candidate)
        git(primary, "worktree", "remove", candidate)


def cleanup(path, attempt):
    primary, project, archive = (Path(attempt[key]) for key in ("primary", "project", "archive"))
    run_id = attempt["runs"][0]
    relative = Path(run_id) / "artifacts" / path.parent.name
    source_attempt = project / RUNS / relative / path.name
    archived_attempt = safe(archive, relative / path.name)
    require(path in (source_attempt, archived_attempt), "Use the source or archived attempt record.")
    receipt = read(path.parent / "update.json")
    landed = attempt["candidate"]["head"]
    require(landed == receipt["landing"] and ancestor(primary, landed, oid(primary, MAIN)),
            "Local main does not contain the recorded landing.")
    print(f"Landing confirmed at {landed}. Checking cleanup under {archive}.", flush=True)
    if project.exists() or project.is_symlink():
        with source_locks(project):
            verify_source(attempt)
            removable(primary, project, allowed=RUNS)
            preserve_source(primary, attempt, source_attempt.with_name("feature.bundle"), create=True)
            for item in reversed(attempt["runs"]):  # Confirm the linked runs before the delivery run.
                archive_run(safe(project, RUNS / item), safe(archive, item))
            print(f"Archived attempt: {archived_attempt}", flush=True)
            for item in attempt["runs"]:
                remove_candidates(primary, safe(project, RUNS / item / "artifacts"), project, landed)
            require(ancestor(primary, landed, oid(primary, MAIN)), "Target no longer contains the recorded landing.")
            verify_source(attempt)
            removable(primary, project, allowed=RUNS)
            git(primary, "worktree", "remove", project)
    # Continue here after interruption or failure following worktree removal.
    require(project not in worktrees(primary), f"Feature worktree is still registered: {project}")
    require(read(archived_attempt) == attempt and read(archived_attempt.with_name("update.json")) == receipt,
            "Archived landing record differs.")
    for item, expected in attempt["records"].items():
        record = safe(archive, Path(item) / "run.json")
        require(record.is_file() and fingerprint(record) == expected, f"Archived run record differs: {item}")
    verify_evidence(archive, attempt)
    preserve_source(primary, attempt, archived_attempt.with_name("feature.bundle"), create=False)
    ref = attempt["feature_ref"]
    require(ref.startswith("refs/heads/") and ref != MAIN, "Unsafe feature branch.")
    require(ancestor(primary, landed, oid(primary, MAIN)), "Target no longer contains the recorded landing.")
    require(not any(row.get("branch") == ref for row in worktrees(primary).values()),
            f"Feature branch is still in use: {ref}")
    current = git(primary, "for-each-ref", "--format=%(refname) %(objectname) %(symref)", ref).splitlines()
    exact = [row for row in current if row.partition(" ")[0] == ref]
    if exact:
        require(exact == [f'{ref} {attempt["feature"]} '], "Feature branch moved or became symbolic.")
        git(primary, "update-ref", "--no-deref", "-d", ref, attempt["feature"])
    print(f"Cleanup complete. Archived attempt: {archived_attempt}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    preparation = commands.add_parser("prepare", help="rebase and archive any OpenSpec change in a detached worktree")
    preparation.add_argument("--project", required=True, type=Path)
    for name in ("run", "feature-branch"):
        preparation.add_argument("--" + name, required=True)
    resume = commands.add_parser("finish-prepare", help="finish preparation after local setup or rebase resolution")
    update = commands.add_parser("land", help="run every required check, fast-forward, archive and clean up")
    update.add_argument("--candidate", required=True, metavar="COMMIT", help="full ID of the prepared candidate you checked")
    update.add_argument("--feedback-handoff", metavar="TOKEN", help="record the approved Observer handoff before cleanup")
    recovery = commands.add_parser("cleanup", help="retry evidence archive and cleanup after landing")
    for command in (resume, update, recovery):
        command.add_argument("attempt", type=Path)
    args = parser.parse_args()
    # Repository-selection variables would make -C and the ownership checks ambiguous.
    for variable in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_NAMESPACE",
                     "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_GRAFT_FILE"):
        require(variable not in os.environ, f"Unset {variable} before running local delivery.")
    if args.action == "prepare":
        prepare(args)
    else:
        path = args.attempt.resolve(strict=True)
        attempt = read(path)
        if args.action != "cleanup":
            source = Path(attempt["project"]) / RUNS / attempt["runs"][0] / "artifacts"
            require(path == safe(source, Path(path.parent.name) / "attempt.json")
                    and path.parent.name.startswith("landing-"), "Use the source attempt record.")
        if args.action == "finish-prepare":
            finish_prepare(path, attempt)
        else:
            if args.action == "land":
                land(path, attempt, args)
            try:
                cleanup(path, attempt)
            except (Refused, OSError, ValueError, KeyError, TypeError, IndexError) as error:
                raise Refused(f"Cleanup incomplete. Check the landing receipt before retrying cleanup. {error}") from error


if __name__ == "__main__":
    # Keep in-process waits and lock release on the exception path.
    def interrupt(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGHUP, interrupt)
    try:
        main()
    except (Refused, OSError, ValueError, KeyError, TypeError, IndexError) as error:
        sys.exit(f"Local delivery stopped: {error}")
    except KeyboardInterrupt:
        sys.exit("Local delivery interrupted. Inspect the recorded attempt before retrying.")
