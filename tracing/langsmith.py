#!/usr/bin/env python3
"""EU LangSmith tracing plugin and its opt-in native Claude integration."""
import os
import sys

if __name__ == "__main__":
    # Python searches this folder first. Drop it, so that a stray file cannot replace a standard-library module.
    HERE = os.path.dirname(os.path.realpath(__file__))
    sys.path[:] = [entry for entry in sys.path if os.path.realpath(entry) != HERE]

from datetime import datetime, timedelta, timezone
import fcntl
import json
from pathlib import Path
import re
import subprocess
import time
import uuid

FACTORY = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    # -B prevents writes only. A same-size checkout within a second can leave stale .pyc files.
    sys.dont_write_bytecode = True
    sys.pycache_prefix = os.devnull
    # Load the package beside this plugin and nothing else from the checkout.
    sys.path.insert(0, str(FACTORY))
    import neumann_factory
    sys.path.remove(str(FACTORY))

from neumann_factory.common import TERMINAL, Refused, atomic, encoded, git, local, read_json, require, slug
from neumann_factory.project import verify_run_storage
from neumann_factory.run import Run
from neumann_factory.tracing import tracing_plugin

EU_LANGSMITH_API = "https://eu.api.smith.langchain.com"
RUN_TRACE_RECEIPT = "langsmith-run.json"


def dotted_segment(at, identity):
    return at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + identity


def langsmith_cli(profile, *args, payload=None):
    env = os.environ.copy()
    for key in ("LANGSMITH_API_KEY", "LANGCHAIN_API_KEY", "LANGSMITH_WORKSPACE_ID"):
        env.pop(key, None)
    env.update(LANGSMITH_ENDPOINT=EU_LANGSMITH_API, LANGSMITH_PROFILE=profile)
    result = subprocess.run(["langsmith", *args], env=env, capture_output=True,
                            input=None if payload is None else encoded(payload), timeout=15)
    require(result.returncode == 0, "EU LangSmith CLI returned exit status " + str(result.returncode))
    return result.stdout


def langsmith_url(profile, project, trace_id, started_at):
    output = langsmith_cli(profile, "--format", "json", "runs", "get-url", "--project", project,
                           "--run-id", trace_id, "--trace-id", trace_id, "--start-time", started_at)
    url = json.loads(output)["url"]
    require(url.startswith("https://eu.smith.langchain.com/"), "Unexpected LangSmith UI region.")
    return url


def run_label(run_id):
    return re.sub(r"[-_]+", " ", run_id)


def sync_run_trace(run, state):
    path = local(run, RUN_TRACE_RECEIPT)
    if not path.is_file():
        return None
    receipt = read_json(path)
    identity = receipt["trace_id"]
    phase = state["phase"]
    blockers = state["blocker_count"]
    status = "blocked" if blockers and phase not in TERMINAL else phase
    outputs = {"output": status.capitalize(), "phase": phase, "blocker_count": blockers,
               "updated_at": state["timestamp"]}
    changes = {"outputs": outputs}
    metadata = {key: state[key] for key in ("project_id", "run_id", "framework_revision")}
    metadata.update(coordinator_chat_id=receipt["coordinator_chat_id"],
                    thread_id=receipt["coordinator_chat_id"], factory_trace_id=identity)
    if state["phase"] in TERMINAL:
        changes["end_time"] = state["timestamp"]
    try:
        if receipt.get("published") and "end_time" in changes:
            langsmith_cli(receipt["profile"], "api", "runs/" + identity, "-X", "PATCH",
                          "--input", "-", payload=changes)
        elif receipt.get("published"):
            when = state["timestamp"]
            child_id = str(uuid.uuid5(uuid.UUID(identity), when))
            checkpoint = {
                "id": child_id, "trace_id": identity, "parent_run_id": identity,
                "name": "Factory checkpoint · " + status, "run_type": "chain",
                "start_time": when, "end_time": when, "session_name": receipt["project"],
                "dotted_order": receipt["dotted_order"] + "." + dotted_segment(datetime.fromisoformat(when), child_id),
                "inputs": metadata, "outputs": outputs, "extra": {"metadata": metadata},
            }
            langsmith_cli(receipt["profile"], "api", "runs/batch", "-X", "POST", "--input", "-",
                          payload={"post": [checkpoint]})
        else:
            span = {
                **changes, "id": identity, "trace_id": identity, "name": "Factory run",
                "run_type": "chain", "start_time": state["created_at"],
                "dotted_order": receipt["dotted_order"], "session_name": receipt["project"],
                "inputs": {"input": "Codex coordinator · " + run_label(state["run_id"])},
                "extra": {"metadata": metadata},
                "events": [{"name": "factory_started", "time": state["created_at"]}],
            }
            langsmith_cli(receipt["profile"], "api", "runs/batch", "-X", "POST", "--input", "-",
                          payload={"post": [span]})
            receipt["published"] = True
        receipt["status"] = "submitted"
    except (OSError, Refused, subprocess.TimeoutExpired):
        receipt["status"] = "failed"
        print("Could not sync the EU LangSmith Factory trace. See " + str(path), file=sys.stderr)
    if receipt.get("published") and not receipt.get("url"):
        try:
            receipt["url"] = langsmith_url(receipt["profile"], receipt["project"], identity, state["created_at"])
        except (OSError, Refused, ValueError, KeyError, subprocess.TimeoutExpired):
            pass
    atomic(path, encoded(receipt) + b"\n")
    return receipt


