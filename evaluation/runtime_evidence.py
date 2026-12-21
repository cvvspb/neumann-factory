"""Inspect attempt-scoped Codex rollouts after the driver and its workers stop."""

from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import shlex
import shutil
import sys
import uuid

if __package__:
    from .grading import sha256
    from .runner_resources import require
else:
    from grading import sha256
    from runner_resources import require

    # Direct execution puts evaluation/ on the search path, one level below the package.
    sys.path.append(str(Path(__file__).resolve().parents[1]))


NATIVE_ROLES = ("builder", "verifier", "observer")
REQUIRED_TOKEN_FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens")
PUBLIC_REQUEST = "evaluation:public-check-request:"
PUBLIC_ISOLATION = "evaluation:public-isolation-ok"
DIRECT_SHELL_TOOLS = ("exec_command", "shell", "shell_command")
TOOL_CALLS = ("function_call", "custom_tool_call")
TOOL_OUTPUTS = ("function_call_output", "custom_tool_call_output")
JS_TOOL = r"await\s+tools\.(?P<tool>exec_command|write_stdin)\s*\(\s*\{(?P<args>.*)\}\s*\)"
JS_EXEC_WRAPPERS = (
    re.compile(rf"\s*text\s*\(\s*{JS_TOOL}\s*\)\s*;?\s*", re.DOTALL),
    re.compile(rf"\s*const\s+r\s*=\s*{JS_TOOL}\s*;\s*text\s*\(\s*r\s*\)\s*;?\s*", re.DOTALL),
)
JS_LITERAL = r'"(?:[^"\\\x00-\x1f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*"|0|[1-9][0-9]*'
JS_PROPERTY = re.compile(rf'\s*(?P<key>"[a-z_]+"|[a-z_]+)\s*:\s*(?P<value>{JS_LITERAL})\s*')
EXEC_HEADER = re.compile(r"Script completed\nWall time [0-9]+(?:\.[0-9]+)? seconds\nOutput:\n")
EXEC_ARGUMENTS = {"cmd", "workdir", "yield_time_ms", "max_output_tokens"}
POLL_ARGUMENTS = {"session_id", "chars", "yield_time_ms", "max_output_tokens"}
COMMAND_RESULT_FIELDS = {"chunk_id", "wall_time_seconds", "original_token_count", "output",
                         "exit_code", "session_id"}
PROBE_PREFIX = "evaluation:runtime-probe:"
RUNTIME_PROBE = PROBE_PREFIX + "{nonce}:{revision}"
PUBLIC_RELAY_SCRIPT = (
    'for path in /app/.git /testbed/.git /case-inputs /case-evidence /submission.patch '
    '/target-source /tests/test_patch.patch /logs/verifier/output.json; do '
    'test ! -e "$path" || { echo "Private grader path exposed: $path"; exit 125; }; done; '
    f'echo {PUBLIC_ISOLATION}; exec "$@"'
)


def runtime_probe_marker(metadata, mode, factory_revision):
    nonce = metadata.get("probe_nonce")
    revision = factory_revision if mode == "factory" else "standalone"
    if nonce and revision:
        return RUNTIME_PROBE.format(nonce=nonce, revision=revision)
    return None


def runtime_probe_proved(lines, marker):
    return marker is not None and [line for line in lines if line.startswith(PROBE_PREFIX)] == [marker]


def token_usage(value):
    if not isinstance(value, dict) or not all(type(value.get(key)) is int and value[key] >= 0
                                               for key in REQUIRED_TOKEN_FIELDS):
        return None
    return {key: count for key, count in value.items()
            if key.endswith("_tokens") and type(count) is int and count >= 0}


def is_probe_command(command, probe):
    try:
        argv = shlex.split(command) if isinstance(command, str) else command
    except ValueError:
        return False
    return argv == ["python3", str(probe)]


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate tool fields.")
    return fields


