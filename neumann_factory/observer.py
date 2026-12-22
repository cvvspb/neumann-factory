"""Review finished runs with the Observer and keep the project's list of Factory issues.

The file holds what each review and each decision said. An issue's state and wording
are worked out from those entries, so a repeated review can replace its earlier one.
"""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess

from .agents import ask
from .common import FACTORY_ROOT, Refused, atomic, git, local, now, read_intact, read_json, require, slug
from .project import read_project_configuration, resolve_commit
from .role import resolve_for_project

SETTING = "neumannFactory.observerFeedback"
DECISIONS = ("approved", "dismissed", "fixed")
CLOSED = {"dismissed", "fixed"}
TIME_LIMIT = 300            # seconds to wait for an answer
PART_LIMIT = 12_000         # characters of one part of the brief
OUTPUT_LIMIT = 4_000        # characters from the end of each output of a check
FACTORY_LINE = "Factory: "
MISSING = "missing from the answer"
WORDING = ("title", "suggestion", "check")
ANSWER = """Answer with one JSON object:

{"note": "one or two sentences on how the run went",
 "issues": [{"id": "the ID of a listed issue that happened again, or null for a new one",
             "title": "the problem in a few words",
             "what_happened": "what happened in this run and what it cost",
             "suggestion": "the smallest Factory change that would help",
             "check": "how a later run would show that it helped"}],
 "fixes_that_held": [{"id": "the ID of a listed issue in state fixed",
                      "evidence": "what in this run shows that its fix worked"}]}

Both lists can be empty. A fix can hold only if this run's Factory contains it.
"""


def switch(root, on):
    """Turn reviews on or off for this repository and its linked worktrees."""
    git(root, "config", "--local", "--replace-all", SETTING, "true" if on else "false")
    return f"The Observer is {'on' if on else 'off'} in this project."


def prepare(run, outcome, commit=None):
    """Save the brief of a finished run. Return its ID, or None when the Observer is off."""
    if not _is_on(run.root):
        return None
    atomic(_review_file(run.root, run.facts.run_id, "brief.md"), _write_brief(run, outcome, commit).encode())
    return run.facts.run_id


def review(root, run_id):
    """Ask the Observer about a saved brief and update the issues. Return what to print.

    A repeated review replaces what the earlier one recorded for the run.
    """
    require(_is_on(root), "The Observer is off in this project.", "Turn it on with observer on.")
    saved = _review_file(root, run_id, "brief.md")
    require(saved.is_file(), f"No brief is saved for run {run_id}.")
    brief = saved.read_text()
    revisions = next(line.removeprefix(FACTORY_LINE).split(", ") for line in brief.splitlines()
                     if line.startswith(FACTORY_LINE))
    listed = _forget_run(_read(root), run_id)["issues"]
    question = "\n\n".join([
        (FACTORY_ROOT / "roles/observer.md").read_text(), ANSWER,
        "# Issues so far\n\n" + json.dumps([_describe_to_observer(issue, revisions) for issue in listed], indent=1),
        brief])
    try:
        answer = ask(_settings(root), question, TIME_LIMIT)
    except subprocess.TimeoutExpired:
        raise Refused(f"The Observer gave no answer within {TIME_LIMIT} seconds.") from None
    kept = _review_file(root, run_id, "answer.txt")
    atomic(kept, answer.encode())
    returned = _read_answer(answer)
    require(returned is not None, f"The Observer's answer is not the expected JSON, so no issue changed. It is saved "
                                  f"in {kept}:\n{answer}")
    with _change(root) as data:
        _forget_run(data, run_id)
        rows = _record(data, run_id, returned, {issue["id"] for issue in listed}, revisions)
    return "\n".join([f"Observer on run {run_id}: {_text(returned.get('note')) or 'no note'}",
                      *(rows or ["No issue to raise."]), f"Full answer: {kept}"])