def start_run_trace(root, run, state):
    chat_id = state.get("coordinator_chat_id", "")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", chat_id):
        return None
    enabled = git(root, "config", "--local", "--bool", "--get", "neumannFactory.langsmithRunTracing", ok=False)
    if enabled.stdout.strip() != b"true":
        return None
    settings = trace_destination(root, required=True)
    identity = str(uuid.uuid4())
    receipt = {**settings, "trace_id": identity, "coordinator_chat_id": chat_id,
               "dotted_order": dotted_segment(datetime.fromisoformat(state["created_at"]), identity)}
    atomic(local(run, RUN_TRACE_RECEIPT), encoded(receipt) + b"\n")
    return sync_run_trace(run, state)


def worker_trace_identity(record):
    if "claude_session_id" in record:
        return "claude_session_id", record["claude_session_id"]
    return "worker_session_id", record.get("session_id", "unknown")


def link_factory_trace(directory, receipt, dispatch, runs):
    path = local(directory.parent.parent, RUN_TRACE_RECEIPT)
    if not path.is_file():
        return
    parent = read_json(path)
    if not parent.get("published") or any(parent[key] != receipt[key] for key in ("project", "profile")):
        return
    factory_id = parent["trace_id"]
    worker_id = receipt["trace_id"]
    started, finished = dispatch["started_at"], dispatch["finished_at"]
    field, worker = worker_trace_identity(dispatch)
    label = "Claude" if field == "claude_session_id" else "Codex"
    metadata = {key: dispatch[key] for key in ("project_id", "run_id", "assignment_id", "attempt")}
    metadata[field] = worker
    metadata.update(factory_trace_id=factory_id, worker_trace_id=worker_id)
    for span in runs:
        span["extra"]["metadata"]["factory_trace_id"] = factory_id
        if parent.get("url"):
            span["extra"]["metadata"]["factory_trace_url"] = parent["url"]
    identity = str(uuid.uuid5(uuid.UUID(factory_id), worker_id))
    outputs = {"worker_trace_id": worker_id, "exit_status": dispatch["exit_status"]}
    try:
        outputs["worker_trace_url"] = langsmith_url(receipt["profile"], receipt["project"],
                                              worker_id, started)
    except (OSError, Refused, ValueError, KeyError, subprocess.TimeoutExpired):
        pass
    runs.append({
        "id": identity, "trace_id": factory_id, "parent_run_id": factory_id,
        "name": f"{label} worker trace", "run_type": "chain", "session_name": receipt["project"],
        "start_time": started, "end_time": finished, "inputs": metadata, "outputs": outputs,
        "dotted_order": parent["dotted_order"] + "." + dotted_segment(datetime.fromisoformat(started), identity),
        "extra": {"metadata": {**metadata, "thread_id": parent["coordinator_chat_id"]}},
    })


