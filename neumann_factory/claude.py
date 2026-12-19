"""Launch one prepared Claude Code worker and capture its invocation and observations."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

from .common import FEEDBACK_CHAT_ENV, RUNTIME_IDENTITY_ENV, Refused, atomic, digest, git, local, now, require, runtime_identity
from .project import verify_run_storage
from .role import CONTINUING_ROLES, REVIEW_ROLES, get_requested_settings, build_runtime_arguments, find_setting_mismatches
from .tracing import LANGSMITH_PLUGIN, observe, tracing_call, tracing_plugin

BUILT_IN_TOOLS = {
    "Agent", "Bash", "Edit", "Glob", "Grep", "NotebookEdit", "Read", "Skill",
    "Task", "TodoWrite", "WebFetch", "WebSearch", "Write",
}


def write_event(output, identity, event, timestamp, **details):
    output.write(json.dumps({
        "event": event, "timestamp": timestamp, **identity, **details,
    }) + "\n")
    output.flush()
    os.fsync(output.fileno())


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


def session_initialised(events, record):
    return any(event.get("session_id") == record["claude_session_id"]
               and event.get("type") == "system" and event.get("subtype") == "init"
               for event in events)


def role_observations(events, record):
    requested = record.get("requested", {})
    values = {"model": [], "effort": []}
    for event in events:
        if event.get("session_id") != record["claude_session_id"]:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            reported = event
        elif event.get("type") == "assistant" and isinstance(event.get("message"), dict):
            reported = event["message"]
        else:
            continue
        for field in values:
            value = reported.get(field)
            if field == "effort" and value is None:
                value = reported.get("reasoning_effort")
            if (isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", value)
                    and value != "unknown" and value not in values[field]):
                values[field].append(value)
    observed = {"runtime": "claude-code" if record["exit_status"] is not None else "unknown"}
    for field, candidates in values.items():
        # Retain a reported disagreement even if Claude initialised with the requested value.
        observed[field] = next((value for value in candidates if value != requested.get(field)),
                               candidates[0] if candidates else "unknown")
    return observed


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
    identity.update(runtime="claude-code", worker_session_id=record["claude_session_id"])
    event = {**identity, "event": kind, "timestamp": record["started_at"]}
    if kind == "worker_outcome":
        event.update(started_at=record["started_at"], timestamp=record["finished_at"],
                     exit_status=record["exit_status"], duration_ms=record["duration_ms"])
        if record.get("interrupted"):
            event["interrupted"] = True
        event.update(stream_metadata(directory, record))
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


def _build_worker_environment():
    """Strip inherited identities and credentials and start with tracing disabled."""
    env = os.environ.copy()
    for key in (
        *RUNTIME_IDENTITY_ENV, FEEDBACK_CHAT_ENV,
        "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
        "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK",
        "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
    ):
        env.pop(key, None)
    env["TRACE_TO_LANGSMITH"] = "false"
    return env


def _require_subscription(project, env, description):
    try:
        auth = subprocess.run(
            ["claude", "auth", "status", "--json"], cwd=project, env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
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


def _build_worker_command(role_settings, session_id, resumed):
    command = [
        "claude", "-p", "--verbose", "--output-format", "stream-json",
        "--resume" if resumed else "--session-id", session_id, "--permission-prompts", "none",
    ]
    if role_settings:
        command.extend(build_runtime_arguments(role_settings))
    return command


def _review_diff(project, starting_commit, candidate_commit):
    require(isinstance(starting_commit, str) and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", starting_commit),
            "Invalid starting commit for the review diff.")
    diff = ("--no-optional-locks", "-c", "core.fsmonitor=false", "diff", "--no-ext-diff", "--no-textconv",
            "--no-color", "--submodule=short", "--ignore-submodules=none")
    if candidate_commit is not None:
        heading = f"Committed changes from run start {starting_commit} to pinned candidate {candidate_commit}\n\n"
        committed = git(project, *diff, starting_commit, candidate_commit, "--").stdout
        return heading.encode() + committed
    head = git(project, "rev-parse", "--verify", "HEAD").stdout.decode().strip()
    committed = git(project, *diff, starting_commit, head, "--").stdout
    working_tree = git(project, *diff, head, "--").stdout
    return (f"Committed changes from run start {starting_commit} to dispatch HEAD {head}\n\n".encode()
            + committed + b"\nTracked working-tree changes relative to dispatch HEAD\n\n" + working_tree)


def _run_worker(project, command, env, prompt, directory, record, *, revalidate=None, worker_fds=()):
    """Always record elapsed time, including interrupted and failed launches."""
    started = time.monotonic()
    try:
        if revalidate is not None:
            revalidate()
        with (directory / record["stdout"]).open("xb") as out, (directory / record["stderr"]).open("xb") as err:
            result = subprocess.run(command, cwd=project, env=env, input=prompt, stdout=out, stderr=err,
                                    pass_fds=worker_fds)
        record["exit_status"] = result.returncode
    except (OSError, Refused) as error:
        record["launch_error"] = str(error)
        raise
    except KeyboardInterrupt:
        record["interrupted"] = True
        raise
    finally:
        record["finished_at"] = now()
        record["duration_ms"] = round((time.monotonic() - started) * 1000)


def _record_role_observations(directory, record, description, stdout):
    events = [event for _, event in _stream_events(stdout.splitlines())]
    record["observed"] = role_observations(events, record)
    if record["worker_role"] in CONTINUING_ROLES:
        record["session_initialised"] = session_initialised(events, record)
    record["mismatches"] = (find_setting_mismatches(record["requested"], record["observed"])
                            if "requested" in record else [])
    if record["mismatches"]:
        print(f"{description} reported a settings mismatch: " + "; ".join(record["mismatches"]),
              file=sys.stderr)
    if record["exit_status"] != 0:
        print(f"{description} did not succeed; inspect {directory / record['stderr']}.",
              file=sys.stderr)


def capture(project, run, *, role_name, role_settings, prompt, identity, starting_commit, candidate,
            revalidate, revalidate_return, verification, finalize, launch_context,
            dispatch_id, resume_session, fallback_from, worker_fds):
    """Save the invocation and return its exit code and any definite resume refusal."""
    plugin = tracing_plugin(project, run)
    session_id = resume_session or str(uuid.uuid4())
    continues = role_name in CONTINUING_ROLES
    capture_id = dispatch_id if continues else session_id
    directory = local(run, "artifacts/claude-" + capture_id)
    verify_run_storage(project)
    ignore_check = git(
        project, "check-ignore", "-q", "--no-index",
        str(directory.relative_to(project)) + "/", ok=False,
    )
    require(ignore_check.returncode == 0, "The capture directory must be ignored by Git.")

    env = _build_worker_environment()
    description = f"{role_name} Claude Code"
    if role_settings:
        description += f" with model {role_settings['model']} and effort {role_settings['effort']}"
    _require_subscription(project, env, description)
    command = _build_worker_command(role_settings, session_id, resume_session is not None)
    is_review = role_name in REVIEW_ROLES
    candidate_commit = candidate["commit"] if candidate is not None else None
    review_diff = None
    if is_review:
        revalidate()
        review_diff = _review_diff(project, starting_commit, candidate_commit)
    if continues:
        revalidate(reserve=True)

    directory.parent.mkdir(exist_ok=True)
    directory.mkdir()
    manifest = directory / "invocation.json"
    identity = {
        "dispatch_id": dispatch_id,
        **identity,
        "claude_session_id": session_id,
        "worker_role": role_name,
    }
    if continues:
        identity.update(capture_id=capture_id, resumed=resume_session is not None)
    context = coordinator_context()
    originator = context.pop("originator", None)
    identity.update(context)
    record = {
        **identity,
        "launch_context": launch_context,
        "started_at": now(),
        "finished_at": None,
        "exit_status": None,
        "events": "events.jsonl",
        "stdout": "stdout.jsonl",
        "stderr": "stderr.log",
        "prompt": "prompt.md",
    }
    if role_settings:
        record["requested"] = get_requested_settings(role_settings)
    if verification is not None:
        record["verification"] = verification
    if continues:
        record["coordinator_identity"] = runtime_identity()
    if fallback_from:
        record["fallback_from"] = fallback_from["dispatch_id"]
    if review_diff is not None:
        review_path = directory / "review.diff"
        atomic(review_path, review_diff)
        prompt = f"Git changes captured at dispatch: {review_path}\n\n".encode() + prompt
        if candidate_commit is not None:
            prompt = f"Pinned candidate: {candidate_commit}\n".encode() + prompt
    atomic(directory / record["prompt"], prompt)
    trace_env = None
    if plugin == "langsmith":
        try:
            native_options, trace_env, env, native_capture, native_identity = prepare_langsmith(
                project, directory, record, env, originator)
            command.extend(native_options)
            identity.update(native_identity)
            record.update(native_capture)
            record.update(native_identity)
        except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired, Refused) as error:
            print(f"LangSmith tracing unavailable for this dispatch: {error}", file=sys.stderr)
            plugin = None
    atomic(manifest, json.dumps(record, indent=2).encode() + b"\n")
    with (directory / record["events"]).open("x", encoding="utf-8") as events:
        write_event(events, identity, "worker_dispatched", record["started_at"],
                    launcher_cwd=str(Path.cwd()))
        if plugin:
            notify_worker(project, plugin, directory, record, "worker_dispatched", trace_env)
        try:
            _run_worker(project, command, env, prompt, directory, record, revalidate=revalidate, worker_fds=worker_fds)
            if is_review:
                try:
                    revalidate_return()
                except (OSError, ValueError, TypeError, KeyError, Refused) as error:
                    record["review_problem"] = str(error) or "Review revalidation was incomplete."
        except (OSError, Refused, KeyboardInterrupt):
            # Launch diagnostics and the interrupt status are already in the capture.
            pass
        finally:
            outputs = {}
            record["capture_outputs"] = []
            for key in ("stdout", "stderr"):
                path = directory / record[key]
                if path.is_file():
                    outputs[key] = path.read_bytes()
                    record["capture_outputs"].append({"path": str(path.relative_to(run)), "sha256": digest(outputs[key])})
            _record_role_observations(directory, record, description, outputs.get("stdout", b""))
            # Retry only a positive pre-start refusal for this exact session. A
            # timeout, interrupt or arbitrary failure may already have run a turn.
            unavailable = (resume_session and record["exit_status"] == 1
                           and not record.get("review_problem") and outputs.get("stdout") == b""
                           and outputs.get("stderr", b"").strip() ==
                           f"No conversation found with session ID: {session_id}".encode())
            if unavailable:
                record["resume_unavailable"] = True
            outcome = {key: record[key] for key in (
                "exit_status", "duration_ms", "launch_error", "interrupted", "review_problem",
            ) if key in record}
            write_event(events, identity, "worker_outcome", record["finished_at"],
                        invocation_record=str(manifest.relative_to(run)), **outcome)
            if continues:
                files = [directory / record["prompt"], directory / record["events"]]
                if role_name == "verifier":
                    files.append(directory / "review.diff")
                record["capture_outputs"].extend(
                    {"path": str(path.relative_to(run)), "sha256": digest(path.read_bytes())}
                    for path in files if path.is_file()
                )
            atomic(manifest, json.dumps(record, indent=2).encode() + b"\n")
            summary = {"capture_directory": str(directory), **record}
            summary.pop("coordinator_identity", None)
            try:
                summary.update(finalize(capture_id))
            except (OSError, ValueError, TypeError, KeyError, Refused) as error:
                summary.update(return_problem=str(error), recoverable_capture=True)
            if plugin and tracing_plugin(project, run) == plugin:
                summary.update(notify_worker(project, plugin, directory, record, "worker_outcome", trace_env))
    if unavailable and not summary.get("recoverable_capture"):
        print(f"{role_name.capitalize()} conversation unavailable. See {directory}.",
              file=sys.stderr)
        return 2, record
    print(json.dumps(summary, indent=2))
    status = record["exit_status"]
    if record.get("interrupted"):
        return 130, None
    if summary.get("return_problem"):
        print(f"{description}: {summary['return_problem']}", file=sys.stderr)
    if status is None or (status == 0 and (record.get("mismatches") or summary.get("return_problem"))):
        return 2, None
    return (status if status >= 0 else 128 - status), None