def issues(root, issue_id=None):
    """Describe the issues that are not closed, or one issue in full."""
    data = _read(root)
    if issue_id is not None:
        return _describe_in_full(_find(data, issue_id))
    current = [issue for issue in data["issues"] if _state(issue) not in CLOSED]
    closed = [f"{issue['id']} ({_state(issue)})" for issue in data["issues"] if _state(issue) in CLOSED]
    rows = [f"{issue['id']} ({_state(issue)}, {_count_runs(issue)}): {wording['title'] or MISSING}\n"
            f"  Suggestion: {wording['suggestion'] or MISSING}" for issue in current for wording in [_wording(issue)]]
    return "\n".join([*(rows or ["No open issues."]), *(["Closed: " + ", ".join(closed)] if closed else [])])


def decide(root, issue_id, decision, words=None, commit=None):
    """Record the user's decision in their words, or the commit on Factory main that fixed the issue."""
    require(decision in DECISIONS, "A decision is one of " + ", ".join(DECISIONS) + ".")
    words = _text(words)
    if decision == "fixed":
        require(commit, "Name the commit that fixed the issue.")
        commit = resolve_commit(FACTORY_ROOT, commit)
        require(_descends("refs/heads/main", commit), f"Local Factory main does not contain {commit}.")
    else:
        require(words, "Quote the user's words.")
        require(commit is None, "Only a fixed issue has a commit.")
    with _change(root) as data:
        issue = _find(data, issue_id)
        # Keep the wording that the decision was about.
        issue["decisions"].append({"at": now(), "decision": decision, "words": words, "commit": commit,
                                   **_wording(issue)})
    return f"{issue_id} is {decision}."


def _is_on(root):
    setting = git(root, "config", "--local", "--get-all", SETTING, ok=False)
    return setting.returncode == 0 and setting.stdout == b"true\n"


def _settings(root):
    config = {}
    if local(root, ".agent/project.json").exists():
        config, _ = read_project_configuration(root, require_documents=False, require_check_directories=False)
    return resolve_for_project(config, None, ("observer",))["observer"]


# The brief


def _write_brief(run, outcome, commit):
    captured, repairs = run.captured, run.repairs
    original, *amendments = run.progress.agreement
    parts = [f"# Run {run.facts.run_id}\n\n"
             f"Outcome: {outcome}{f' as {commit}' if commit else ''}\n"
             f"{FACTORY_LINE}{', '.join(run.factory_versions)}\n"
             f"Repairs used: {repairs['used']} of {repairs['allowed']}",
             _part("Original agreement", _read_saved(run, original))]
    parts += [_part(f"Revised assignment {item['id']}", _read_saved(run, item)) for item in run.assignments[1:]]
    parts += [_part("Amendment", f"Approved with the words: {item['approval']}\n\n{_read_saved(run, item)}")
              for item in amendments]
    parts.append(_part("Timeline", "\n".join(f"{entry['at'][:19]} {entry['event']}: {entry['reason']}"
                                             for entry in run.timeline)))
    parts += [_part(f"Check {check['check_id']}: {check['outcome']}, limit {check['timeout_seconds']} s",
                    _describe_check(run, check)) for check in captured.unsuccessful]
    parts += [_part(f"{item['role'].capitalize()} report {item['invocation_id']}", _read_saved(run, item["report"]))
              for item in run.sessions.summary().registered]
    return "\n\n".join(parts) + "\n"


def _part(title, text):
    if len(text) > PART_LIMIT:
        half = PART_LIMIT // 2
        text = f"{text[:half]}\n[{len(text) - 2 * half} characters cut here]\n{text[-half:]}"
    return f"## {title}\n\n{text.strip()}"


def _read_saved(run, artifact):
    data = read_intact(run.directory, artifact)
    return "This file was altered or is missing." if data is None else data.decode(errors="replace")


