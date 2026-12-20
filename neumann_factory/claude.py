"""Command and terminal observations for the installed Claude Code CLI."""
import json
import subprocess
import uuid

from .common import Refused, require
from .role import build_runtime_arguments

def prepare(project, env, description):
    try:
        auth = subprocess.run(
            ["claude", "auth", "status", "--json"], cwd=project, env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15,
        )
    except OSError as error:
        raise Refused(f"Cannot launch {description}: {error}") from error
    auth_info = json.loads(auth.stdout) if auth.returncode == 0 else {}
    require(
        auth_info.get("loggedIn") is True
        and auth_info.get("authMethod") == "claude.ai"
        and auth_info.get("apiProvider") == "firstParty",
        f"Cannot launch {description}: sign in to your Claude subscription in Terminal.",
    )


def command(role_settings, session_id, resumed):
    command = [
        "claude", "-p", "--verbose", "--output-format", "stream-json",
        "--resume" if resumed else "--session-id", session_id, "--permission-prompts", "none",
    ]
    if role_settings:
        command.extend(build_runtime_arguments(role_settings))
    return command



def outcome(record, events, stderr):
    session = record["claude_session_id"]
    valid_stream = events is not None and all(event.get("session_id", session) == session for event in events)
    events = events if valid_stream else []
    started = any(event.get("type") == "system" and event.get("subtype") == "init"
                  and event.get("session_id") == session for event in events)
    results = [event for event in events if event.get("type") == "result"]
    result = results[0] if len(results) == 1 and results[0] is events[-1] else {}
    ended = result.get("session_id") == session
    missing_message = f"No conversation found with session ID: {session}"
    missing_result = (ended and len(events) == 1 and result.get("subtype") == "error_during_execution"
                      and result.get("is_error") is True and result.get("num_turns") == 0
                      and result.get("startup_failure_reason") == "resume_target_not_found"
                      and result.get("errors") == [missing_message])
    unavailable = (record["resumed"] and record["exit_status"] == 1 and valid_stream
                   and (not events or missing_result) and stderr.strip() == missing_message.encode())
    observations = {"runtime": "claude-code" if record["exit_status"] is not None else "unknown"}
    for field in ("model", "effort"):
        values = []
        for event in events:
            if event.get("session_id") != session:
                continue
            kind = event.get("type")
            if kind == "system" and event.get("subtype") == "init":
                reported = event
            elif kind == "assistant" and isinstance(event.get("message"), dict):
                reported = event["message"]
            else:
                continue
            value = reported.get(field)
            if field == "effort" and value is None:
                value = reported.get("reasoning_effort")
            if isinstance(value, str) and value and value != "unknown":
                values.append(value)
        observations[field] = next((value for value in values if value != record["requested"][field]),
                                   values[0] if values else "unknown")
    return {"session_id": session if started else "unknown", "session_initialised": started,
            "observed": observations, "resume_unavailable": bool(unavailable),
            "continuable": started and ended,
            "runtime_success": started and ended and result.get("is_error") is not True
            and result.get("subtype", "success") == "success"}