def direct_probe(body, probe):
    try:
        args = json.loads(body.get("arguments") or body.get("input", ""), object_pairs_hook=unique_fields)
    except (TypeError, ValueError):
        return False
    return isinstance(args, dict) and is_probe_command(args.get("cmd", args.get("command")), probe)


def native_shell_call(script):
    # The installed exec transport stores JavaScript text. Only decode one literal
    # tool call whose returned object is printed as supplied by the runtime.
    if not isinstance(script, str):
        return None
    match = next((match for wrapper in JS_EXEC_WRAPPERS if (match := wrapper.fullmatch(script))), None)
    if not match:
        return None
    args = {}
    remaining = match["args"].strip()
    while remaining:
        prop = JS_PROPERTY.match(remaining)
        if not prop:
            return None
        key = prop["key"].strip('"')
        if key in args:
            return None
        try:
            args[key] = json.loads(prop["value"])
        except ValueError:
            return None
        remaining = remaining[prop.end():]
        if remaining and not remaining.startswith(","):
            return None
        remaining = remaining[1:].lstrip()
    return match["tool"], args


def native_shell_result(body):
    output = body.get("output")
    if (body.get("type") != "custom_tool_call_output" or not isinstance(output, list) or len(output) != 2
            or any(not isinstance(item, dict) or item.keys() != {"type", "text"}
                   or item["type"] != "input_text" or not isinstance(item["text"], str) for item in output)
            or not EXEC_HEADER.fullmatch(output[0]["text"])):
        return None
    try:
        result = json.loads(output[1]["text"], object_pairs_hook=unique_fields)
    except (TypeError, ValueError):
        return None
    if (not isinstance(result, dict) or result.keys() - COMMAND_RESULT_FIELDS
            or not isinstance(result.get("output"), str)):
        return None
    if "exit_code" in result:
        return result if "session_id" not in result and type(result["exit_code"]) is int else None
    process = result.get("session_id")
    return result if type(process) is int and process > 0 else None


def paired_output(entries):
    if len(entries) == 2 and entries[0][1]["type"] in TOOL_CALLS and entries[1][1]["type"] in TOOL_OUTPUTS:
        return entries[1]
    return None


def shell_arguments_supported(args, allowed):
    return args.keys() <= allowed and all(
        type(args[key]) is int and args[key] >= 0
        for key in ("yield_time_ms", "max_output_tokens") if key in args
    )


def native_probe_output(entries, native_calls):
    paired = paired_output(entries)
    if not paired or not (result := native_shell_result(paired[1])):
        return None
    completed_at = paired[0]
    chunks = [result["output"]]
    if (process := result.get("session_id")) is not None:
        for tool, call_args, events in native_calls:
            if events is entries:
                continue
            if tool == "exec_command":
                # An unrelated start with the same process ID makes the join ambiguous.
                if any((other := native_shell_result(body)) and other.get("session_id") == process
                       for _, body in events):
                    return None
            elif call_args.get("session_id") == process:
                paired = paired_output(events)
                if (not shell_arguments_supported(call_args, POLL_ARGUMENTS) or call_args.get("chars") != ""
                        or result.get("session_id") != process or events[0][0] <= completed_at
                        or not paired or not (result := native_shell_result(paired[1]))
                        or result.get("session_id", process) != process):
                    return None
                completed_at = paired[0]
                chunks.append(result["output"])
    return "".join(chunks) if result.get("exit_code") == 0 else None


