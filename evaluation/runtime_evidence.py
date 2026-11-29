"""Inspect attempt-scoped Codex rollouts after the driver and its workers stop."""

from collections import Counter
import json
import shlex
import shutil
import uuid

if __package__:
    from .grading import sha256
else:
    from grading import sha256


NATIVE_ROLES = ("builder", "verifier", "observer")
REQUIRED_TOKEN_FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens")


def token_usage(value):
    if not isinstance(value, dict) or not all(type(value.get(key)) is int and value[key] >= 0
                                               for key in REQUIRED_TOKEN_FIELDS):
        return None
    return {key: count for key, count in value.items()
            if key.endswith("_tokens") and type(count) is int and count >= 0}


def is_probe_command(body, probe):
    try:
        arguments = json.loads(body.get("arguments") or body.get("input", ""))
        command = arguments.get("cmd", arguments.get("command"))
        argv = shlex.split(command) if isinstance(command, str) else command
    except (AttributeError, TypeError, ValueError):
        return False
    return argv == ["python3", str(probe)]


def inspect_rollout(path, nonce, probe):
    result = {"session_id": None, "parent_session_id": None, "role": None, "runtime": None,
              "applied": [], "usage": None, "completed": False, "probe_passed": False,
              "parse_error": False, "expected_children": 0, "expected_child_ids": [],
              "unresolved_spawn_calls": 0}
    open_turns = set()
    work = False
    spawn_calls = set()
    answered_spawn_calls = set()
    probe_calls = set()
    for line in path.read_bytes().splitlines():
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
            spawn = native.get("thread_spawn", {}) if isinstance(native, dict) else {}
            result.update(session_id=body.get("id"), runtime=body.get("cli_version"),
                          parent_session_id=body.get("parent_thread_id") or spawn.get("parent_thread_id"),
                          role=body.get("agent_role") or spawn.get("agent_role"))
        elif kind == "turn_context":
            settings = {"model": body.get("model"), "effort": body.get("effort")}
            if settings not in result["applied"]:
                result["applied"].append(settings)
        elif kind == "event_msg":
            event_type = body.get("type")
            if event_type in ("task_started", "turn_started"):
                work = True
                open_turns.add(body.get("turn_id"))
            elif event_type in ("task_complete", "turn_complete", "turn_aborted"):
                open_turns.discard(body.get("turn_id"))
            elif event_type == "token_count" and isinstance(body.get("info"), dict):
                usage = token_usage(body["info"].get("total_token_usage"))
                if usage is not None:
                    result["usage"] = usage
        elif kind == "response_item":
            event_type = body.get("type")
            call = body.get("call_id")
            if event_type in ("function_call", "custom_tool_call") and call:
                if body.get("name") == "spawn_agent":
                    spawn_calls.add(call)
                if nonce and body.get("name") in ("exec_command", "shell", "shell_command") and is_probe_command(body, probe):
                    probe_calls.add(call)
            elif event_type in ("function_call_output", "custom_tool_call_output"):
                output = body.get("output")
                if isinstance(output, str):
                    if call in probe_calls and "evaluation:runtime-probe:" + nonce in output:
                        result["probe_passed"] = True
                    if call in spawn_calls:
                        answered_spawn_calls.add(call)
                        try:
                            child = json.loads(output)
                        except ValueError:
                            child = None
                        if isinstance(child, dict) and any(child.get(key) for key in ("agent_id", "task_name", "thread_id")):
                            result["expected_children"] += 1
                            child_id = child.get("agent_id") or child.get("thread_id")
                            if child_id:
                                try:
                                    result["expected_child_ids"].append(str(uuid.UUID(child_id)))
                                except (AttributeError, TypeError, ValueError):
                                    pass
    result["unresolved_spawn_calls"] = len(spawn_calls - answered_spawn_calls)
    result["completed"] = work and not open_turns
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


def collect_runtime(root, folder, metadata, settings, mode, process):
    records = []
    private_home = root / "private-runtime"
    evidence = folder / "runtime-records"
    evidence.mkdir()
    for region in ("sessions", "archived_sessions"):
        for path in sorted((private_home / region).rglob("*.jsonl")):
            if path.is_symlink() or not path.is_file():
                continue
            saved = evidence / f"{len(records):03d}.jsonl"
            shutil.copyfile(path, saved)
            record = inspect_rollout(saved, metadata.get("probe_nonce"), root / "test-command" / "probe.py")
            records.append(record | {"rollout": str(saved.relative_to(folder)),
                                     "sha256": sha256(saved.read_bytes())})
    root_id = metadata.get("session_id")
    ids = [record["session_id"] for record in records]
    known = set(ids)
    children = {}
    for record in records:
        children.setdefault(record["parent_session_id"], set()).add(record["session_id"])
    reached = set()
    pending = [root_id] if root_id else []
    while pending:
        current = pending.pop()
        if current not in reached:
            reached.add(current)
            pending.extend(children.get(current, ()))
    inventory = bool(root_id and reached == known and len(known) == len(records)
                     and children.get(None) == {root_id})
    inventory = inventory and all(
        not record["parse_error"] and not record["unresolved_spawn_calls"]
        and len(actual := children.get(record["session_id"], set())) >= record["expected_children"]
        and set(record["expected_child_ids"]) <= actual
        for record in records
    )
    complete_process = process.get("exit_code") == 0 and not any(
        process.get(key) for key in ("timed_out", "interrupted")
    )
    if not complete_process:
        inventory = False
    if mode == "standalone" and len(records) != 1:
        inventory = False
    matched, mismatch = True, False
    version = settings["runtime"].removeprefix("codex-cli ")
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
        "match_status": match_status, "inventory_complete": inventory, "sessions": records,
        "root_session_id": root_id, "requested": {key: settings[key] for key in ("model", "effort")},
        "runtime": metadata.get("runtime"), "usage": counts,
        "usage_coverage": "whole_attempt" if usage_complete else "partial" if counts else "unknown",
        "cost": cost if usage_complete else None, "partial_cost": cost if not usage_complete else None,
        "cost_coverage": "unknown" if cost is None else "whole_attempt" if usage_complete else "partial",
    }


def evidence_ready(evidence, mode):
    sessions = evidence["sessions"]
    if (evidence["match_status"] != "matched" or evidence["usage_coverage"] != "whole_attempt"
            or not all(record["probe_passed"] for record in sessions)):
        return False
    if mode == "standalone":
        return len(sessions) == 1
    workers = Counter(record["role"] for record in sessions if record["parent_session_id"])
    return all(workers[role] >= 1 for role in NATIVE_ROLES) and workers["builder"] >= 2