def validate_dispatch(directory, record):
    """Confirm worker identity before either submitting a trace or trusting a saved receipt."""
    before, after = [json.loads(line) for line in local(directory, "events.jsonl").read_bytes().splitlines()]
    identity = ("project_root", "project_id", "run_id", "assignment_id", "attempt", "assignment_sha256",
                "dispatch_id", "claude_session_id", "worker_role", "coordinator_chat_id", "coordinator_turn_id",
                "coordinator_trace_id", "capture_id", "resumed")
    for event, kind, when in ((before, "worker_dispatched", record["started_at"]),
                              (after, "worker_outcome", record["finished_at"])):
        require(isinstance(event, dict) and event["event"] == kind and event["timestamp"] == when
                and all(event.get(key) == record.get(key) for key in identity),
                "The dispatch events do not match the invocation record.")
    require(after["exit_status"] == record["exit_status"], "The recorded exit status differs.")


def validate_trace_receipt(receipt, record, destination):
    field, worker = worker_trace_identity(record)
    require(isinstance(receipt, dict) and receipt.get("trace_id") == record["dispatch_id"]
            and receipt.get(field) == worker
            and receipt.get("trace_start_time") == record["started_at"],
            "The trace receipt belongs to a different dispatch.")
    require(receipt.get("api_url") == EU_LANGSMITH_API
            and all(receipt.get(key) == destination[key] for key in ("project", "profile")),
            "The EU LangSmith destination does not match the trace receipt.")


