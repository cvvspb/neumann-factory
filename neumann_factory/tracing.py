"""Deliver optional tracing observations independently of run evidence."""
import json
import os
from pathlib import Path
import subprocess
import sys

from datetime import datetime, timezone
import re
import uuid

from .agents import current_chat
from .common import FACTORY_ROOT, Refused, encoded, git, local, require, stop_group

LANGSMITH_PLUGIN = FACTORY_ROOT / "tracing/langsmith.py"


def tracing_plugin(root, run, *, default=None):
    setting = git(root, "config", "--local", "--get", "neumannFactory.tracingPlugin", ok=False)
    if setting.returncode == 1:
        if default is not None:
            return default
        if (run / "langsmith-run.json").is_file() or git(
            root, "config", "--local", "--get-regexp", r"^neumannfactory\.langsmith", ok=False
        ).stdout:
            return "langsmith"
        return None
    selection = os.fsdecode(setting.stdout.rstrip(b"\n"))
    if setting.returncode or not (selection in {"off", "langsmith"} or Path(selection).is_absolute()):
        print("Tracing disabled: neumannFactory.tracingPlugin needs off, langsmith or an absolute executable path.",
              file=sys.stderr)
        return None
    return None if selection == "off" else selection


def tracing_call(root, command, payload, timeout, *, reply=False, quiet=False, env=None):
    with subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE if reply else subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL if quiet else None, start_new_session=True) as process:
        try:
            output, _ = process.communicate(encoded(payload), timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            stop_group(process)
            raise
    require(process.returncode == 0, "exit status " + str(process.returncode))
    return json.loads(output) if reply and output else None


def observe(root, plugin, event, env=None):
    """Deliver one metadata observation outside run state and evidence."""
    if plugin is None:
        return {}
    bundled = plugin == "langsmith"
    command = [sys.executable, str(LANGSMITH_PLUGIN)] if bundled else [plugin]
    try:
        receipt = tracing_call(root, command, {"version": 1, **event}, 90 if bundled else 3,
                               reply=bundled, quiet=not bundled, env=env)
        return {"langsmith": receipt} if receipt else {}
    except (OSError, ValueError, Refused, subprocess.TimeoutExpired) as error:
        print(f"Tracing plugin {plugin} failed for {event['event']}: {error}", file=sys.stderr)
        return {}


def coordinator_context():
    """Identify the current unambiguous Coordinator thread and any active turn."""
    chat = current_chat()
    if not chat.thread_id:
        return {}
    context = {"coordinator_chat_id": chat.thread_id}
    turn, originator = chat.active_turn()
    if turn:
        context.update(coordinator_turn_id=turn, originator=originator)
    return context


def observe_run(run, event, *, blocker_count=0):
    """Report a saved delivery step from the run's public values."""
    root, facts, progress = run.root, run.facts, run.progress
    plugin = tracing_plugin(root, run.directory)
    data = {"project_id": facts.project_id, "run_id": facts.run_id, "framework_revision": facts.framework_revision,
            "created_at": facts.created_at, "phase": progress.phase, "event": event, "timestamp": run.updated_at,
            "blocker_count": blocker_count, "assignment_id": progress.assignment["id"],
            "attempt": progress.assignment["attempt"]}
    if thread_id := current_chat().thread_id:
        data["coordinator_chat_id"] = thread_id
    return observe(root, plugin, data)


BUILT_IN_TOOLS = {
    "Agent", "Bash", "Edit", "Glob", "Grep", "NotebookEdit", "Read", "Skill",
    "Task", "TodoWrite", "WebFetch", "WebSearch", "Write",
}


def integer_fields(values, keys):
    if not isinstance(values, dict):
        return {}
    return {key: values[key] for key in keys if type(values.get(key)) is int and values[key] >= 0}


def _stream_events(lines):
    for number, line in enumerate(lines, start=1):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            yield number, event


def session_events(stdout, session_id):
    if stdout.is_file():
        with stdout.open("rb") as stream:
            for number, event in _stream_events(stream):
                if event.get("session_id") == session_id:
                    yield number, event


def observed_time(event, started, finished):
    timestamp = event.get("timestamp")
    if isinstance(timestamp, str):
        try:
            at = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            if at.tzinfo and started <= at <= finished:
                return at.astimezone(timezone.utc).isoformat()
        except ValueError:
            pass
    return None


def stream_metadata(directory, record):
    """Keep only observed identities, activity labels, timings and counters."""
    stream = local(directory, "stdout.jsonl")
    models, calls, results = {}, {}, {}
    summary = {"session_initialised": False}
    namespace = uuid.UUID(record["dispatch_id"])
    started, finished = (datetime.fromisoformat(record[key]) for key in ("started_at", "finished_at"))
    for line, event in session_events(stream, record["claude_session_id"]):
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            summary["session_initialised"] = True
            for key in ("model", "claude_code_version"):
                value = event.get(key)
                if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", value):
                    summary[key] = value
            continue
        if kind == "result":
            summary["is_error"] = event.get("is_error") is True
            summary["usage"] = integer_fields(event.get("usage"), (
                "input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
            ))
            summary["timing"] = integer_fields(event, ("duration_api_ms", "ttft_ms", "num_turns"))
            continue
        message = event.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), list):
            continue
        blocks = [block for block in message["content"] if isinstance(block, dict)]
        at = observed_time(event, started, finished)
        model_id = None
        if kind == "assistant":
            model = message.get("model")
            if isinstance(model, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", model):
                summary.setdefault("model", model)
                response_key = ("model:" + message["id"] if isinstance(message.get("id"), str)
                                else "model-line:" + str(line))
                model_id = str(uuid.uuid5(namespace, response_key))
                response = models.setdefault(model_id, {"id": model_id, "model": model, "input_usage": {},
                                                        "blocks": set(), "first_capture_line": line})
                if at:
                    response["first"] = min(at, response.get("first", at))
                    response["last"] = max(at, response.get("last", at))
                response["last_capture_line"] = line
                response["input_usage"].update(integer_fields(message.get("usage"), (
                    "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens",
                )))
                response["blocks"].update(b["type"] for b in blocks
                                          if b.get("type") in ("text", "thinking", "tool_use"))
        for block in blocks:
            if kind == "assistant" and block.get("type") == "tool_use" and isinstance(block.get("id"), str):
                call_id = block["id"]
                name = block.get("name")
                tool = {"id": str(uuid.uuid5(namespace, "tool:" + call_id)),
                        "name": name if isinstance(name, str) and name in BUILT_IN_TOOLS else "Tool call",
                        "outcome": "result_unobserved", "call_capture_line": line}
                if at:
                    tool["first"] = at
                if model_id:
                    tool["model_response_id"] = model_id
                calls.setdefault(call_id, tool)
            if kind == "user" and block.get("type") == "tool_result" and isinstance(block.get("tool_use_id"), str):
                details = event.get("tool_use_result") if len(blocks) == 1 else None
                file = details.get("file") if isinstance(details, dict) else None
                results.setdefault(block["tool_use_id"], (
                    at, block.get("is_error") is True, line, integer_fields(file, ("numLines", "startLine")),
                ))
    for response in models.values():
        response["blocks"] = sorted(response["blocks"])
    for call_id, tool in calls.items():
        if call_id in results:
            at, failed, line, counts = results[call_id]
            tool.update(outcome="error" if failed else "returned", result_capture_line=line)
            if at and ("first" not in tool or at >= tool["first"]):
                tool["last"] = at
            if tool["name"] == "Read" and not failed:
                tool.update(counts)
    return {**summary, "models": list(models.values()), "tools": list(calls.values())}


def worker_observation(directory, record, kind):
    """Build the metadata-only tracing event for a worker dispatch."""
    identity = {key: record[key] for key in ("project_id", "run_id", "assignment_id", "attempt",
                "dispatch_id", "worker_role", "coordinator_chat_id", "coordinator_turn_id",
                "capture_id", "resumed") if key in record}
    runtime = record["requested"]["runtime"]
    worker = record.get("claude_session_id", record.get("session_id", record.get("resume_session")))
    identity.update(runtime=runtime, worker_session_id=worker or "unknown")
    event = {**identity, "event": kind, "timestamp": record["started_at"]}
    if kind == "worker_outcome":
        event.update(started_at=record["started_at"], timestamp=record["finished_at"],
                     exit_status=record["exit_status"], duration_ms=record["duration_ms"])
        if record.get("interrupted"):
            event["interrupted"] = True
        if runtime == "claude-code":
            event.update(stream_metadata(directory, record))
        else:
            event.update(session_initialised=record["session_initialised"],
                         is_error=not record["runtime_success"])
    return event


def notify_worker(project, plugin, directory, record, kind, env):
    try:
        return observe(project, plugin, worker_observation(directory, record, kind), env)
    except (OSError, ValueError, KeyError, TypeError, Refused) as error:
        print(f"Tracing observation {kind} failed: {error}", file=sys.stderr)
        return {}


def prepare_langsmith(project, directory, record, env, originator):
    request = {"dispatch": worker_observation(directory, record, "worker_dispatched"),
               "originator": originator}
    reply = tracing_call(project, [sys.executable, str(LANGSMITH_PLUGIN), "--prepare"],
                         request, 3, reply=True)
    argv, remove, worker_env, plugin_env, capture, identity = (
        reply[key] for key in ("argv", "remove_env", "worker_env", "plugin_env", "capture", "identity"))
    require(isinstance(argv, list) and all(isinstance(arg, str) and "\x00" not in arg for arg in argv),
            "Invalid tracing plugin worker arguments.")
    require(isinstance(remove, list) and isinstance(worker_env, dict) and isinstance(plugin_env, dict)
            and all(isinstance(k, str) and k and "=" not in k and "\x00" not in k
                    for k in [*remove, *worker_env, *plugin_env])
            and all(isinstance(v, str) and "\x00" not in v for v in [*worker_env.values(), *plugin_env.values()]),
            "Invalid tracing plugin environment.")
    require(isinstance(capture, dict) and isinstance(identity, dict)
            and all(record.get(k, v) == v for k, v in {**capture, **identity}.items()),
            "Tracing plugin metadata conflicts with the dispatch.")
    return (argv, {**os.environ, **plugin_env}, {**{k: v for k, v in env.items() if k not in remove}, **worker_env},
            capture, identity)
