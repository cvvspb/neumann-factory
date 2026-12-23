#!/usr/bin/env python3
"""Land a completed run, the specs of one change or edits to the root README on Neumann Factory's local main."""
import os
import sys

if __name__ == "__main__":
    FACTORY = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    # Python can search the Factory folder and tools/, by any spelling of their paths. Drop both, so that a stray file
    # there cannot replace a standard-library module. neumann-factory and tools/trace_run.py have the same lines.
    OWN = [folder for folder in (FACTORY, os.path.join(FACTORY, "tools")) if os.path.isdir(folder)]
    sys.path[:] = [entry for entry in sys.path if not os.path.isdir(entry or ".")
                   or not any(os.path.samefile(entry or ".", folder) for folder in OWN)]

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import re
import shutil
import signal
import stat
import tempfile
import uuid

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.pycache_prefix = os.devnull
    # Load the package beside this folder and nothing else from the checkout. All of it loads now, because a landing
    # can replace these files while this script runs.
    sys.path.insert(0, FACTORY)
    import neumann_factory
    sys.path.remove(FACTORY)

from neumann_factory import common, observer
from neumann_factory.common import (Refused, atomic, digest, explain, hold_lock, intact, local, now, read_json, require,
                                    slug)
from neumann_factory.evidence import OUTPUT_NAMES, run_command
from neumann_factory.project import effective_check, read_project_configuration, resolve_commit
from neumann_factory.run import Run, lock_builder, lock_checkout

MAIN = "refs/heads/main"
RUNS = Path(".agent/runs")
RUN_LOCKS = {".coordinator.lock", ".builder.lock"}
CHANGES = "openspec/changes"
CHANGE = "[a-zA-Z0-9][a-zA-Z0-9_-]*"
PROPOSAL_REFERENCE = re.compile(rf"(?<![\w./-])(?:\./)?{CHANGES}/({CHANGE})/proposal\.md(?![\w/-]|\.[\w])")
README = "README.md"
# How Git's raw log shows commits that only edit the README in place: modes, blob IDs, status and path.
README_EDITS = re.compile(r"(?::100644 100644 [0-9a-f]+ [0-9a-f]+ M\0README\.md\0)+")
ENVIRONMENT = {
    "GIT_NO_REPLACE_OBJECTS": "1",      # Judge and bundle the history as it is stored.
    "GIT_TERMINAL_PROMPT": "0",
    "PYTHONDONTWRITEBYTECODE": "1",     # An ignored file in the candidate blocks its removal.
    "OPENSPEC_TELEMETRY": "0",
    # The candidate has no dependencies of its own.
    "npm_config_verify_deps_before_run": "false", "pnpm_config_verify_deps_before_run": "false",
}
PROBLEMS = (Refused, OSError, ValueError, KeyError, TypeError, IndexError)


# Files and Git


def save(path, data):
    atomic(path, json.dumps(data, indent=2).encode() + b"\n")


def git(root, *args):
    return os.fsdecode(common.git(root, *args).stdout)


def git_dir(root, kind="--absolute-git-dir"):
    return Path(git(root, "rev-parse", "--path-format=absolute", kind).strip()).resolve()


def full_commit(root, revision):
    require(resolve_commit(root, revision) == revision, f"Expected a full commit ID: {revision}")
    return revision


def ancestor(root, older, newer):
    return not git(root, "rev-list", "-1", f"{newer}..{older}")


def listing(root, commit, *paths):
    """Return the modes and object IDs that a commit has at these paths."""
    return git(root, "ls-tree", "-z", commit, "--", *paths)


def require_no_merges(root, tip, commit):
    merge = git(root, "rev-list", "-1", "--merges", f"{tip}..{commit}").strip()
    require(not merge, f"Merge commit {merge} is not on local main. Only linear history can land.")


def require_linear(root, tip, candidate):
    require(ancestor(root, tip, candidate), "Candidate does not descend from the expected target tip.")
    require_no_merges(root, tip, candidate)


def hides_edits(root, *paths):
    """Say if Git was told to assume that a tracked file is unchanged, so that its status can miss an edit."""
    index = git(root, "ls-files", "-v", "-z", "--", *paths).split("\0")
    return any(entry and (entry[0] == "S" or entry[0].islower()) for entry in index)


