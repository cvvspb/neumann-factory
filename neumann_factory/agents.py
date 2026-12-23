"""Launch the installed Codex and Claude Code CLIs and read what they return.

Every detail specific to one CLI lives here: arguments, sign-in, environment,
output formats and the identity of the chat that runs a command.
"""
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import uuid

from .common import Refused, require, sign_locks

RUNTIMES = {"codex": "Codex", "claude-code": "Claude Code"}
_IDENTITY_ENV = ("CODEX_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID")
_CLAUDE_OAUTH_TOKEN = "CLAUDE_CODE_OAUTH_TOKEN"
# Keep alternate credentials and providers out of the initial sign-in check.
_OTHER_CLAUDE_ACCOUNTS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                          _CLAUDE_OAUTH_TOKEN, "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX",
                          "CLAUDE_CODE_USE_FOUNDRY")


class NotStarted(Refused):
    """The agent process never started, so it had no effect."""


@dataclass(frozen=True)
class TurnResult:
    """What one finished turn proves about itself. Unknown values are "unknown"."""
    session_id: str
    session_initialised: bool
    observed: dict              # runtime, model and effort that the CLI reported
    resume_unavailable: bool    # the CLI no longer has the conversation to resume
    continuable: bool           # a later turn can resume this session
    runtime_success: bool


@dataclass(frozen=True)
class Activity:
    """The model responses and tool calls of one turn, without their content."""
    steps: tuple            # dicts in time order, each with a `key` that is the same at every reading
    tokens: dict            # counts for the whole turn, if the CLI reports them
    problem: str | None     # why there are no steps


@dataclass(frozen=True)
class Chat:
    """The chat that runs this command. Fields are None when it is unknown or ambiguous."""
    runtime: str | None
    session_id: str | None
    thread_id: str | None

    @property
    def id(self):
        return self.thread_id or self.session_id


class Turn:
    """One background turn in a new session, or in the session named by `resume`.

    `session_id` is known before the launch except for a new Codex session.
    The caller can add to `env` before the run.
    """

    def __init__(self, selection, cwd, resume=None):
        self._selection, self._cwd, self._resume = selection, cwd, resume
        self._claude = selection["runtime"] == "claude-code"
        self.session_id = resume or (str(uuid.uuid4()) if self._claude else None)
        self.env = _agent_environment(selection)
        if self._claude:
            # Keep a LangSmith plugin that is installed for other work from uploading this turn.
            self.env["TRACE_TO_LANGSMITH"] = "false"

    def run(self, prompt, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, *, starting=nullcontext, pass_fds=()):
        """Send the prompt, wait for the turn and return its exit status.

        `starting` is held only while the process starts. Raises NotStarted if the
        process did not start. An OSError means that it started and the exchange
        with it broke.
        """
        try:
            env = _subscription_environment(self._cwd, self.env, time.monotonic() + 15) if self._claude else self.env
            with starting():
                process = subprocess.Popen(self._command(), cwd=self._cwd, env=env, stdin=subprocess.PIPE,
                                           stdout=stdout, stderr=stderr, pass_fds=pass_fds,
                                           preexec_fn=sign_locks(pass_fds))
        except (OSError, ValueError, Refused, subprocess.SubprocessError) as error:
            raise NotStarted(str(error), getattr(error, "remedy", None)) from error
        with process:
            try:
                process.communicate(prompt)
            except KeyboardInterrupt:
                process.kill()
                process.wait()
                raise
        return process.returncode

    def _command(self):
        settings = launch_args(self._selection)
        if self._claude:
            session = ["--resume" if self._resume else "--session-id", self.session_id]
            return ["claude", "-p", "--verbose", "--output-format", "stream-json", *session,
                    "--permission-prompts", "none", *settings]
        return ["codex", "exec", *(["resume", self._resume] if self._resume else []), "--json", *settings, "-"]