def _describe_check(run, check):
    rows = [check["problem"]] if check["problem"] else []
    for path in check["output_paths"]:
        name = Path(path).name
        try:
            text = local(run.directory, path).read_text(errors="replace")
        except (OSError, Refused) as error:
            rows.append(f"{name} is unavailable: {error}")
            continue
        if text.strip():
            shown = "" if len(text) <= OUTPUT_LIMIT else f", last {OUTPUT_LIMIT} of {len(text)} characters"
            rows.append(f"{name}{shown}:\n{text[-OUTPUT_LIMIT:].strip()}")
    return "\n\n".join(rows) or "It produced no output."


# The answer


def _read_answer(answer):
    """Return the answer's object, also from inside a code block. None if it has no list of issues."""
    fenced = re.search(r"```\w*\n(.*)```", answer, re.DOTALL)
    for text in (answer, fenced[1] if fenced else ""):
        try:
            returned = json.loads(text)
        except ValueError:
            continue
        return returned if isinstance(returned, dict) and isinstance(returned.get("issues"), list) else None
    return None


def _text(value):
    """Return one line of text, or None if there is nothing to show."""
    if not value:
        return None
    return " ".join((value if isinstance(value, str) else json.dumps(value)).split()) or None


def _record(data, run_id, returned, known, revisions):
    """Add what the answer says to the issues. Return a row for each issue to raise and each unusable part."""
    rows = []
    entry = {"run": run_id, "at": now()}

    def named(item):
        given = item.get("id")
        return next((issue for issue in data["issues"] if issue["id"] == given and given in known), None)

    for item in returned["issues"]:
        parts = {part: _text(item.get(part)) for part in ("what_happened", *WORDING)} if isinstance(item, dict) else {}
        issue = named(item) if parts else None
        if not any(parts.values()) and not (parts and item.get("id")):
            rows.append(f"The answer has an issue without content: {json.dumps(item)}")
            continue
        if issue and any(seen["run"] == run_id for seen in issue["occurrences"]):
            rows.append(f"The answer names {issue['id']} more than once. Only the first entry counts.")
            continue
        before = _state(issue) if issue else None
        if not issue:
            issue = {"id": f"OBS-{data['next_id']}", "occurrences": [], "decisions": [], "fix_held": []}
            data["next_id"] += 1
            data["issues"].append(issue)
        fix = _fix(issue)
        # Keep only what this answer said. A repeated review may withdraw the others.
        occurrence = {**entry, "what_happened": parts["what_happened"], "title": parts["title"],
                      "despite": fix if fix and _runs_with(fix, revisions) else None}
        issue["occurrences"].append(occurrence)
        state = _state(issue)
        if state == "open":
            occurrence.update(suggestion=parts["suggestion"], check=parts["check"])
        if state not in CLOSED:
            wording = _wording(issue)
            label = {None: "New issue", "fixed": "Reopened"}.get(before, "Happened again:")
            rows.append(f"{label} {issue['id']} ({_count_runs(issue)}): {wording['title'] or MISSING}\n"
                        f"  What happened: {parts['what_happened'] or MISSING}\n"
                        f"  Suggestion: {wording['suggestion'] or MISSING}")
        if before is None and item.get("id"):
            rows.append(f"  The answer called it {item['id']}, which is not on the list.")
    held = returned.get("fixes_that_held") or []
    for item in held if isinstance(held, list) else [held]:
        issue = named(item) if isinstance(item, dict) else None
        if issue and _state(issue) == "fixed" and _runs_with(_fix(issue), revisions):
            issue["fix_held"].append({**entry, "evidence": _text(item.get("evidence"))})
            rows.append(f"The fix for {issue['id']} held: {_text(item.get('evidence')) or MISSING}")
        else:
            rows.append(f"The answer reports a fix that this run cannot confirm: {json.dumps(item)}")
    return rows


# Issues


def _state(issue):
    """The latest decision, or open without one. A fix no longer counts once the problem returned despite it."""
    fix = _fix(issue)
    if not issue["decisions"] or fix and any(item["despite"] == fix for item in issue["occurrences"]):
        return "open"
    return issue["decisions"][-1]["decision"]