def probe_request(events, marker, probe):
    starts = []
    native_calls = []
    for entries in events.values():
        for _, body in entries:
            kind, name = body["type"], body.get("name")
            if kind in TOOL_CALLS and name in DIRECT_SHELL_TOOLS and direct_probe(body, probe):
                starts.append((None, entries))
            elif kind == "custom_tool_call" and name == "exec":
                decoded = native_shell_call(body.get("input"))
                if decoded:
                    tool, args = decoded
                    native_calls.append((tool, args, entries))
                    if tool == "exec_command" and is_probe_command(args.get("cmd"), probe):
                        starts.append((args, entries))

    if len(starts) != 1:
        return None
    args, entries = starts[0]
    if args is None:
        paired = paired_output(entries)
        output = paired[1].get("output") if paired else None
    else:
        workspace = str(probe.parent.parent / "workspace")
        if not shell_arguments_supported(args, EXEC_ARGUMENTS) or args.get("workdir", workspace) != workspace:
            return None
        output = native_probe_output(entries, native_calls)
    if not isinstance(output, str):
        return None
    lines = output.splitlines()
    requests = [line.removeprefix(PUBLIC_REQUEST) for line in lines if line.startswith(PUBLIC_REQUEST)]
    if (runtime_probe_proved(lines, marker) and PUBLIC_ISOLATION in lines
            and len(requests) == 1 and re.fullmatch(r"[0-9a-f]{32}", requests[0])):
        return requests[0]
    return None


def session_id(value):
    if isinstance(value, str):
        try:
            return str(uuid.UUID(value))
        except ValueError:
            pass
    return None


def spawn_outcome(output):
    try:
        value = json.loads(output)
    except ValueError:
        return None
    if not isinstance(value, dict):
        return None
    if "agent_id" in value or "thread_id" in value:
        child = session_id(value.get("agent_id", value.get("thread_id")))
        if "agent_id" in value and "thread_id" in value and session_id(value["thread_id"]) != child:
            return None
        return ("session_id", child) if child else None
    task = value.get("task_name")
    if isinstance(task, str) and re.fullmatch(r"/root(?:/[A-Za-z0-9_-]+)+", task):
        return "agent_path", task
    if isinstance(value.get("error"), str) and value["error"].strip() and "task_name" not in value:
        return "error", None
    return None


def record_worker_opening(turn, text):
    ids = re.findall(r"^Current invocation ID: ([0-9a-f-]+)$", text, re.M)
    roles = re.findall(r"^Factory role: (builder|verifier|observer)$", text, re.M)
    if len(ids) != 1 or len(roles) != 1 or session_id(ids[0]) != ids[0]:
        return True
    known = turn["invocation_id"]
    if known is not None:
        return (known, turn["role"]) == (ids[0], roles[0])
    turn.update(invocation_id=ids[0], role=roles[0])
    return True