def observe(root):
    directory = git_dir(root)
    entries = git(root, "status", "--porcelain=v2", "--branch", "--no-ahead-behind", "-z",
                  "--untracked-files=all", "--ignore-submodules=none").split("\0")
    head = entries[0].removeprefix("# branch.oid ")
    branch = entries[1].removeprefix("# branch.head ")
    return {"head": head, "ref": "" if branch == "(detached)" else "refs/heads/" + branch,
            "status": "\0".join(entry for entry in entries if not entry.startswith("# ")),
            "hidden_index_entries": hides_edits(root),
            "operations": [name for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD",
                                             "rebase-merge", "rebase-apply", "sequencer", "BISECT_START")
                           if (directory / name).exists()]}


def clean(observation):
    return (observation["head"] != "(initial)" and not observation["status"]
            and not observation["operations"] and not observation["hidden_index_entries"])


def worktrees(root):
    trees = {}
    for block in git(root, "worktree", "list", "--porcelain", "-z").rstrip("\0").split("\0\0"):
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


def target(primary, tip=None):
    """Return the clean primary checkout on main, which must still be at the tip if one is given."""
    require(next(iter(worktrees(primary))) == primary, "Use the primary worktree for main.")
    owned(primary, primary, MAIN)
    observed = observe(primary)
    require(observed["ref"] == MAIN and clean(observed), "The primary worktree must be clean on main.")
    require(tip in (None, observed["head"]), "Target moved. Prepare again, then check and name the new candidate.")
    return observed


# What lands. Each plan answers for one kind of landing. The runs and the scope of the saved attempt say which it is.


def kind_of(attempt):
    """Return "run", "specs" or "readme". A record that fits none of them authorizes nothing."""
    runs, scope = attempt["runs"], attempt["scope"]
    if runs and scope is None:
        return "run"
    require(not runs and isinstance(scope, str) and re.fullmatch(rf"{re.escape(README)}|{CHANGES}/{CHANGE}", scope),
            "This attempt record fits no kind of landing. It was changed after preparation.")
    return "readme" if scope == README else "specs"


def change_folder(name):
    if not re.fullmatch(CHANGE, name):
        raise argparse.ArgumentTypeError(f"invalid change name: {name}")
    return f"{CHANGES}/{name}"


def saved_runs(project):
    """Return the names of what .agent/runs holds. Removing the checkout deletes it, so nothing there is overlooked."""
    return {item.name for item in local(project, RUNS).iterdir()} - RUN_LOCKS


def project_settings(root):
    config, _ = read_project_configuration(root, require_documents=False, require_check_directories=False)
    return config["project_id"], [effective_check(check) for check in config["checks"]]


def plan_run(primary, project, tip, run_id):
    """Judge the runs of the checkout with the Factory's own rules, which decide whether the named one is complete.

    They can be pinned to another Factory revision. Later steps compare the hashes recorded here, so they
    still work once main contains newer Factory sources.
    """
    saved = saved_runs(project)
    require(run_id in saved, f"Run not found in the feature checkout: {run_id}")
    ids = [run_id, *sorted(saved - {run_id})]
    records = [{"path": f"{item}/run.json", "sha256": digest(local(project, RUNS / item / "run.json").read_bytes())}
               for item in ids]
    runs = [Run.read(project, item) for item in ids]
    for run in runs:
        active = any(item["outcome"] == "running" for item in run.sessions.summary().unsettled)
        require(run.progress.phase in common.TERMINAL and not run.captured.unfinished and not active,
                f"Run {run.facts.run_id} must be complete or cancelled, with no unfinished check or live worker.")
    delivery, completion = runs[0], runs[0].completion
    require(delivery.progress.phase == "complete", "The delivery run must be complete.")
    require(not completion.problem, f"The delivery run no longer qualifies: {completion.problem}")
    feature = full_commit(primary, delivery.progress.candidate["commit"])
    require_no_merges(primary, tip, feature)
    project_id, checks = project_settings(project)
    require(all(run.facts.project_id == project_id for run in runs), "A run belongs to another project.")
    require(checks == [effective_check(check) for check in delivery.progress.config["checks"]],
            "The feature's required checks differ from the completed run.")
    cited = sorted(set(PROPOSAL_REFERENCE.findall("\n".join(delivery.read_agreement()))) - {"archive"})
    pinned = {commit for run in runs for commit in
              (run.facts.starting_commit, (run.progress.candidate or {}).get("commit")) if commit}
    return {"feature": feature, "project_id": project_id, "source_checks": checks, "runs": ids,
            "evidence": records + [{"path": f"{run_id}/{item['path']}", "sha256": item["sha256"]}
                                   for item in completion.relied_on],
            "revisions": sorted(full_commit(primary, commit) for commit in pinned),
            "changes": [change for change in cited if listing(project, feature, f"{CHANGES}/{change}/proposal.md")],
            "unseen": git(primary, "log", "--format=%h %s", f"{feature}..{tip}").splitlines()}