def publish_eu_trace(destination, directory, record, observation):
    validate_dispatch(directory, record)
    # Serialize receipt validation and publication on the stable event file.
    with local(directory, "events.jsonl").open("rb") as events:
        try:
            fcntl.flock(events, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise Refused("Another publication is active for this capture.") from error
        return submit_eu_trace(destination, directory, record, observation)


def submit_eu_trace(destination, directory, record, observation):
    receipt_path = local(directory, "langsmith.json")
    field, worker = worker_trace_identity(record)
    receipt = {
        "api_url": EU_LANGSMITH_API, **destination, "trace_id": record["dispatch_id"],
        "trace_start_time": record["started_at"], field: worker,
    }
    if receipt_path.is_file():
        previous = read_json(receipt_path)
        validate_trace_receipt(previous, record, destination)
        require(previous.get("status") in {"submitted", "failed"}, "Invalid trace receipt status.")
        return previous, False

    try:
        runs = langsmith_runs({**observation, "langsmith_native_plugin": record.get("langsmith_native_plugin")},
                             destination["project"])
        link_factory_trace(directory, receipt, record, runs)
        payload = {"post": runs}
        env = os.environ.copy()
        for key in ("LANGSMITH_API_KEY", "LANGCHAIN_API_KEY", "LANGSMITH_WORKSPACE_ID"):
            env.pop(key, None)
        sent = subprocess.run([
            "langsmith", "--profile", destination["profile"], "--api-url", EU_LANGSMITH_API,
            "api", "runs/batch", "-X", "POST", "--input", "-",
        ], input=json.dumps(payload).encode(), env=env, stdout=subprocess.DEVNULL,
           stderr=subprocess.DEVNULL, timeout=30)
        receipt.update(status="submitted" if sent.returncode == 0 else "failed",
                       cli_exit_status=sent.returncode, activity_spans_version=1)
    except (Refused, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
        receipt.update(status="failed", error_type=type(error).__name__)
    atomic(receipt_path, json.dumps(receipt, indent=2).encode() + b"\n")
    if receipt["status"] == "failed":
        print(f"EU LangSmith submission failed. See {receipt_path}", file=sys.stderr)
    return receipt, receipt["status"] == "submitted"


def langsmith_setting(project, name):
    key = "neumannFactory." + name
    setting = git(project, "config", "--local", "--get", key, ok=False)
    require(setting.returncode in (0, 1), f"Could not read the project Git setting {key}.")
    if setting.returncode == 1:
        return None
    value = setting.stdout.decode().strip()
    require(value, f"The project Git setting {key} is empty.")
    return value


def trace_destination(project, *, required=False):
    name = langsmith_setting(project, "langsmithEuProject")
    profile = langsmith_setting(project, "langsmithProfile")
    if not required and name is None and profile is None:
        return {}
    require(name and profile, "Set both neumannFactory.langsmithEuProject and neumannFactory.langsmithProfile.")
    return {"project": name, "profile": profile}


def nesting_context(project, identity, originator):
    if originator != "Codex Desktop":
        return {}
    enabled = git(project, "config", "--local", "--bool", "--get",
                             "neumannFactory.langsmithCodexNesting", ok=False)
    if enabled.stdout.strip() != b"true":
        return {}
    try:
        chat = identity["coordinator_chat_id"]
        turn = identity["coordinator_turn_id"]
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        privacy = read_json(home / "langsmith_state_privacy.json")
        if privacy.get("threads", {}).get(chat, {}).get("turns", {}).get(turn) != "full":
            return {}
        # Native LangSmith Codex plugin root ID, verified again before publishing.
        root_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"langsmith-codex:{chat}:{turn}:0"))
        return {"coordinator_chat_id": chat, "coordinator_turn_id": turn,
                "coordinator_trace_id": root_id}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def worker_children(rows, record, parent, project_id, standalone_url):
    """Copy the hosted tree with fresh deterministic IDs and no usage fields."""
    source_id = record["dispatch_id"]
    trace_id = record["coordinator_trace_id"]
    chat = record["coordinator_chat_id"]
    metadata = (parent.get("extra") or {}).get("metadata") or {}
    require(
        parent.get("id") == trace_id and parent.get("trace_id") == trace_id
        and parent.get("session_id") == project_id and not parent.get("parent_run_id")
        and parent.get("name") == "openai.codex" and metadata.get("thread_id") == chat
        and metadata.get("ls_tracing_mode") not in {"metadata", "off"}
        and parent["dotted_order"].endswith(trace_id),
        "The published coordinator is not the recorded full Codex turn.",
    )
    source = {row["run_id"]: row for row in rows}
    require(len(source) == len(rows), "The worker trace returned duplicate IDs.")
    root = source.get(source_id) or {}
    meta = root.get("custom_metadata") or {}
    require(
        not root.get("parent_run_id") and meta.get("thread_id") == record["claude_session_id"]
        and all(meta.get(field) == record[field]
                for field in ("project_id", "run_id", "assignment_id", "attempt", "coordinator_chat_id")),
        "The published worker does not match the local dispatch.",
    )
    if not any(row["name"] == "Claude Code Turn" for row in rows) or not all(
        row.get("end_time") for row in rows
    ):
        return []
    children = {}
    for row in rows:
        require(row["trace_id"] == source_id, "Worker spans came from different traces.")
        children.setdefault(row.get("parent_run_id"), []).append(row)
    require([row["run_id"] for row in children.get(None, [])] == [source_id],
            "The worker trace must have one root.")
    copies = []
    queue = [(root, trace_id, parent["dotted_order"])]
    while queue:
        row, ancestor, order = queue.pop()
        original = row["run_id"]
        identity = str(uuid.uuid5(uuid.UUID(trace_id), "neumann-factory-worker-copy:" + original))
        when = datetime.fromisoformat(row["start_time"].replace("Z", "+00:00"))
        require(when.tzinfo is not None, "A worker span has no timezone.")
        span_order = order + "." + dotted_segment(when, identity)
        is_root = original == source_id
        meta = {key: value for key, value in (row.get("custom_metadata") or {}).items()
                if key in ("ls_model_name", "ls_model_type", "ls_provider", "ls_message_format")}
        meta.update(thread_id=chat, coordinator_chat_id=chat, claude_session_id=record["claude_session_id"],
                    factory_run_id=record["run_id"], original_worker_trace_id=source_id,
                    original_run_id=original, worker_trace_copy=True)
        outputs = row.get("outputs") or {}
        if is_root:
            outputs = {**outputs, "worker_trace_url": standalone_url}
        span = {
            "id": identity, "trace_id": trace_id, "parent_run_id": ancestor,
            "session_id": project_id, "dotted_order": span_order,
            "name": "Claude " + record["worker_role"] if is_root else row["name"],
            "run_type": row["run_type"], "start_time": row["start_time"], "end_time": row["end_time"],
            "inputs": row.get("inputs") or {}, "outputs": outputs,
            "tags": ["claude-worker-copy"], "extra": {"metadata": meta},
        }
        if row.get("error"):
            span["error"] = row["error"]
        copies.append(span)
        queue.extend((child, identity, span_order) for child in reversed(children.get(original, [])))
    require(len(copies) == len(source), "The worker trace has disconnected spans.")
    return copies