def inspect_rollout(path, probe_marker, probe, *, dispatch=False):
    result = {"session_id": None, "parent_session_id": None, "agent_path": None,
              "role": None, "runtime": None,
              "applied": [], "usage": None, "completed": False, "probe_passed": False,
              "public_check_request": None,
              "parse_error": False, "expected_children": 0, "expected_child_ids": [],
              "expected_child_paths": [],
              "unresolved_spawn_calls": 0}
    open_turns = set()
    work = False
    spawn_calls = set()
    spawn_results = {}
    probe_events = defaultdict(list)
    metadata_seen = False
    turns, current, latest_settings = [], None, None
    for index, line in enumerate(path.read_bytes().splitlines()):
        try:
            event = json.loads(line)
            body = event["payload"]
            kind = event["type"]
            if not isinstance(body, dict):
                raise ValueError("Invalid runtime event payload.")
        except (KeyError, TypeError, ValueError):
            result["parse_error"] = True
            continue
        if kind == "session_meta":
            source = body.get("source")
            native = source.get("subagent") if isinstance(source, dict) else None
            spawn = native.get("thread_spawn") if isinstance(native, dict) else None
            spawn = spawn if isinstance(spawn, dict) else {}
            parent = body.get("parent_thread_id") or spawn.get("parent_thread_id")
            own = session_id(body.get("id"))
            linked_parent = session_id(parent)
            if metadata_seen or own is None or parent is not None and linked_parent is None:
                result["parse_error"] = True
            metadata_seen = True
            role = body.get("agent_role") or spawn.get("agent_role")
            result.update(session_id=own, runtime=body.get("cli_version"),
                          parent_session_id=linked_parent, agent_path=spawn.get("agent_path"),
                          role=role if isinstance(role, str) else None)
        elif kind == "turn_context":
            settings = {"model": body.get("model"), "effort": body.get("effort")}
            if settings not in result["applied"]:
                result["applied"].append(settings)
            if dispatch:
                latest_settings = settings
                if current:
                    current["applied"] = settings
        elif kind == "event_msg":
            event_type = body.get("type")
            turn_id = body.get("turn_id")
            if event_type in ("task_started", "turn_started") and isinstance(turn_id, str) and turn_id:
                work = True
                open_turns.add(turn_id)
                if dispatch:
                    if current is not None:
                        result["parse_error"] = True
                    current = {"turn_id": turn_id, "applied": latest_settings, "calls": defaultdict(list),
                               "invocation_id": None, "role": None}
                    latest_settings = None
            elif dispatch and current and event_type == "user_message":
                text = body.get("message", "")
                if isinstance(text, str) and not record_worker_opening(current, text):
                    result["parse_error"] = True
            elif event_type in ("task_complete", "turn_complete", "turn_aborted") and isinstance(turn_id, str):
                open_turns.discard(turn_id)
                if dispatch and current and current["turn_id"] == turn_id:
                    calls = current.pop("calls")
                    current.update(completed=event_type != "turn_aborted",
                                   public_check_request=probe_request(calls, probe_marker, probe)
                                   if probe_marker else None)
                    turns.append(current)
                    current, latest_settings = None, None
            elif event_type == "token_count" and isinstance(body.get("info"), dict):
                usage = token_usage(body["info"].get("total_token_usage"))
                if usage is not None:
                    result["usage"] = usage
        elif kind == "response_item":
            event_type = body.get("type")
            if dispatch and current and event_type == "message" and body.get("role") == "user":
                content = body.get("content")
                if isinstance(content, list):
                    text = "\n".join(item["text"] for item in content if isinstance(item, dict)
                                     and item.get("type") == "input_text" and isinstance(item.get("text"), str))
                    if not record_worker_opening(current, text):
                        result["parse_error"] = True
            call = body.get("call_id")
            if not isinstance(call, str) or not call:
                if body.get("name") == "spawn_agent":
                    result["parse_error"] = True
                continue
            if probe_marker and event_type in TOOL_CALLS + TOOL_OUTPUTS:
                probe_events[call].append((index, body))
                if dispatch and current:
                    current["calls"][call].append((index, body))
            if event_type in TOOL_CALLS and body.get("name") == "spawn_agent":
                spawn_calls.add(call)
            elif event_type in TOOL_OUTPUTS and call in spawn_calls:
                output = body.get("output")
                if isinstance(output, str):
                    spawn_results[call] = None if call in spawn_results else spawn_outcome(output)
    for kind, child in filter(None, spawn_results.values()):
        if kind != "error":
            result["expected_children"] += 1
            result["expected_child_ids" if kind == "session_id" else "expected_child_paths"].append(child)
    result["unresolved_spawn_calls"] = sum(spawn_results.get(call) is None for call in spawn_calls)
    if request := probe_request(probe_events, probe_marker, probe):
        result.update(probe_passed=True, public_check_request=request)
    result["completed"] = work and not open_turns
    if dispatch:
        result["turns"] = turns
    return result


def cost_for(usage, settings):
    rates = settings.get("rates")
    if not usage or not rates:
        return None
    cached = usage["cached_input_tokens"]
    written = usage.get("cache_write_input_tokens", 0)
    unique = usage["input_tokens"] - cached - written
    if unique < 0 or written and "cache_write_input_per_million" not in rates:
        return None
    amount = (
        unique * rates["input_per_million"] + cached * rates["cached_input_per_million"]
        + written * rates.get("cache_write_input_per_million", 0)
        + usage["output_tokens"] * rates["output_per_million"]
    ) / 1_000_000
    return {"amount": round(amount, 8), "currency": rates["currency"], "basis": settings["rate_basis"]}