def plan_specs(primary, project, tip, folder):
    """Take one folder from the tip of the branch, unless main has edits to it that the branch lacks."""
    feature = resolve_commit(project, "HEAD")
    require(listing(project, feature, f"{folder}/proposal.md"), f"The feature branch has no committed {folder}/proposal.md.")
    current = listing(primary, tip, folder)
    if current != listing(primary, feature, folder):
        bases = common.git(primary, "merge-base", "--all", tip, feature, ok=False).stdout.decode().split()
        require(bases and all(listing(primary, base, folder) == current for base in bases),
                f"Local main changed {folder} since the feature branch left it. Bring that edit into the branch first.")
    return {"feature": feature, "project_id": project_settings(primary)[0]}


def plan_readme(primary, project, tip):
    """Take the commits of the branch, if they edit nothing but the README."""
    require(not saved_runs(project), "This checkout holds runs. Land the completed one with --run.")
    feature = resolve_commit(project, "HEAD")
    require_no_merges(primary, tip, feature)
    require_readme_edits(primary, tip, feature)
    return {"feature": feature, "project_id": project_settings(project)[0]}


def require_readme_edits(root, tip, commit):
    """Look at each commit, because the net change hides an edit that was reverted."""
    history = git(root, "log", "--format=", "--raw", "-z", "--no-renames", f"{tip}..{commit}", "--")
    require(README_EDITS.fullmatch(history),
            "Only commits that edit nothing but the root README.md can land with --readme. Any other change needs a run.")


def require_scope(attempt, candidate):
    """Refuse a commit that changes more than the file or folder this landing is for. A run can change anything."""
    primary, tip, scope, kind = Path(attempt["primary"]), attempt["tip"], attempt["scope"], kind_of(attempt)
    if kind == "readme":
        require_readme_edits(primary, tip, candidate)
        require(listing(primary, tip, README) != listing(primary, candidate, README), "The README edits cancel out.")
    elif kind == "specs":
        changed = git(primary, "diff", "--name-only", "--no-renames", "-z", tip, candidate, "--").split("\0")
        require(git(primary, "rev-list", f"{tip}..{candidate}").count("\n") == 1
                and all(Path(name).is_relative_to(scope) for name in changed if name)
                and listing(primary, candidate, scope) == listing(primary, attempt["feature"], scope),
                f"The candidate must be one commit with {scope} exactly as on the feature branch and nothing else.")


def required_checks(attempt, candidate):
    """Read the checks from the candidate each time. The saved record can only add some, so damage to it leaves none out."""
    project_id, configured = project_settings(candidate)
    require(project_id == attempt["project_id"], "Combined project identity changed.")
    if kind_of(attempt) == "readme":
        links = [sys.executable, "-I", "-B", str(Path(__file__).resolve().with_name("readme_links.py"))]
        return [effective_check({"id": "diff", "argv": ["git", "diff", "--check", attempt["tip"], "HEAD", "--"]}),
                effective_check({"id": "links", "argv": links})]
    return attempt["source_checks"] + [check for check in configured if check not in attempt["source_checks"]]


# The source checkout


@contextmanager
def lock_source(attempt):
    """Keep other commands away from the source. A check that outlives this script still holds the locks it inherits.

    A checkout that stays can have a running worker, so such a landing only excludes another one of the same specs.
    """
    if kind_of(attempt) == "specs":
        path = git_dir(Path(attempt["primary"]), "--git-common-dir") / f"neumann-factory/{attempt['scope']}.lock"
        path.parent.mkdir(parents=True, exist_ok=True)
        with hold_lock(path, f"Another landing of {attempt['scope']} is running.") as lock:
            yield (lock,)
    else:
        project = Path(attempt["project"])
        with lock_checkout(project) as checkout, lock_builder(project) as builder:
            yield (checkout, *builder)