def read_turn(selection, session_id, resumed, exit_status, stdout, stderr):
    """Interpret the captured output of a turn that was asked to use `session_id`."""
    try:
        events = [json.loads(line, object_pairs_hook=_unique_fields) for line in stdout.splitlines() if line.strip()]
        if not all(isinstance(event, dict) for event in events):
            events = None
    except ValueError:
        events = None
    read = _read_claude if selection["runtime"] == "claude-code" else _read_codex
    return read(selection, session_id, resumed, exit_status, events, stderr.strip())


def read_activity(runtime, session_id, stdout, started, finished=None):
    """Return the Activity of the turn that ran in a session between two times.

    Claude Code prints its steps. Codex keeps them in a session log on this computer, in an
    undocumented format, so anything unexpected in it is skipped. A step without a time in
    the turn is left out, because a session can hold several turns.
    """
    steps, tokens = _Steps(started, finished), {}
    if runtime == "claude-code":
        tokens, source = _collect_claude(stdout.splitlines(), session_id, steps), "The worker's output"
    else:
        try:
            session_id, source = _codex_thread(stdout) or session_id, "The Codex session log"
            with _find_codex_log(session_id).open("rb") as log:
                _collect_codex(log, steps)
        except Refused as error:
            return Activity((), tokens, str(error))
        except OSError as error:
            return Activity((), tokens, f"The log of Codex session {session_id} cannot be read: {error.strerror}.")
    found = steps.in_order()
    return Activity(found, tokens, None if found else f"{source} has no step with a time in this turn.")


def ask(selection, prompt, timeout):
    """Return the final answer to one question. The agent keeps no session and sees no project."""
    codex = selection["runtime"] == "codex"
    if codex:
        command = ["codex", "exec", "--json", "--ephemeral", "--skip-git-repo-check", *launch_args(selection), "-"]
    else:
        command = ["claude", *launch_args(selection), "-p", "--output-format", "json", "--no-session-persistence"]
    env, deadline = _agent_environment(selection), time.monotonic() + timeout
    with tempfile.TemporaryDirectory(prefix="neumann-question-") as working:
        if not codex:
            env = _subscription_environment(working, env, deadline)
        result = subprocess.run(command, input=prompt.encode(), capture_output=True, cwd=working, env=env,
                                timeout=max(0, deadline - time.monotonic()))
    said = (result.stderr.strip() or result.stdout.strip()).decode(errors="replace")
    require(result.returncode == 0, f"The agent ended with exit status {result.returncode}. {said[-500:]}".strip())
    if codex:
        answers = [event["item"]["text"] for _, event in _json_objects(result.stdout.splitlines())
                   if event.get("type") == "item.completed" and event.get("item", {}).get("type") == "agent_message"]
        require(answers, "The agent returned no final message.")
        return answers[-1]
    returned = json.loads(result.stdout)
    require(not returned.get("is_error"), f"The agent reported a failure. {returned.get('result') or ''}".strip())
    return returned["result"]


def current_chat():
    codex_session, codex_thread, claude_session = map(_environment_uuid, _IDENTITY_ENV)
    if claude_session and not (codex_session or codex_thread):
        return Chat("claude-code", claude_session, None)
    if not claude_session and (codex_session or codex_thread):
        return Chat("codex", codex_session, codex_thread)
    return Chat(None, None, None)


def launch_args(selection):
    """Translate the saved selection into the CLI's model and effort arguments."""
    model, effort = selection["model"], selection["effort"]
    if selection["runtime"] == "codex":
        return ["--model", model, "-c", f"model_reasoning_effort={json.dumps(effort)}"]
    return ["--model", model, "--effort", effort]