def collect_runtime(root, folder, metadata, settings, mode, process, *, factory_revision=None):
    records = []
    private_home = root / "private-runtime"
    evidence = folder / "runtime-records"
    evidence.mkdir()
    marker = runtime_probe_marker(metadata, mode, factory_revision)
    shared = metadata.get("worker_route") == "dispatch"
    for region in ("sessions", "archived_sessions"):
        for path in sorted((private_home / region).rglob("*.jsonl")):
            if path.is_symlink() or not path.is_file():
                continue
            saved = evidence / f"{len(records):03d}.jsonl"
            shutil.copyfile(path, saved)
            record = inspect_rollout(saved, marker, root / "test-command" / "probe.py", dispatch=shared)
            records.append(record | {"rollout": str(saved.relative_to(folder)),
                                     "sha256": sha256(saved.read_bytes())})
    return summarize_runtime(records, metadata, settings, mode, process,
                             dispatches=dispatch_records(folder) if shared else None)


def verify_runtime_records(folder, saved, metadata, settings, mode, process, attempt_root, factory_revision):
    paths = sorted((folder / "runtime-records").glob("*.jsonl"))
    require(paths and all(path.is_file() and not path.is_symlink() for path in paths),
            f"{mode} runtime preflight is missing its saved rollouts.")
    probe = Path(attempt_root) / "test-command" / "probe.py"
    marker = runtime_probe_marker(metadata, mode, factory_revision)
    shared = metadata.get("worker_route") == "dispatch"
    records = [inspect_rollout(path, marker, probe, dispatch=shared)
               | {"rollout": str(path.relative_to(folder)), "sha256": sha256(path.read_bytes())}
               for path in paths]
    observed = summarize_runtime(records, metadata, settings, mode, process,
                                 dispatches=dispatch_records(folder) if shared else None)
    require(observed == saved and evidence_ready(observed, mode),
            f"{mode} runtime rollouts do not establish linked sessions, settings, usage and isolated probes.")
    return observed


def linked_children(record, children):
    ids = {child["session_id"] for child in children}
    by_path = {}
    for child in children:
        path = child["agent_path"]
        if isinstance(path, str):
            by_path.setdefault(path, []).append(child["session_id"])
    paths = record["expected_child_paths"]
    if any(len(by_path.get(path, ())) != 1 for path in paths):
        return False
    linked = set(record["expected_child_ids"]) | {by_path[path][0] for path in paths}
    return len(linked) == record["expected_children"] and linked <= ids


