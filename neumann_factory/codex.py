"""Command, identity and terminal observations for the installed Codex CLI."""
import json
import os
from pathlib import Path
import uuid

from .common import runtime_identity
from .role import build_runtime_arguments


def command(selection, session_id):
    resume = ["resume", session_id] if session_id else []
    return ["codex", "exec", *resume, "--json", *build_runtime_arguments(selection), "-"]


def outcome(record, events, stderr):
    valid_stream = events is not None
    events = events or []
    threads = [event.get("thread_id") for event in events if event.get("type") == "thread.started"]
    terminals = [event["type"] for event in events if event.get("type") in {"turn.completed", "turn.failed"}]
    session = "unknown"
    if len(threads) == 1 and isinstance(threads[0], str):
        try:
            session = str(uuid.UUID(threads[0]))
        except ValueError:
            pass
    requested_session = record["resume_session"]
    started = valid_stream and session != "unknown" and requested_session in (None, session)
    ended = len(terminals) == 1 and events[-1].get("type") == terminals[0]
    observations = {"runtime": "codex" if record["exit_status"] is not None else "unknown"}
    for field, keys in (("model", ("model",)), ("effort", ("reasoning_effort", "model_reasoning_effort", "effort"))):
        values = [event[key] for event in events if event.get("type") in {
            "thread.started", "turn.started", "turn.completed", "turn.failed",
        } for key in keys if isinstance(event.get(key), str) and event[key] not in {"", "unknown"}]
        observations[field] = next((value for value in values if value != record["requested"][field]),
                                   values[0] if values else "unknown")
    missing = {f"{prefix}no rollout found for {kind} id {requested_session}"
               for prefix in ("", "Error: ") for kind in ("thread", "conversation")}
    missing.add(f"Error: thread/resume: thread/resume failed: no rollout found for thread id "
                f"{requested_session} (code -32600)")
    unavailable = (requested_session and record["exit_status"] == 1 and valid_stream
                   and ((not events and stderr.decode(errors="replace").strip() in missing)
                        or (not stderr.strip() and len(events) == 1
                            and events[0].get("type") == "error" and events[0].get("message") in missing)))
    return {"session_id": session, "session_initialised": bool(started),
            "observed": observations, "resume_unavailable": bool(unavailable),
            "continuable": bool(started and ended),
            "runtime_success": bool(started and ended and terminals[0] == "turn.completed")}


def active_codex_turn(chat, home):
    """Read the active turn and thread originator from the matching Codex rollout."""
    paths = list((home / "sessions").glob(f"*/*/*/rollout-*-{chat}.jsonl"))
    if len(paths) != 1:
        return None
    with paths[0].open("rb") as stream:
        header = json.loads(stream.readline())
        if header.get("type") != "session_meta":
            return None
        metadata = header.get("payload", {})
        if metadata.get("id") != chat:
            return None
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
                        return None
                    if item.get("type") == "task_started":
                        return str(uuid.UUID(item["turn_id"])), metadata.get("originator")
    return None


def coordinator_context():
    """Identify the current unambiguous Coordinator thread and any active turn."""
    _, _, thread_id = runtime_identity()
    if not thread_id:
        return {}
    context = {"coordinator_chat_id": thread_id}
    try:
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        active = active_codex_turn(thread_id, home)
        if active:
            turn, originator = active
            context.update(coordinator_turn_id=turn, originator=originator)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return context