def _subscription_environment(cwd, env, deadline):
    if _uses_subscription(cwd, env, deadline, "claude.ai"):
        return env
    token = os.environ.get(_CLAUDE_OAUTH_TOKEN)
    if token:
        with_token = {**env, _CLAUDE_OAUTH_TOKEN: token}
        if _uses_subscription(cwd, with_token, deadline, "oauth_token"):
            return with_token
    raise Refused("Claude Code is not signed in to a Claude subscription.",
                  f"Sign in from Terminal or set {_CLAUDE_OAUTH_TOKEN}.")


def _uses_subscription(cwd, env, deadline, method):
    auth = subprocess.run(["claude", "auth", "status", "--json"], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=max(0, deadline - time.monotonic()))
    account = json.loads(auth.stdout) if auth.returncode == 0 else {}
    return (isinstance(account, dict) and account.get("loggedIn") is True
            and account.get("authMethod") == method and account.get("apiProvider") == "firstParty")


def _agent_environment(selection):
    """Return this environment without the identity of the current chat or another Claude account."""
    removed = _IDENTITY_ENV + (_OTHER_CLAUDE_ACCOUNTS if selection["runtime"] == "claude-code" else ())
    return {key: value for key, value in os.environ.items() if key not in removed}


def _environment_uuid(key):
    raw = os.environ.get(key, "")
    try:
        normalized = str(uuid.UUID(raw))
    except ValueError:
        return None
    return normalized if normalized == raw.lower() else None


def _json_objects(lines):
    """Yield each JSON object with its line number and skip everything else."""
    for number, line in enumerate(lines, start=1):
        try:
            value = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(value, dict):
            yield number, value


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate field in the agent's output.")
    return fields


def _reported(values, requested):
    """Prefer a value that differs from the request, so that a mismatch is never hidden."""
    values = [value for value in values if isinstance(value, str) and value not in {"", "unknown"}]
    return next((value for value in values if value != requested), values[0] if values else "unknown")


def _counts(values, keys):
    if not isinstance(values, dict):
        return {}
    return {key: values[key] for key in keys if type(values.get(key)) is int and values[key] >= 0}


class _Steps:
    """Collect the steps of one turn from what either CLI records."""

    def __init__(self, started, finished):
        self._started, self._finished, self._steps = started, finished, {}

    def time(self, event):
        """Return when an event of this turn happened, or None if that is unknown or outside the turn."""
        try:
            at = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00"))
            inside = self._started <= at and (self._finished is None or at <= self._finished)
            return at.astimezone(timezone.utc) if inside else None
        except (KeyError, TypeError, AttributeError, ValueError, OverflowError):
            return None     # Comparing a time without a zone raises TypeError.

    def respond(self, key, at, model, tokens):
        """Add what a model response showed at one time. Its duration is the time between these."""
        step = self._steps.setdefault("response " + key, {
            "kind": "response", "model": "unknown", "tokens": {}, "started_at": at, "finished_at": at})
        step.update(started_at=min(at, step["started_at"]), finished_at=max(at, step["finished_at"]))
        step["tokens"].update(tokens)
        if _is_label(model):
            step["model"] = model

    def count(self, key, tokens):
        """Set the tokens of a response once. Codex can repeat its latest counts."""
        step = self._steps["response " + key]
        step["tokens"] = step["tokens"] or tokens

    def call(self, key, at, name):
        self._steps.setdefault("tool " + key, {
            "kind": "tool", "name": name if _is_label(name) else "Tool call", "outcome": "unobserved",
            "started_at": at, "finished_at": None})

    def result(self, key, at, failed):
        step = self._steps.get("tool " + key)
        if step and step["outcome"] == "unobserved":
            step.update(outcome="error" if failed else "returned",
                        finished_at=at if at and at >= step["started_at"] else None)

    def in_order(self):
        rows = sorted(self._steps.items(), key=lambda row: row[1]["started_at"])
        return tuple({"key": key, **step, **{field: step[field] and step[field].isoformat()
                                             for field in ("started_at", "finished_at")}} for key, step in rows)


def _is_label(value):
    """Tell a model or tool name from other text."""
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/@\[\]-]{0,127}", value) is not None