def verify_source(attempt):
    """Require the clean feature with the runs and evidence judged at preparation, or the folder of specs as committed."""
    primary, project, scope = Path(attempt["primary"]), Path(attempt["project"]), attempt["scope"]
    owned(primary, project, attempt["feature_ref"])
    if kind_of(attempt) == "specs":
        edits = git(project, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignore-submodules=none",
                    "--", scope)
        require(not edits and not hides_edits(project, scope), f"Commit or undo the edits to {scope} first.")
        require(listing(project, "HEAD", scope) == listing(project, attempt["feature"], scope),
                f"The feature branch changed {scope} after preparation. Prepare again.")
        return
    observed = observe(project)
    require(clean(observed) and observed["head"] == attempt["feature"]
            and observed["ref"] == attempt["feature_ref"], "Feature checkout is dirty or has drifted.")
    require(saved_runs(project) == set(attempt["runs"]),
            "A run was added to or removed from the feature checkout after preparation. Prepare again.")
    verify_evidence(project / RUNS, attempt)


def verify_evidence(runs, attempt):
    """Compare the run records and the files behind the completion decision, in the checkout or its archive."""
    recorded = {item["path"] for item in attempt["evidence"]}
    for run_id in attempt["runs"]:
        require(f"{run_id}/run.json" in recorded, f"No evidence is recorded for run {run_id}.")
    for item in attempt["evidence"]:
        require(intact(runs, item), f"Run evidence missing or changed: {runs / item['path']}")


def landing_home(attempt):
    """Return the folder for the attempts at a landing: beside the delivery run's artifacts, or in the archive."""
    if kind_of(attempt) == "run":
        return local(Path(attempt["project"]), RUNS / attempt["runs"][0] / "artifacts")
    return Path(attempt["archive"]) / "landings"


def archived(attempt, path):
    """Return where a path has its copy after cleanup. The evidence of a landing without a run is there from the start."""
    if kind_of(attempt) != "run":
        return path
    archive = Path(attempt["archive"])
    require(archive.is_absolute() and archive.resolve() == archive, f"Unsafe evidence archive: {archive}")
    return local(archive, path.relative_to(attempt["project"]))


# The candidate


def capture(root, folder, definition, locks, *, checkout=None):
    """Run one command in the candidate. Save what it ran on, printed and returned."""
    before = observe(root)
    require(checkout in (None, before), "Candidate changed before executing a check.")
    folder.mkdir()
    result = {**definition, "before": before, "started_at": now(), "outcome": "running", "exit_status": None,
              "output_paths": list(OUTPUT_NAMES)}
    save(folder / "result.json", result)
    env = None
    if definition["argv"][0] == "pnpm":
        # Detached worktrees share the primary's installed developer tools.
        binaries = next(iter(worktrees(root))) / "node_modules/.bin"
        env = {**os.environ, "PATH": os.pathsep.join([str(binaries), os.environ["PATH"]])}
    run_command(root, folder, result, definition, locks, env)
    save(folder / "result.json", result)
    result["after"] = observe(root)
    save(folder / "result.json", result)
    if result["outcome"] == "interrupted":
        raise KeyboardInterrupt
    return result


def preparation_step(root, folder, label, argv, locks):
    record = capture(root, folder / f"{label}-{uuid.uuid4().hex[:8]}",
                     {"id": label, "argv": argv, "cwd": ".", "timeout_seconds": 120}, locks)
    require(record["outcome"] == "passed", f"{label} failed. Inspect {folder} and the candidate at {root}.")


def candidate_owner(attempt):
    primary, candidate = (Path(attempt[key]) for key in ("primary", "worktree"))
    owned(primary, candidate, "")
    require(str(git_dir(candidate)) == attempt.get("git_dir"),
            f"Candidate worktree has changed identity or its preparation was interrupted: {candidate}")
    return candidate


