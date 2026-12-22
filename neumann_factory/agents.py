"""Launch the installed Codex and Claude Code CLIs and read what they return.

Every detail specific to one CLI lives here: arguments, sign-in, environment,
output formats and the identity of the chat that runs a command.
"""
from contextlib import nullcontext
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import tempfile
import uuid

from .common import FEEDBACK_CHAT_ENV, Refused, require, sign_locks

RUNTIMES = {"codex": "Codex", "claude-code": "Claude Code"}
_IDENTITY_ENV = ("CODEX_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID")
# Claude Code prefers any of these to the subscription.
_OTHER_CLAUDE_ACCOUNTS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                          "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX",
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
class Chat:
    """The chat that runs this command. Fields are None when it is unknown or ambiguous."""
    runtime: str | None
    session_id: str | None
    thread_id: str | None

    @property
    def id(self):
        return self.thread_id or self.session_id

    def active_turn(self):
        """Return the turn in progress and the app that opened the chat, where Codex records them."""
        if self.thread_id:
            try:
                home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
                return _active_codex_turn(self.thread_id, home)
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                pass
        return None, None


class Turn:
    """One background turn in a new session, or in the session named by `resume`.

    `session_id` is known before the launch except for a new Codex session.
    Tracing can extend `options` and replace `env` before the run.
    """

    def __init__(self, selection, cwd, resume=None):
        self._selection, self._cwd, self._resume = selection, cwd, resume
        self._claude = selection["runtime"] == "claude-code"
        self.session_id = resume or (str(uuid.uuid4()) if self._claude else None)
        self.options = []
        self.env = _agent_environment(selection)

    def run(self, prompt, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, *, on_session=None,
            starting=nullcontext, pass_fds=()):
        """Send the prompt, wait for the turn and return its exit status.

        `starting` is held only while the process starts. `on_session` receives
        the session ID once the CLI reports it, and takes the place of `stdout`.
        Raises NotStarted if the process did not start. An OSError means that
        it started and the exchange with it broke.
        """
        try:
            if self._claude:
                self._require_subscription()
            with starting():
                process = subprocess.Popen(self._command(), cwd=self._cwd, env=self.env, stdin=subprocess.PIPE,
                                           stdout=subprocess.PIPE if on_session else stdout, stderr=stderr,
                                           pass_fds=pass_fds, preexec_fn=sign_locks(pass_fds))
        except (OSError, ValueError, Refused, subprocess.SubprocessError) as error:
            raise NotStarted(str(error), getattr(error, "remedy", None)) from error
        with process:
            try:
                if on_session:
                    self._follow(process, prompt, on_session)
                else:
                    process.communicate(prompt)
            except KeyboardInterrupt:
                process.kill()
                process.wait()
                raise
        return process.returncode

    def _command(self):
        settings = [*launch_args(self._selection), *self.options]
        if self._claude:
            session = ["--resume" if self._resume else "--session-id", self.session_id]
            return ["claude", "-p", "--verbose", "--output-format", "stream-json", *session,
                    "--permission-prompts", "none", *settings]
        return ["codex", "exec", *(["resume", self._resume] if self._resume else []), "--json", *settings, "-"]

    def _require_subscription(self):
        auth = subprocess.run(["claude", "auth", "status", "--json"], cwd=self._cwd, env=self.env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15)
        account = json.loads(auth.stdout) if auth.returncode == 0 else {}
        require(isinstance(account, dict) and account.get("loggedIn") is True and account.get("authMethod") == "claude.ai"
                and account.get("apiProvider") == "firstParty",
                "Claude Code is not signed in to a Claude subscription.", "Sign in from Terminal.")

    def _follow(self, process, prompt, on_session):
        try:
            process.stdin.write(prompt)
            process.stdin.close()
        except BrokenPipeError:
            pass
        reported = None
        for _, event in _json_objects(process.stdout):
            if event.get("type") == "thread.started":
                session = event.get("thread_id")
            elif event.get("type") == "system" and event.get("subtype") == "init":
                session = event.get("session_id")
            else:
                continue
            if isinstance(session, str) and session and reported is None:
                reported = session
                on_session(session)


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


def read_activity(stdout, session_id):
    """Yield (line number, timestamp, step) for each step of one captured Claude Code session.

    A step is a dict with "kind" and the values shown in `_claude_step`. Text,
    tool arguments and tool output are left out.
    """
    for number, event in _json_objects(stdout):
        step = _claude_step(event) if event.get("session_id") == session_id else None
        if step:
            yield number, event.get("timestamp"), step


def ask(selection, prompt, timeout):
    """Return the final answer to one question. The agent keeps no session and sees no project."""
    command = [_binary(selection), *launch_args(selection)]
    codex = selection["runtime"] == "codex"
    if codex:
        command[1:1] = ["exec", "--json", "--ephemeral", "--skip-git-repo-check"]
        command.append("-")
    else:
        command += ["-p", "--output-format", "json", "--no-session-persistence"]
    with tempfile.TemporaryDirectory(prefix="neumann-question-") as working:
        result = subprocess.run(command, input=prompt.encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                cwd=working, env=_agent_environment(selection), timeout=timeout)
    require(result.returncode == 0, "The agent did not complete its answer.")
    if codex:
        answers = [event["item"]["text"] for _, event in _json_objects(result.stdout.splitlines())
                   if event.get("type") == "item.completed" and event.get("item", {}).get("type") == "agent_message"]
        require(answers, "The agent returned no final message.")
        return answers[-1]
    returned = json.loads(result.stdout)
    require(not returned.get("is_error"), "The agent reported a failure.")
    return returned["result"]