def _collect_claude(lines, session_id, steps):
    """Collect the steps that a Claude Code turn printed. Return its token counts."""
    inputs = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    total = {}
    for number, event in _json_objects(lines):
        if event.get("session_id") != session_id:
            continue
        kind, message, at = event.get("type"), event.get("message"), steps.time(event)
        if kind == "result":
            total = _counts(event.get("usage"), (*inputs, "output_tokens"))
        if not isinstance(message, dict) or not isinstance(message.get("content"), list):
            continue
        blocks = [block for block in message["content"] if isinstance(block, dict)]
        if kind == "assistant" and at:
            identity = message.get("id")
            # The count of output tokens is only final in the result.
            steps.respond(identity if isinstance(identity, str) else f"line {number}", at, message.get("model"),
                          _counts(message.get("usage"), inputs))
            for block in blocks:
                if block.get("type") == "tool_use" and isinstance(block.get("id"), str):
                    steps.call(block["id"], at, block.get("name"))
        elif kind == "user":
            for block in blocks:
                if block.get("type") == "tool_result" and isinstance(block.get("tool_use_id"), str):
                    steps.result(block["tool_use_id"], at, block.get("is_error") is True)
    return total


def _codex_thread(stdout):
    """Return the session that a Codex turn says it opened, even if its output breaks off later."""
    return next((_canonical_uuid(event.get("thread_id")) for _, event in _json_objects(stdout.splitlines())
                 if event.get("type") == "thread.started"), None)


def _find_codex_log(session_id):
    session = _canonical_uuid(session_id)
    require(session, "The session of this Codex worker is unknown, so its log cannot be found.")
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    logs = list((home / "sessions").glob(f"*/*/*/rollout-*-{session}.jsonl"))
    require(logs, f"The log of Codex session {session} is not on this computer.")
    require(len(logs) == 1, f"Codex session {session} has {len(logs)} logs on this computer.")
    return logs[0]


def _collect_codex(lines, steps):
    """Collect the steps from a Codex session log.

    The log lists a response's items one by one. A tool result or a token count ends the response.
    """
    model = response = None
    ended = True
    for number, event in _json_objects(lines):
        item, at = event.get("payload"), steps.time(event)
        if not isinstance(item, dict):
            continue
        kind, detail = event.get("type"), item.get("type")
        if kind == "turn_context":
            model = item.get("model")
        if at is None:
            continue
        if {"token_count", "token_usage_record"} & {name for name in (kind, detail) if isinstance(name, str)}:
            tokens = _codex_tokens(item)
            if response and tokens:
                steps.count(response, tokens)
                ended = True
        elif kind == "response_item" and isinstance(detail, str):
            call = item.get("call_id") if isinstance(item.get("call_id"), str) else f"line {number}"
            if detail.endswith("_output"):
                steps.result(call, at, _codex_tool_failed(item.get("output")))
                ended = True
            elif detail == "reasoning" or detail.endswith("_call") or detail == "message" and item.get("role") == "assistant":
                if ended:
                    response, ended = f"line {number}", False
                steps.respond(response, at, model, {})
                if detail.endswith("_call"):
                    steps.call(call, at, item.get("name") or detail.removesuffix("_call"))


def _codex_tokens(item):
    """Return the counts of the latest response. The totals of the whole session are left out."""
    info = item.get("info")
    places = (info.get("last_token_usage") if isinstance(info, dict) else None,
              item.get("last_token_usage"), item.get("usage"), item)
    return next((counts for place in places if (counts := _counts(place, (
        "input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens")))), {})


def _codex_tool_failed(output):
    """Say if Codex marked a tool result as failed. For many tools it only describes a failure in the text."""
    if isinstance(output, str):
        try:
            output = json.loads(output)
        except (ValueError, RecursionError):
            return False
    if not isinstance(output, dict):
        return False
    metadata = output.get("metadata")
    status = metadata.get("exit_code") if isinstance(metadata, dict) else None
    return output.get("success") is False or type(status) is int and status != 0