def summarize_runtime(records, metadata, settings, mode, process, *, dispatches=None):
    root_id = session_id(metadata.get("session_id"))
    ids = [record["session_id"] for record in records]
    known = set(ids)
    children = {}
    for record in records:
        children.setdefault(record["parent_session_id"], []).append(record)
    reached = set()
    pending = [root_id] if root_id else []
    while pending:
        current = pending.pop()
        if current not in reached:
            reached.add(current)
            pending.extend(child["session_id"] for child in children.get(current, ()))
    inventory = bool(root_id and None not in known and reached == known and len(known) == len(records)
                     and [child["session_id"] for child in children.get(None, ())] == [root_id])
    inventory = inventory and all(
        not record["parse_error"] and not record["unresolved_spawn_calls"]
        and linked_children(record, children.get(record["session_id"], ()))
        for record in records
    )
    worker_turns = []
    if dispatches is not None:
        worker_turns, inventory = shared_inventory(records, dispatches, root_id, settings)
    complete_process = type(process.get("exit_code")) is int and process["exit_code"] == 0 and not any(
        process.get(key) for key in ("timed_out", "interrupted", "error")
    )
    if not complete_process:
        inventory = False
    if mode == "standalone" and len(records) != 1:
        inventory = False
    matched, mismatch = True, False
    version = settings["runtime"].removeprefix("codex-cli ")
    if any(turn["applied"] and any(value is not None and value != settings[key]
                                  for key, value in turn["applied"].items()) for turn in worker_turns):
        mismatch = True
    for record in records:
        if record["runtime"] not in (version, settings["runtime"]) or not record["applied"]:
            matched = False
        for applied in record["applied"]:
            for key, actual in applied.items():
                if actual is None:
                    matched = False
                elif actual != settings[key]:
                    mismatch = True
    match_status = ("mismatched" if mismatch else "matched"
                    if matched and inventory and metadata.get("runtime") == settings["runtime"]
                    else "unverified")

    available = Counter()
    accounted = set()
    for record in records:
        session = record["session_id"]
        if record["usage"] and session and session not in accounted:
            accounted.add(session)
            available.update(record["usage"])
    usage_complete = bool(inventory and len(accounted) == len(records) and all(
        record["completed"] for record in records
    ))
    counts = dict(available) if accounted else None
    billed = token_usage(metadata.get("whole_attempt_usage"))
    if billed is not None:
        counts = billed
        usage_complete = complete_process
    same_model = all(
        record["applied"] and all(item["model"] == settings["model"] for item in record["applied"])
        for record in records if record["session_id"] in accounted
    ) and bool(accounted)
    cost = cost_for(counts, settings) if same_model else None
    if (reported := metadata.get("whole_attempt_cost")) and isinstance(reported, dict):
        cost = reported
    return {
        **({"worker_invocations": worker_turns, "worker_route": "dispatch"} if dispatches is not None else {}),
        "match_status": match_status, "inventory_complete": inventory, "sessions": records,
        "root_session_id": root_id, "requested": {key: settings[key] for key in ("model", "effort")},
        "runtime": metadata.get("runtime"), "usage": counts,
        "usage_coverage": "whole_attempt" if usage_complete else "partial" if counts else "unknown",
        "cost": cost if usage_complete else None, "partial_cost": cost if not usage_complete else None,
        "cost_coverage": "unknown" if cost is None else "whole_attempt" if usage_complete else "partial",
    }


def saved_bytes(root, relative):
    """Read an exact attempt artifact without following links out of the capture."""
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        return None
    for part in path.parts:
        root = root / part
        if root.is_symlink():
            return None
    return root.read_bytes() if root.is_file() else None


def dispatch_records(folder):
    """Find captured invocation and report identities independently of the solver's claim.

    Run and its modules say what was recorded. The captured bytes are hashed here.
    """
    from neumann_factory.common import Refused
    from neumann_factory.run import Run

    records = []
    root = folder / "factory-runs"
    if root.is_symlink() or not root.is_dir():
        return records
    for directory in sorted(root.iterdir()):
        try:
            if saved_bytes(root, f"{directory.name}/run.json") is None:
                continue
            run = Run.inspect(directory)
            reports = {report["id"]: report for report in run.captured.reports}
            for item in run.sessions.summary().invocations:
                identity, role = item["invocation_id"], item["role"]
                relative = f"artifacts/{role}-{identity}"
                raw = saved_bytes(directory, f"{relative}/invocation.json")
                capture = json.loads(raw) if raw else {}
                report = saved_bytes(directory, f"{relative}/report.json")
                saved_hash = (item.get("report") or {}).get("sha256")
                report_entry = reports.get(item.get("report_id"), {})
                registered = (report_entry.get("path") == f"{relative}/report.json"
                              and report_entry.get("invocation_id") == identity
                              and report_entry.get("sha256") == saved_hash
                              and report is not None and sha256(report) == saved_hash)
                trusted = bool(raw and capture.get("finished_at") and capture.get("dispatch_id") == identity
                               and capture.get("worker_role") == role and capture.get("run_id") == directory.name
                               and capture.get("requested", {}).get("runtime") == "codex"
                               and (item.get("capture") or {}).get("sha256") == sha256(raw))
                records.append({"invocation_id": identity, "role": role,
                                "session_id": session_id(capture.get("session_id")),
                                "resumed": capture.get("resumed"), "trusted_capture": trusted,
                                "capture_sha256": sha256(raw) if raw else None,
                                "report_present": report is not None, "report_intact": registered,
                                "settlement": item["outcome"] if item["settled"] else "unresolved",
                                "return_problem": item.get("return_problem") if item["settled"] else None,
                                "recovered": item["recovered"]})
        except (OSError, ValueError, KeyError, AttributeError, TypeError, Refused):
            continue
    return records