def describe_unseen(commits):
    if not commits:
        return "The Verifier reviewed a commit that includes all of local main."
    return "\n  ".join([f"Commits on local main that the Verifier did not see: {len(commits)}", *commits])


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
    attempt = {"primary": str(primary), "project": str(project), "feature_ref": feature_ref,
               "scope": README if args.readme else args.specs,      # All that the candidate can change, or None for a run.
               "runs": [] if args.run is None else [args.run],
               "source_checks": [], "evidence": [], "revisions": [], "changes": [], "archived": {}}
    kind = kind_of(attempt)
    with lock_source(attempt) as locks:
        tip = attempt["tip"] = target(primary)["head"]
        if kind == "run":
            attempt.update(plan_run(primary, project, tip, args.run))
        elif kind == "specs":
            attempt.update(plan_specs(primary, project, tip, args.specs))
        else:
            attempt.update(plan_readme(primary, project, tip))
        verify_source(attempt)
        feature, scope = attempt["feature"], attempt["scope"]
        if kind == "specs" and listing(primary, tip, scope) == listing(primary, feature, scope):
            print(f"Local main already has {scope} exactly as on the feature branch. Nothing to land. Main: {tip}")
            return
        archive = (Path.home() / ".local/share/neumann-factory/archive" / attempt["project_id"]).resolve()
        require(not archive.is_relative_to(project) and not archive.is_relative_to(primary),
                "The evidence archive must be outside the project worktrees.")
        attempt["archive"] = str(archive)
        home = landing_home(attempt)
        home.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="landing-", dir=home))
        candidate = Path(tempfile.mkdtemp(prefix="neumann-candidate-")).resolve()
        require(not candidate.is_relative_to(project) and not candidate.is_relative_to(primary),
                "The candidate worktree must be outside the source and primary worktrees.")
        attempt["worktree"] = str(candidate)
        path = folder / "attempt.json"
        save(path, attempt)
        print(f"Attempt: {path}\nDetached candidate worktree: {candidate}", flush=True)
        if kind == "specs":
            start, steps = tip, {
                "restore": ["git", "restore", "--source", feature, "--staged", "--worktree", "--", scope],
                "commit": ["git", "commit", "-m", f"Propose OpenSpec change {Path(scope).name}"]}
        else:
            start, steps = feature, {
                "rebase": ["git", "-c", "rebase.updateRefs=false", "rebase", "--no-autostash",
                           "--no-fork-point", "--no-rebase-merges", tip]}
        git(primary, "worktree", "add", "--detach", candidate, start)
        attempt["git_dir"] = str(git_dir(candidate))
        save(path, attempt)
        for label, argv in steps.items():
            preparation_step(candidate, folder, label, argv, locks)
    finish_prepare(path, attempt)


def finish_prepare(path, attempt):
    with lock_source(attempt) as locks:
        verify_source(attempt)
        target(Path(attempt["primary"]), attempt["tip"])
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
        require_linear(candidate, attempt["tip"], observed["head"])
        require(observed["head"] != attempt["tip"], "Local main already contains this work.")
        require_scope(attempt, observed["head"])
        checks = required_checks(attempt, candidate)
        attempt["candidate"] = observed
        attempt.setdefault("replayed", observed["head"])
        save(path, attempt)
    print(f"Source: {attempt['feature']}\nExpected main: {attempt['tip']}")
    if attempt["runs"]:
        print(f"{describe_unseen(attempt['unseen'])}\nOpenSpec changes archived: "
              f"{', '.join(attempt['changes']) or 'none, the agreement cites no active change'}")
    print(f"Checks: {', '.join(check['id'] for check in checks)}\n"
          f"Candidate: {observed['head']}\nReview checkout: {candidate}\nAttempt: {path}")


def archive_start_path(path, change):
    return path.parent / f"archive-start-{change}.json"


def still_archived(candidate, archive):
    """Say if the candidate still contains this archive commit and the archive it made."""
    if archive is None:
        return False
    commit, folders = archive["commit"], (archive["active"], archive["archive"])
    return (ancestor(candidate, commit, "HEAD")
            and listing(candidate, commit, *folders) == listing(candidate, "HEAD", *folders))