def nest_worker_trace(project, directory, record, publication):
    """Nest the original publication without selecting a delivery run."""
    verify_run_storage(project)
    run = Run.read(project, record["run_id"])
    session = str(uuid.UUID(record["claude_session_id"]))
    capture_id = record["capture_id"]
    require(capture_id == record["dispatch_id"]
            and directory == local(run.directory, "artifacts/" + record["worker_role"] + "-" + capture_id)
            and record["project_root"] == str(project) and record["project_id"] == run.facts.project_id
            and session == record["claude_session_id"] and record.get("worker_role") and record.get("finished_at")
            and read_json(local(directory, "invocation.json")) == record,
            "Capture must be finished and match the original checkout, project, run and Claude worker session.")
    require(any(record.get("assignment_id") == assignment["id"]
                and record.get("assignment_sha256") == assignment["sha256"]
                and type(record.get("attempt")) is int and 1 <= record["attempt"] <= assignment["attempt"]
                for assignment in run.assignments),
            "Capture does not match an assignment and attempt of the original run.")
    ignored = git(project, "check-ignore", "-q", "--no-index",
                  str(directory.relative_to(project)) + "/", ok=False)
    require(ignored.returncode == 0, "The capture directory must be ignored by Git.")
    validate_dispatch(directory, record)
    receipt = read_json(local(directory, "langsmith.json"))
    validate_trace_receipt(receipt, record, publication)
    path = local(directory, "codex-nesting.json")
    require(
        eligible_for_nesting(record, publication) and receipt == publication,
        "The capture is not eligible for coordinator nesting.",
    )
    expected_parent = str(uuid.uuid5(
        uuid.NAMESPACE_DNS,
        "langsmith-codex:" + record["coordinator_chat_id"] + ":" + record["coordinator_turn_id"] + ":0",
    ))
    require(record["coordinator_trace_id"] == expected_parent, "The coordinator binding changed.")
    traces = {"coordinator_trace_id": record["coordinator_trace_id"], "worker_trace_id": receipt["trace_id"]}

    def save(status, **fields):
        atomic(path, encoded({**traces, "status": status, **fields}) + b"\n")

    def cloud(*args, payload=None):
        result = langsmith_cli(receipt["profile"], *args, payload=payload)
        return json.loads(result) if payload is None else None

    def read_worker(project_id):
        return cloud("--format", "json", "traces", "get", receipt["trace_id"],
                     "--project-id", project_id, "--include-io", "--include-metadata")["runs"]

    before_dispatch = datetime.fromisoformat(record["started_at"]) - timedelta(seconds=1)

    def published_copies(project_id):
        result = cloud(
            "--format", "json", "runs", "list", "--project-id", project_id,
            "--trace-ids", traces["coordinator_trace_id"], "--since", before_dispatch.isoformat(),
            "--metadata", "original_worker_trace_id=" + receipt["trace_id"], "--limit", str(len(copies)),
        )
        rows = result if isinstance(result, list) else result["runs"]
        return {row["run_id"] for row in rows}

    # Finite, per-dispatch job. Retry with the same IDs if ingestion or networking is delayed.
    with local(directory, ".codex-nesting.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        if path.is_file():
            previous = read_json(path)
            require(isinstance(previous, dict) and all(previous.get(k) == v for k, v in traces.items()),
                    "The nesting receipt belongs to a different dispatch.")
            return 0 if previous.get("status") == "submitted" else 1
        save("pending")
        deadline = time.monotonic() + 3600
        delay = 2
        copies = None
        retry_submission_at = 0
        while time.monotonic() < deadline:
            if tracing_plugin(project, run.directory, default="langsmith") != "langsmith":
                save("paused")
                return 1
            try:
                parent = cloud("api", "runs/" + traces["coordinator_trace_id"], "-X", "GET")
                project_id = str(uuid.UUID(parent["session_id"]))
                original = cloud("api", "runs/" + receipt["trace_id"], "-X", "GET")
                require(original["session_id"] == project_id, "The Codex and Claude projects differ.")
                if copies is None:
                    worker_url = langsmith_url(receipt["profile"], receipt["project"],
                                               receipt["trace_id"], record["started_at"])
                    copies = worker_children(read_worker(project_id), record, parent, project_id, worker_url) or None
                if copies:
                    visible = published_copies(project_id)
                    missing = [span for span in copies if span["id"] not in visible]
                    if not missing:
                        save("submitted", nested_run_id=copies[0]["id"], span_count=len(copies))
                        return 0
                    if retry_submission_at <= time.monotonic() < deadline:
                        if tracing_plugin(project, run.directory, default="langsmith") != "langsmith":
                            save("paused")
                            return 1
                        cloud("api", "runs/batch", "-X", "POST", "--input", "-", payload={"post": missing})
                        retry_submission_at = time.monotonic() + 30
            except (OSError, Refused, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
                pass
            time.sleep(min(delay, max(0, deadline - time.monotonic())))
            delay = min(delay * 2, 30)
        save("failed")
        return 1


def eligible_for_nesting(record, receipt):
    return (receipt["status"] == "submitted" and record.get("finished_at") and record.get("langsmith_native_plugin")
            and not record.get("interrupted") and all(record.get(key) for key in (
                "coordinator_chat_id", "coordinator_turn_id", "coordinator_trace_id")))


def queue_nesting(project, directory, record, receipt):
    if not eligible_for_nesting(record, receipt):
        return
    try:
        child = os.fork()
    except OSError as error:
        print(f"Could not start Codex trace nesting: {error}", file=sys.stderr)
        return
    if child:
        return
    # The one-shot adapter exits after replying. The child owns this job and
    # closes the observation pipes so delivery cannot wait for trace ingestion.
    status = 1
    try:
        os.setsid()
        with open(os.devnull, "r+b", buffering=0) as null:
            for descriptor in (0, 1, 2):
                os.dup2(null.fileno(), descriptor)
        status = nest_worker_trace(project, directory, record, receipt)
    except (OSError, Refused, ValueError, TypeError, KeyError) as error:
        path = local(project, directory.relative_to(project) / "codex-nesting.log")
        with path.open("a") as log:
            print(f"LangSmith nesting failed: {error}", file=log)
    finally:
        os._exit(status)


def worker_span_id(event):
    if "capture_id" in event:
        return str(uuid.uuid5(uuid.UUID(event["dispatch_id"]), "claude-invocation"))
    return event["worker_session_id"]


def prepare_dispatch(project, request):
    destination = trace_destination(project)
    native = langsmith_setting(project, "langsmithNativePlugin")
    settings = {"argv": [], "remove_env": [], "worker_env": {}, "capture": {}, "identity": {},
                # Keep the outcome publication bound to the same destination as native startup.
                "plugin_env": {"NEUMANN_LANGSMITH_EU_PROJECT": destination.get("project", ""),
                               "NEUMANN_LANGSMITH_PROFILE": destination.get("profile", "")}}
    if native is None or request["dispatch"].get("runtime") == "codex":
        return settings
    require(destination, "Native tracing needs an EU project and profile.")
    plugin = (project / Path(native).expanduser()).resolve()
    manifest = plugin / ".claude-plugin/plugin.json"
    require(manifest.is_file() and read_json(manifest).get("name") == "langsmith-tracing",
            "Provide the installed LangSmith tracing plugin directory.")
    event = request["dispatch"]
    session = event["worker_session_id"]
    started = datetime.fromisoformat(event["timestamp"])
    order = ".".join(dotted_segment(started, part) for part in (event["dispatch_id"], worker_span_id(event)))
    settings.update(
        argv=["--setting-sources", "", "--plugin-dir", str(plugin), "--strict-mcp-config",
              "--mcp-config", '{"mcpServers":{}}'],
        remove_env=["CLAUDE_CODE_SAFE_MODE", "CC_LANGSMITH_API_KEY", "LANGSMITH_API_KEY",
                    "LANGCHAIN_API_KEY", "LANGSMITH_AGENT_ID", "LANGSMITH_WORKSPACE_ID"],
        worker_env=dict(TRACE_TO_LANGSMITH="true", LANGSMITH_ENDPOINT=EU_LANGSMITH_API,
                        LANGSMITH_PROFILE=destination["profile"], CC_LANGSMITH_PROJECT=destination["project"],
                        CC_LANGSMITH_PARENT_DOTTED_ORDER=order, CC_LANGSMITH_RUNS_ENDPOINTS="[]",
                        CC_LANGSMITH_METADATA=json.dumps({
                            "thread_id": session, "claude_session_id": session,
                            **{k: event[k] for k in ("run_id", "dispatch_id", "assignment_id", "attempt")},
                        })),
        capture={"langsmith_native_plugin": True}, identity=nesting_context(project, event, request.get("originator")),
    )
    return settings


def activity_spans(observation, worker):
    def span(identity, name, kind, first, last, inputs, outputs, metadata):
        return {
            "id": identity, "name": name, "run_type": kind, "parent_run_id": worker["id"],
            "trace_id": worker["trace_id"], "session_name": worker["session_name"],
            "dotted_order": worker["dotted_order"] + "." + dotted_segment(first, identity),
            "start_time": first.isoformat(), "end_time": last.isoformat(),
            "inputs": inputs, "outputs": outputs,
            "extra": {"metadata": {**worker["extra"]["metadata"], **metadata}},
        }

    for response in observation["models"]:
        identity = response["id"]
        if not response.get("first"):
            continue
        model = response["model"]
        yield span(
            identity, "Claude model response", "llm", datetime.fromisoformat(response["first"]),
            datetime.fromisoformat(response["last"]),
            {"model": model, "recorded_input_usage": response["input_usage"]},
            {"observed_blocks": sorted(response["blocks"])},
            {"ls_provider": "anthropic", "ls_model_name": model,
             "timing_basis": "first_to_last_observed_response_block",
             "first_capture_line": response["first_capture_line"],
             "last_capture_line": response["last_capture_line"]},
        )
    for tool in observation["tools"]:
        if not tool.get("first"):
            continue
        identity, name = tool["id"], tool["name"]
        at = datetime.fromisoformat(tool["first"])
        end = datetime.fromisoformat(tool.get("last") or tool["first"])
        metadata = {key: tool[key] for key in ("call_capture_line", "result_capture_line")
                    if key in tool}
        if "model_response_id" in tool:
            metadata["model_response_run_id"] = tool["model_response_id"]
        metadata["timing_basis"] = ("observed_tool_call_to_result" if tool.get("last") else "observed_tool_call_only")
        outputs = {key: tool[key] for key in ("outcome", "numLines", "startLine") if key in tool}
        tool_span = span(identity, name, "tool", at, end, {"tool": name}, outputs, metadata)
        if outputs["outcome"] == "error":
            tool_span["error"] = "Claude Code reported a tool error."
        yield tool_span


def langsmith_runs(record, tracing_project):
    dispatch_id = str(uuid.UUID(record["dispatch_id"]))
    claude = record.get("runtime") in (None, "claude-code")
    label_runtime = "Claude" if claude else "Codex"
    session_id = record["worker_session_id"]
    if session_id != "unknown" or claude:
        session_id = str(uuid.UUID(session_id))
    start, end = record["started_at"], record["timestamp"]
    metadata = {key: record[key] for key in ("project_id", "run_id", "assignment_id", "attempt",
                "dispatch_id", "capture_id", "resumed", "worker_role", "runtime",
                "coordinator_chat_id", "coordinator_turn_id") if key in record}
    metadata["claude_session_id" if claude else "worker_session_id"] = session_id
    started = datetime.fromisoformat(start)
    root_order = dotted_segment(started, dispatch_id)
    outcome = {"exit_status": record["exit_status"], "duration_ms": record["duration_ms"]}
    thread_metadata = {**metadata, "thread_id": session_id}
    common = {
        "trace_id": dispatch_id, "session_name": tracing_project, "run_type": "chain",
        "start_time": start, "end_time": end, "inputs": metadata,
    }
    role = record.get("worker_role", "worker")
    label = (
        f"{label_runtime} {role} · {run_label(record['run_id'])}"
        f" · A{record['assignment_id']}/{record['attempt']}"
    )
    exit_status = record["exit_status"]
    if exit_status != 0 or record.get("is_error"):
        common["error"] = f"{label_runtime} invocation did not complete successfully."
    status = "Failed" if "error" in common else "Succeeded"
    if exit_status and "error" in common:
        status += f" (exit {exit_status})"
    summary = f"{status} · {record['duration_ms'] / 1000:.1f} s"
    root = {
        **common, "id": dispatch_id, "name": f"Factory {label_runtime} dispatch", "dotted_order": root_order,
        "inputs": {"input": label},
        "extra": {"metadata": thread_metadata}, "outputs": {**outcome, "output": summary},
        "events": [{"name": "worker_dispatched", "time": start}, {"name": "worker_outcome", "time": end}],
    }
    if not claude:
        return [root]
    if not record.get("session_initialised"):
        require(record["exit_status"] != 0, "Claude init metadata is missing for this session.")
        return [root]

    usage = record.get("usage", {})
    timing = record.get("timing", {})
    model = {key: record[key] for key in ("model", "claude_code_version") if key in record}
    child_id = worker_span_id(record)
    child = {
        **common, "id": child_id, "name": "Claude Code session", "parent_run_id": dispatch_id,
        "dotted_order": root_order + "." + dotted_segment(started, child_id),
        "extra": {"metadata": {**thread_metadata, **model}},
        "outputs": {**outcome, **model, **timing, "usage": usage},
    }
    if record.get("langsmith_native_plugin"):
        return [root, child]
    return [root, child, *activity_spans(record, child)]



def main():
    event = json.load(sys.stdin)
    project = Path.cwd()
    if sys.argv[1:] == ["--prepare"]:
        print(json.dumps(prepare_dispatch(project, event)))
        return
    run = local(project, ".agent/runs/" + slug(event["run_id"]))
    kind = event["event"]
    if kind == "run_started":
        receipt = start_run_trace(project, run, event)
    elif kind in {"run_checkpoint", "run_completed"}:
        receipt = sync_run_trace(run, event)
    elif kind == "worker_outcome" and not event.get("interrupted"):
        destination = {"project": os.environ.get("NEUMANN_LANGSMITH_EU_PROJECT"),
                       "profile": os.environ.get("NEUMANN_LANGSMITH_PROFILE")}
        if not all(destination.values()):
            return
        capture_id = str(uuid.UUID(event["capture_id"]))
        require(capture_id == event["dispatch_id"],
                "Invalid Claude capture identity.")
        directory = local(run, "artifacts/" + event["worker_role"] + "-" + capture_id)
        record = read_json(local(directory, "invocation.json"))
        _, worker = worker_trace_identity(record)
        require(event["worker_session_id"] == worker and event.get("runtime") == record["requested"]["runtime"]
                and all(event.get(key) == record.get(key) for key in (
                    "dispatch_id", "capture_id", "resumed", "project_id", "run_id", "assignment_id",
                    "attempt", "worker_role", "coordinator_chat_id", "coordinator_turn_id",
                )), "The tracing observation does not match the saved invocation.")
        receipt, published = publish_eu_trace(destination, directory, record, event)
        if published and event["runtime"] == "claude-code":
            queue_nesting(project, directory, record, receipt)
    else:
        return
    if receipt:
        print(json.dumps(receipt))


if __name__ == "__main__":
    try:
        main()
    except (OSError, Refused, ValueError, TypeError, KeyError) as error:
        print(f"LangSmith tracing failed: {error}", file=sys.stderr)
        sys.exit(1)