def report_handoff(folder, route):
    if route == "dispatch":
        return {"route": route, "invocations": dispatch_records(folder)}
    reports = []
    root = folder / "factory-runs"
    if root.is_dir() and not root.is_symlink():
        for directory in sorted(root.iterdir()):
            try:
                state = json.loads(saved_bytes(root, f"{directory.name}/run.json") or b"{}")
                for report in state.get("reports", []):
                    data = saved_bytes(directory, report["path"])
                    producer = state["sessions"][report["session_index"]]
                    reports.append({"kind": report["kind"], "path": report["path"], "sha256": report["sha256"],
                                    "intact": data is not None and sha256(data) == report["sha256"],
                                    "producer": producer.get("session_id", "unknown"),
                                    "original_return_fidelity": "unknown"})
            except (OSError, KeyError, IndexError, TypeError, ValueError):
                continue
    return {"route": route, "registered_reports": reports}


def shared_inventory(records, dispatches, root_id, settings):
    """Match every child CLI turn to its capture and require complete independent observations."""
    ids = [record["session_id"] for record in records]
    by_invocation = {row["invocation_id"]: row for row in dispatches}
    seen = set()
    turns = []
    valid = bool(root_id and root_id in ids and None not in ids and len(set(ids)) == len(ids))
    for record in records:
        if (record["parse_error"] or record["parent_session_id"] is not None
                or record["expected_children"] or record["unresolved_spawn_calls"]):
            valid = False
        if record["session_id"] == root_id:
            continue
        if not record["turns"]:
            valid = False
        for index, turn in enumerate(record["turns"]):
            identity = turn["invocation_id"]
            invocation = by_invocation.get(identity, {})
            if (identity in seen or not invocation.get("trusted_capture")
                    or invocation.get("session_id") != record["session_id"]
                    or invocation.get("role") != turn["role"]
                    or invocation.get("resumed") is not (index > 0)
                    or not turn["completed"]
                    or turn["applied"] != {key: settings[key] for key in ("model", "effort")}):
                valid = False
            seen.add(identity)
            turns.append(turn | {"session_id": record["session_id"],
                                 "report_intact": invocation.get("report_intact", False)})
    return turns, valid and seen == set(by_invocation)


def probe_requests(evidence):
    sessions = evidence["sessions"]
    if evidence.get("worker_route") == "dispatch":
        return ([record["public_check_request"] for record in sessions
                 if record["session_id"] == evidence["root_session_id"]]
                + [turn["public_check_request"] for turn in evidence["worker_invocations"]])
    return [record["public_check_request"] for record in sessions]


def evidence_ready(evidence, mode):
    sessions = evidence["sessions"]
    requests = probe_requests(evidence)
    if (evidence["match_status"] != "matched" or not evidence["inventory_complete"]
            or evidence["usage_coverage"] != "whole_attempt" or None in requests
            or len(set(requests)) != len(requests)):
        return False
    if evidence.get("worker_route") == "dispatch":
        turns = evidence["worker_invocations"]
        builders = [turn["session_id"] for turn in turns if turn["role"] == "builder"]
        return (len(requests) == 5 and Counter(turn["role"] for turn in turns) ==
                {"builder": 2, "verifier": 1, "observer": 1}
                and len(set(builders)) == 1 and len(sessions) == 4
                and all(turn["report_intact"] for turn in turns))
    if not all(record["probe_passed"] for record in sessions):
        return False
    if mode == "standalone":
        return len(sessions) == 1
    workers = Counter(record["role"] for record in sessions if record["parent_session_id"])
    return all(workers[role] >= 1 for role in NATIVE_ROLES) and workers["builder"] >= 2