def archive_change(path, attempt, candidate, change, locks):
    """Sync and archive one delivered OpenSpec change in its own commit. A retry continues an interrupted one."""
    project, current = Path(attempt["project"]), observe(candidate)
    active = Path(CHANGES) / change
    active_path = local(candidate, active)
    archive = Path(CHANGES) / "archive"
    archive_start = archive_start_path(path, change)
    started = archive_start.exists()
    recovering = started and not active_path.exists()
    require(not current["ref"] and (clean(current) or
            (recovering and not current["operations"] and not current["hidden_index_entries"])),
            "Finish the detached rebase and commit any resolution.")
    require_linear(candidate, attempt["tip"], current["head"])
    replay = read_json(archive_start)["replayed"] if started else current["head"]
    archive_root = local(candidate, archive)
    require(listing(candidate, replay, active) == listing(project, attempt["feature"], active),
            "The replayed OpenSpec change differs from the verified feature.")
    if active_path.is_dir():
        require(replay == current["head"], "Candidate changed during OpenSpec archival.")
        save(archive_start, {"replayed": replay})
        preparation_step(candidate, path.parent, "openspec-archive",
                         ["pnpm", "spec", "archive", change, "--yes"], locks)
    else:
        require(recovering, "Active OpenSpec change is missing from the candidate.")
    require(resolve_commit(candidate, "HEAD") == replay, "HEAD changed during OpenSpec archival.")
    existing = {candidate / name for name in
                git(candidate, "ls-tree", "--name-only", "-z", replay, "--", f"{archive}/").split("\0")}
    archives = [entry.relative_to(candidate) for entry in archive_root.glob("*") if entry not in existing]
    date_prefix = r"[0-9]{4}-[0-9]{2}-[0-9]{2}-"
    archive_name = re.escape(change) if re.match(date_prefix, change) else date_prefix + re.escape(change)
    require(len(archives) == 1 and re.fullmatch(archive_name, archives[0].name)
            and local(candidate, archives[0]).is_dir()
            and local(candidate, archives[0] / "proposal.md").is_file()
            and not local(candidate, active).exists(), "Expected a single OpenSpec change archive.")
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


# The landing