def _fix(issue):
    """Return the commit of the fix if that was the latest decision."""
    latest = issue["decisions"][-1] if issue["decisions"] else {}
    return latest["commit"] if latest.get("decision") == "fixed" else None


def _wording(issue):
    """Return the title that the user last decided on, or else the first, and the latest suggestion and check.

    Only a decision or an occurrence of an open issue carries a suggestion and a check.
    """
    entries = sorted(issue["occurrences"] + issue["decisions"], key=lambda item: item["at"])
    given = {part: [item[part] for item in entries if item.get(part)] or [None] for part in WORDING}
    decided = [item["title"] for item in issue["decisions"] if item["title"]]
    return {"title": (decided[-1:] or given["title"])[0], "suggestion": given["suggestion"][-1], "check": given["check"][-1]}


def _runs_with(fix, revisions):
    return all(_descends(revision, fix) for revision in revisions)


def _descends(revision, commit):
    return git(FACTORY_ROOT, "merge-base", "--is-ancestor", commit, revision, ok=False).returncode == 0


def _count_runs(issue):
    count = len(issue["occurrences"])
    return f"{count} run{'' if count == 1 else 's'}"


def _describe_to_observer(issue, revisions):
    """Show an issue with its decisions. A closed one goes without its evidence."""
    state, fix = _state(issue), _fix(issue)
    shown = {"id": issue["id"], "state": state, **_wording(issue),
             "decisions": [{key: item[key] for key in ("decision", "words")} for item in issue["decisions"]]}
    if state not in CLOSED:
        shown["occurrences"] = [{key: item[key] for key in ("run", "what_happened")} for item in issue["occurrences"]]
    if fix:
        shown["fix"] = {"commit": fix, "in_the_factory_of_this_run": _runs_with(fix, revisions)}
    return shown


def _describe_in_full(issue):
    wording = _wording(issue)
    rows = [f"{issue['id']} ({_state(issue)}): {wording['title'] or MISSING}",
            f"Suggestion: {wording['suggestion'] or MISSING}", f"Shown to help by: {wording['check'] or MISSING}"]
    rows += [f"Run {item['run']}{', with the fix in place' if item['despite'] else ''}: "
             f"{item['what_happened'] or MISSING}" for item in issue["occurrences"]]
    rows += [f"{item['at'][:10]} {item['decision']}{' in ' + item['commit'] if item['commit'] else ''}"
             f"{': ' + item['words'] if item['words'] else ''}" for item in issue["decisions"]]
    rows += [f"The fix held in run {item['run']}: {item['evidence'] or MISSING}" for item in issue["fix_held"]]
    return "\n".join(rows)


def _find(data, issue_id):
    issue = next((item for item in data["issues"] if item["id"] == issue_id), None)
    require(issue, f"No issue {issue_id} on this project's list.")
    return issue


def _forget_run(data, run_id):
    """Drop what an earlier review of this run recorded, with any undecided issue that only this run raised."""
    for issue in data["issues"]:
        for entries in (issue["occurrences"], issue["fix_held"]):
            entries[:] = [item for item in entries if item["run"] != run_id]
    data["issues"] = [issue for issue in data["issues"] if issue["occurrences"] or issue["decisions"]]
    return data


def _storage(root):
    """Return the folder that all worktrees of the repository share."""
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout
    directory = local(Path(os.fsdecode(common.removesuffix(b"\n"))).resolve(), "neumann-factory/.agent/observer")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory


def _review_file(root, run_id, name):
    return local(_storage(root), f"reviews/{slug(run_id)}/{name}")


def _read(root):
    path = local(_storage(root), "issues.json")
    return read_json(path) if path.exists() else {"next_id": 1, "issues": []}


@contextmanager
def _change(root):
    """Reread the issues under the lock, so that two reviews at once both keep their results."""
    with local(_storage(root), "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = _read(root)
        yield data
        atomic(local(_storage(root), "issues.json"), json.dumps(data, indent=2).encode() + b"\n")