def open_chat(selection, cwd, instructions, *, hooks=None, env=None):
    """Open an interactive chat in this terminal and return its exit status."""
    command = [_binary(selection), *launch_args(selection)]
    if selection["runtime"] == "codex":
        command += ["-c", "hooks=" + _toml(hooks)] if hooks else []
        command += ["-c", "developer_instructions=" + json.dumps(instructions)]
    else:
        command += ["--settings", json.dumps({"hooks": hooks})] if hooks else []
        command += ["--append-system-prompt", instructions]
    return subprocess.run(command, cwd=cwd, env={**_agent_environment(selection), **(env or {})}).returncode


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


def detached_environment():
    """Return this environment without the identity of the current chat."""
    return {key: value for key, value in os.environ.items() if key not in (*_IDENTITY_ENV, FEEDBACK_CHAT_ENV)}


def _agent_environment(selection):
    env = detached_environment()
    if selection["runtime"] == "claude-code":
        for key in _OTHER_CLAUDE_ACCOUNTS:
            env.pop(key, None)
    return env


def _binary(selection):
    return "codex" if selection["runtime"] == "codex" else "claude"


def _environment_uuid(key):
    raw = os.environ.get(key, "")
    try:
        normalized = str(uuid.UUID(raw))
    except ValueError:
        return None
    return normalized if normalized == raw.lower() else None


def _toml(value):
    if isinstance(value, dict):
        return "{" + ", ".join(f"{key} = {_toml(item)}" for key, item in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(map(_toml, value)) + "]"
    return json.dumps(value)


def _json_objects(lines):
    """Yield each JSON object with its line number and skip everything else."""
    for number, line in enumerate(lines, start=1):
        try:
            value = json.loads(line)
        except ValueError:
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


def _claude_step(event):
    kind, message = event.get("type"), event.get("message")
    if kind == "system" and event.get("subtype") == "init":
        return {"kind": "opened", "model": event.get("model"), "claude_code_version": event.get("claude_code_version")}
    if kind == "result":
        return {"kind": "finished", "is_error": event.get("is_error") is True,
                "usage": _counts(event.get("usage"), ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                                                      "cache_read_input_tokens")),
                "timing": _counts(event, ("duration_api_ms", "ttft_ms", "num_turns"))}
    if not isinstance(message, dict) or not isinstance(message.get("content"), list):
        return None
    blocks = [block for block in message["content"] if isinstance(block, dict)]
    if kind == "assistant":
        return {"kind": "response", "id": message.get("id"), "model": message.get("model"),
                "input_usage": _counts(message.get("usage"), ("input_tokens", "cache_read_input_tokens",
                                                              "cache_creation_input_tokens")),
                "blocks": [block["type"] for block in blocks
                           if block.get("type") in ("text", "thinking", "tool_use")],
                "tool_calls": [(block["id"], block.get("name")) for block in blocks
                               if block.get("type") == "tool_use" and isinstance(block.get("id"), str)]}
    if kind == "user":
        details = event.get("tool_use_result") if len(blocks) == 1 else None
        read = _counts(details.get("file") if isinstance(details, dict) else None, ("numLines", "startLine"))
        return {"kind": "tool_results",
                "results": [(block["tool_use_id"], block.get("is_error") is True, read) for block in blocks
                            if block.get("type") == "tool_result" and isinstance(block.get("tool_use_id"), str)]}
    return None


def _read_claude(selection, session, resumed, exit_status, events, stderr):
    valid = events is not None and all(event.get("session_id", session) == session for event in events)
    events = events if valid else []
    own = [event for event in events if event.get("session_id") == session]
    openings = [event for event in own if event.get("type") == "system" and event.get("subtype") == "init"]
    results = [event for event in events if event.get("type") == "result"]
    result = results[0] if len(results) == 1 and results[0] is events[-1] else {}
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


def _active_codex_turn(chat, home):
    """Read the active turn and thread originator from the matching Codex rollout."""
    paths = list((home / "sessions").glob(f"*/*/*/rollout-*-{chat}.jsonl"))
    if len(paths) != 1:
        return None, None
    with paths[0].open("rb") as stream:
        header = json.loads(stream.readline())
        metadata = header.get("payload", {})
        if header.get("type") != "session_meta" or metadata.get("id") != chat:
            return None, None
        start = stream.tell()
        offset, tail = stream.seek(0, os.SEEK_END), b""
        while offset > start:
            count = min(65536, offset - start)
            offset -= count
            stream.seek(offset)
            lines = (stream.read(count) + tail).split(b"\n")
            tail = lines.pop(0)
            if offset == start:
                lines.insert(0, tail)
            for line in reversed(lines):
                if not any(marker in line for marker in (b'"task_started"', b'"task_complete"', b'"turn_aborted"')):
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    continue  # The current last record can still be written.
                item = event.get("payload", {})
                if event.get("type") == "event_msg":
                    if item.get("type") in ("task_complete", "turn_aborted"):
                        return None, None
                    if item.get("type") == "task_started":
                        return str(uuid.UUID(item["turn_id"])), metadata.get("originator")
    return None, None