def _canonical_uuid(value):
    try:
        return str(uuid.UUID(value))
    except (ValueError, TypeError, AttributeError):
        return None


def _read_claude(selection, session, resumed, exit_status, events, stderr):
    valid = events is not None and all(event.get("session_id", session) == session for event in events)
    events = events if valid else []
    own = [event for event in events if event.get("session_id") == session]
    openings = [event for event in own if event.get("type") == "system" and event.get("subtype") == "init"]
    results = [event for event in events if event.get("type") == "result"]
    # Claude Code can still print status events after the result that ends the turn.
    statuses = [event for event in own if event.get("type") == "system" and event not in openings]
    last = next((event for event in reversed(events) if event not in statuses), None)
    result = results[0] if len(results) == 1 and results[0] is last else {}
    started, ended = bool(openings), result.get("session_id") == session
    missing = f"No conversation found with session ID: {session}"
    refused = (ended and len(events) == 1 and result.get("subtype") == "error_during_execution"
               and result.get("is_error") is True and result.get("num_turns") == 0
               and result.get("startup_failure_reason") == "resume_target_not_found"
               and result.get("errors") == [missing])
    reports = [event if event in openings else event["message"] for event in own if event in openings
               or event.get("type") == "assistant" and isinstance(event.get("message"), dict)]
    efforts = [report["reasoning_effort"] if report.get("effort") is None and "reasoning_effort" in report
               else report.get("effort") for report in reports]
    return TurnResult(
        session_id=session if started else "unknown", session_initialised=started,
        observed={"runtime": "claude-code" if exit_status is not None else "unknown",
                  "model": _reported([report.get("model") for report in reports], selection["model"]),
                  "effort": _reported(efforts, selection["effort"])},
        resume_unavailable=bool(resumed and exit_status == 1 and valid and (not events or refused)
                                and stderr == missing.encode()),
        continuable=started and ended,
        runtime_success=(started and ended and result.get("is_error") is not True
                         and result.get("subtype", "success") == "success"))


def _read_codex(selection, requested_session, resumed, exit_status, events, stderr):
    valid = events is not None
    events = events or []
    threads = [event.get("thread_id") for event in events if event.get("type") == "thread.started"]
    terminals = [event["type"] for event in events if event.get("type") in ("turn.completed", "turn.failed")]
    session = "unknown"
    if len(threads) == 1 and isinstance(threads[0], str):
        try:
            session = str(uuid.UUID(threads[0]))
        except ValueError:
            pass
    started = valid and session != "unknown" and (not resumed or session == requested_session)
    ended = len(terminals) == 1 and events[-1].get("type") == terminals[0]
    reports = [event for event in events if event.get("type") in (
        "thread.started", "turn.started", "turn.completed", "turn.failed")]
    efforts = [report.get(key) for report in reports for key in ("reasoning_effort", "model_reasoning_effort", "effort")]
    missing = [f"{prefix}no rollout found for {kind} id {requested_session}"
               for prefix in ("", "Error: ") for kind in ("thread", "conversation")]
    missing.append(f"Error: thread/resume: thread/resume failed: no rollout found for thread id "
                f"{requested_session} (code -32600)")
    refused = not stderr and len(events) == 1 and events[0].get("type") == "error" and events[0].get("message") in missing
    return TurnResult(
        session_id=session, session_initialised=started,
        observed={"runtime": "codex" if exit_status is not None else "unknown",
                  "model": _reported([report.get("model") for report in reports], selection["model"]),
                  "effort": _reported(efforts, selection["effort"])},
        resume_unavailable=bool(resumed and exit_status == 1 and valid
                                and (refused or not events and stderr.decode(errors="replace").strip() in missing)),
        continuable=started and ended,
        runtime_success=started and ended and terminals[0] == "turn.completed")