@contextmanager
def branch_lock(primary, path):
    """Hold main for one update. The folder outlives a killed script, because its Git process can still run."""
    lock = local(git_dir(primary, "--git-common-dir"), "neumann-factory/" + MAIN + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        lock.mkdir()
    except FileExistsError:
        raise Refused(f"Target lock is held at {lock}. Inspect its owner before retrying.") from None
    owner = lock / "owner"
    try:
        owner.write_text(f"attempt={path}\npid={os.getpid()}\n")
        yield
    finally:
        owner.unlink(missing_ok=True)
        lock.rmdir()


def land(path, attempt, named):
    """Check the candidate and advance main to it. Return the runs to review."""
    require("candidate" in attempt, "This attempt has no candidate yet. Finish its preparation.")
    primary, candidate, tip = Path(attempt["primary"]), attempt["candidate"], attempt["tip"]
    require(named == candidate["head"],
            f"Name the exact prepared candidate that you checked. This attempt prepared {candidate['head']}.")
    if attempt["runs"]:
        print(describe_unseen(attempt["unseen"]), flush=True)
    with lock_source(attempt) as locks:
        verify_source(attempt)
        target(primary, tip)
        checkout = candidate_owner(attempt)
        require(observe(checkout) == candidate, "Prepared candidate is dirty or has changed.")
        require_linear(primary, tip, candidate["head"])
        require_scope(attempt, candidate["head"])
        checks = required_checks(attempt, checkout)
        folder = Path(tempfile.mkdtemp(prefix="checks-", dir=path.parent))
        save(folder / "request.json", {"candidate": candidate["head"], "expected_tip": tip, "feature": attempt["feature"],
                                       "unseen": attempt.get("unseen"), "checks": checks})
        print(f"Check evidence: {folder}", flush=True)
        failed = []
        for number, check in enumerate(checks, 1):
            output = folder / f"{number:02d}-{check['id']}"
            result = capture(checkout, output, check, locks, checkout=candidate)
            require(result["after"] == candidate, "Candidate changed while running checks.")
            if result["outcome"] != "passed":
                failed.append(f"{check['id']} ({result['outcome']}, see {output})")
        require(not failed, f"Required checks failed: {', '.join(failed)}")
        verify_source(attempt)
        with branch_lock(primary, path):
            verify_source(attempt)
            require(observe(candidate_owner(attempt)) == candidate, "Checked candidate has drifted.")
            before = target(primary, tip)
            require_linear(primary, tip, candidate["head"])
            # Persist intent before the update so an interrupted merge can be reconciled.
            receipt = {"landing": candidate["head"], "checks": folder.name, "before": before}
            save(path.parent / "update.json", receipt)
            git(primary, "merge", "--ff-only", "--no-overwrite-ignore", "--no-autostash", candidate["head"])
            print(f"Landed {candidate['head']} on local main.", flush=True)
            receipt["after"] = target(primary)
            save(path.parent / "update.json", receipt)
            require(receipt["after"]["head"] == candidate["head"], "Unexpected target after fast-forward.")
        # Cleanup removes the run records that the Observer's briefs are made from.
        return [run_id for run_id in sorted(attempt["runs"]) if with_observer(prepare_review, attempt, run_id)]


def with_observer(step, attempt, run_id):
    """Take one step of a run's review. The landing is done, so a problem is only shown."""
    try:
        return step(attempt, run_id)
    except Exception as error:
        print(f"No Observer review of run {run_id}: {explain(error) or type(error).__name__}", file=sys.stderr)


def prepare_review(attempt, run_id):
    """Save the brief of a run that this landing completes. Return its ID, or None if it needs no review."""
    run = Run.read(Path(attempt["project"]), run_id)
    if run.progress.phase == "complete":
        return observer.prepare(run, "landed", attempt["candidate"]["head"])


def show_review(attempt, run_id):
    print(f"Waiting for the Observer's review of run {run_id}.", flush=True)
    try:
        print(observer.review(Path(attempt["primary"]), run_id), flush=True)
    except KeyboardInterrupt:
        raise Refused("The wait was interrupted.") from None


# Cleanup


def inventory(directory):
    """Compare ordinary archive entries without following links or reading special files."""
    require(directory.is_dir() and directory.resolve() == directory, f"Unsafe evidence directory: {directory}")
    contents = {}
    for current, dirs, files in os.walk(directory, onerror=lambda error: require(False, str(error))):
        for name in dirs + files:
            path = Path(current) / name
            mode = path.lstat().st_mode
            require(stat.S_ISDIR(mode) or stat.S_ISREG(mode), f"Unsafe evidence entry: {path}")
            contents[path.relative_to(directory)] = (mode, digest(path.read_bytes()) if stat.S_ISREG(mode) else None)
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


def remove_candidates(primary, attempt, landed):
    """Remove the candidate and those of other attempts at the same landing."""
    project = Path(attempt["project"])
    homes = [local(project, RUNS / run_id / "artifacts") for run_id in attempt["runs"]] or [landing_home(attempt)]
    for path in sorted(found for home in homes for found in home.glob("landing-*/attempt.json")):
        other = read_json(local(path.parents[1], path.relative_to(path.parents[1])))
        if any(other.get(key) != attempt[key] for key in ("primary", "project", "scope")):
            # Landings without a run share one folder. A run's own folder has no place for another delivery.
            require(not attempt["runs"], f"Candidate attempt belongs to another delivery: {path}")
            continue
        if not attempt["runs"] and other != attempt and ancestor(primary, landed, other["tip"]):
            continue  # It was prepared after this landing, for the next one.
        candidate = Path(other["worktree"])
        if not candidate.exists() and not candidate.is_symlink():
            require(candidate not in worktrees(primary), f"Missing registered worktree: {candidate}")
            continue
        candidate_owner(other)
        observation = observe(candidate)
        known = (observation == other["candidate"] if "candidate" in other else
                 observation["head"] == other["feature"] or ancestor(primary, observation["head"], landed))
        require(clean(observation) and known,
                f"Candidate has unresolved work or has changed: {candidate}")
        removable(primary, candidate)
        git(primary, "worktree", "remove", candidate)


def require_landed(primary, landed):
    require(ancestor(primary, landed, resolve_commit(primary, MAIN)), "Local main does not contain the recorded landing.")


def cleanup(path, attempt):
    primary, project = Path(attempt["primary"]), Path(attempt["project"])
    update = path.with_name("update.json")
    require(update.is_file(), f"This attempt has not landed. It has no {update}.")
    receipt = read_json(update)
    landed = attempt["candidate"]["head"]
    require(landed == receipt["landing"], "The landing record names another candidate.")
    require_landed(primary, landed)
    print(f"Landing confirmed at {landed}. Checking cleanup under {attempt['archive']}.", flush=True)
    if kind_of(attempt) == "specs":
        with lock_source(attempt):
            remove_candidates(primary, attempt, landed)
        print(f"Cleanup complete. The feature branch and its checkout stay. Archived attempt: {path}")
        return
    require_scope(attempt, landed)  # The source of a landing of specs has to stay, whatever the record says now.
    source = landing_home(attempt) / path.parent.name
    saved = archived(attempt, source / path.name)
    if project.exists() or project.is_symlink():
        with lock_source(attempt):
            verify_source(attempt)
            removable(primary, project, allowed=RUNS)
            preserve_source(primary, attempt, source / "feature.bundle", create=True)
            for run_id in reversed(attempt["runs"]):  # Confirm the linked runs before the delivery run.
                run = local(project, RUNS / run_id)
                archive_run(run, archived(attempt, run))
            print(f"Archived attempt: {saved}", flush=True)
            remove_candidates(primary, attempt, landed)
            require_landed(primary, landed)
            verify_source(attempt)
            removable(primary, project, allowed=RUNS)
            git(primary, "worktree", "remove", project)
    # Continue here after interruption or failure following worktree removal.
    require(project not in worktrees(primary), f"Feature worktree is still registered: {project}")
    require(read_json(saved) == attempt and read_json(saved.with_name("update.json")) == receipt,
            "Archived landing record differs.")
    verify_evidence(Path(attempt["archive"]) / RUNS, attempt)
    preserve_source(primary, attempt, saved.with_name("feature.bundle"), create=False)
    ref = attempt["feature_ref"]
    require(ref.startswith("refs/heads/") and ref != MAIN, "Unsafe feature branch.")
    require_landed(primary, landed)
    require(not any(row.get("branch") == ref for row in worktrees(primary).values()),
            f"Feature branch is still in use: {ref}")
    current = git(primary, "for-each-ref", "--format=%(refname) %(objectname) %(symref)", ref).splitlines()
    exact = [row for row in current if row.partition(" ")[0] == ref]
    if exact:
        require(exact == [f'{ref} {attempt["feature"]} '], "Feature branch moved or became symbolic.")
        git(primary, "update-ref", "--no-deref", "-d", ref, attempt["feature"])
    print(f"Cleanup complete. Archived attempt: {saved}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    preparation = commands.add_parser("prepare", help="make the candidate in a detached worktree")
    preparation.add_argument("--project", required=True, type=Path, help="checkout of the feature branch")
    preparation.add_argument("--feature-branch", required=True)
    kind = preparation.add_mutually_exclusive_group(required=True)
    kind.add_argument("--run", type=slug,
                      help="land this completed run, with the OpenSpec changes that its agreement cites archived")
    kind.add_argument("--specs", metavar="CHANGE", type=change_folder,
                      help=f"land only {CHANGES}/CHANGE as committed, and keep the feature branch and its checkout")
    kind.add_argument("--readme", action="store_true", help="land commits that edit only the root README.md")
    resume = commands.add_parser("finish-prepare", help="finish preparation after local setup or rebase resolution")
    update = commands.add_parser("land", help="run every required check, fast-forward, archive and clean up")
    update.add_argument("--candidate", required=True, metavar="COMMIT", help="full ID of the prepared candidate you checked")
    recovery = commands.add_parser("cleanup", help="retry evidence archive and cleanup after landing")
    for command in (resume, update, recovery):
        command.add_argument("attempt", type=Path)
    args = parser.parse_args()
    # Repository-selection variables would make -C and the ownership checks ambiguous.
    for variable in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_NAMESPACE",
                     "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_GRAFT_FILE"):
        require(variable not in os.environ, f"Unset {variable} before running local delivery.")
    os.environ.update(ENVIRONMENT)
    if args.action == "prepare":
        return prepare(args)
    path = args.attempt.resolve(strict=True)
    attempt = read_json(path)
    require("scope" in attempt, f"Another version of this script prepared {path}. Use that version.")
    source = landing_home(attempt) / path.parent.name / "attempt.json"
    copy = archived(attempt, source)
    require(path.parent.name.startswith("landing-") and (path == source or args.action == "cleanup" and path == copy),
            "Use the source attempt record, or the archived one for cleanup.")
    if args.action == "finish-prepare":
        return finish_prepare(path, attempt)
    briefs = land(path, attempt, args.candidate) if args.action == "land" else []
    problem = None
    try:
        cleanup(path, attempt)
    except PROBLEMS as error:
        problem = error
    for run_id in briefs:
        with_observer(show_review, attempt, run_id)
    if problem:
        raise Refused(f"Cleanup incomplete. Check the landing receipt before retrying cleanup. {explain(problem)}") from problem


if __name__ == "__main__":
    # Keep in-process waits and lock release on the exception path.
    def interrupt(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGHUP, interrupt)
    try:
        main()
    except PROBLEMS as error:
        sys.exit(f"Local delivery stopped: {explain(error)}")
    except KeyboardInterrupt:
        sys.exit("Local delivery interrupted. Inspect the recorded attempt before retrying.")
