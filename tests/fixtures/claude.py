from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

for variable in ("CODEX_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID"):
    assert variable not in os.environ
if sys.argv[1:3] == ["auth", "status"]:
    print(json.dumps({"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty"}))
    sys.exit(0)
session = sys.argv[sys.argv.index("--session-id") + 1]
prompt = sys.stdin.buffer.read()
run_prefix = b"Run and evidence: "
run_path, = (line.removeprefix(run_prefix) for line in prompt.splitlines() if line.startswith(run_prefix))
run_id = Path(run_path.decode()).parent.name
capture = Path(".agent/runs") / run_id / "artifacts" / ("claude-" + session)
dispatch, = map(json.loads, (capture / "events.jsonl").read_text().splitlines())
assert dispatch["event"] == "worker_dispatched" and dispatch["claude_session_id"] == session
assert dispatch["run_id"] == run_id
assert prompt == (capture / "prompt.md").read_bytes()

def option(field):
    return sys.argv[sys.argv.index(field) + 1] if field in sys.argv else None


flags = {argument.partition("=")[0] for argument in sys.argv[1:] if argument.startswith("--")}
assert sys.argv.count("--permission-prompts") == 1 and option("--permission-prompts") == "none"
assert flags.isdisjoint({
    "--safe-mode",
    "--tools", "--allowedTools", "--allowed-tools", "--disallowedTools", "--disallowed-tools",
    "--permission-mode", "--chrome", "--no-chrome", "--add-dir",
    "--dangerously-skip-permissions", "--allow-dangerously-skip-permissions",
})
native_plugin = os.environ.get("FACTORY_NATIVE_PLUGIN")
if native_plugin:
    assert option("--plugin-dir") == native_plugin and option("--setting-sources") == ""
    assert "CLAUDE_CODE_SAFE_MODE" not in os.environ
    assert sys.argv.count("--strict-mcp-config") == 1
    assert sys.argv.count("--mcp-config") == 1 and json.loads(option("--mcp-config")) == {"mcpServers": {}}
    assert os.environ["TRACE_TO_LANGSMITH"] == "true" and os.environ["CC_LANGSMITH_PROJECT"] == "fixture"
    assert os.environ["LANGSMITH_ENDPOINT"] == "https://eu.api.smith.langchain.com"
    assert os.environ["LANGSMITH_PROFILE"] == "eu" and "LANGSMITH_API_KEY" not in os.environ
    parent, child = os.environ["CC_LANGSMITH_PARENT_DOTTED_ORDER"].split(".")
    assert parent.endswith(dispatch["dispatch_id"]) and child.endswith(session)
    metadata = json.loads(os.environ["CC_LANGSMITH_METADATA"])
    assert metadata["thread_id"] == metadata["claude_session_id"] == session
    assert all(metadata[key] == dispatch[key] for key in ("dispatch_id", "run_id", "assignment_id", "attempt"))
else:
    assert flags <= {"--verbose", "--output-format", "--session-id", "--permission-prompts", "--model", "--effort"}
    assert os.environ.get("CLAUDE_CODE_SAFE_MODE") == os.environ.get("FACTORY_EXPECTED_SAFE_MODE")
    assert os.environ.get("TRACE_TO_LANGSMITH") == "false"

review_path = capture / "review.diff"
if dispatch["worker_role"] in {"verifier", "observer"}:
    assert review_path.is_file() and str(review_path.resolve()).encode() in prompt
else:
    assert not review_path.exists()

for field in ("model", "effort"):
    expected = os.environ.get(f"FACTORY_EXPECTED_{field.upper()}")
    if expected is not None:
        assert sys.argv.count("--" + field) == 1 and option("--" + field) == expected
model = os.environ.get("FACTORY_OBSERVED_MODEL", option("--model") or "claude-fixture")
effort = os.environ.get("FACTORY_OBSERVED_EFFORT")
print(json.dumps({"type": "system", "subtype": "init", "session_id": session,
                  **({"model": model} if model else {}), **({"reasoning_effort": effort} if effort else {})}))
def activity(event_type, content, **fields):
    envelope = {"type": event_type, "session_id": session,
                "timestamp": datetime.now(timezone.utc).isoformat(), **fields}
    envelope["message"] = {"content": [content]}
    if event_type == "assistant":
        envelope["message"].update(id="msg_fixture", model=os.environ.get("FACTORY_RESPONSE_MODEL", model),
                                   usage={"input_tokens": 42, "output_tokens": 1})
    print(json.dumps(envelope))
activity("assistant", {"type": "thinking", "thinking": "PRIVATE_FIXTURE_THINKING"})
activity("assistant", {"type": "tool_use", "name": "Read", "id": "call_fixture",
                       "input": {"file_path": "PRIVATE_FIXTURE_PATH"}})
activity("user", {"type": "tool_result", "tool_use_id": "call_fixture",
                  "content": "PRIVATE_FIXTURE_FILE"},
         tool_use_result={"file": {"content": "PRIVATE_FIXTURE_FILE",
                                    "numLines": 3, "startLine": 2}})
result = os.environ.get("FACTORY_FIXTURE_RESULT", "PRIVATE_FIXTURE_RESULT")
if dispatch["worker_role"] == "verifier" and "FACTORY_FIXTURE_RESULT" not in os.environ:
    state = json.loads(Path(run_path.decode()).read_bytes())
    candidate = state["candidate"]
    latest = {record["check_id"]: record["id"] for record in state["checks"]}
    result = json.dumps({
        "verdict": "pass",
        "candidate_commit": candidate["commit"] if candidate else state["starting_commit"],
        "accepted_input_fingerprint": state["accepted_input_fingerprint"],
        "required_check_ids": state["required_check_ids"],
        "evidence_ids": [latest[key] for key in state["required_check_ids"] if key in latest],
        "requirement_references": [state["change"]],
        "omissions": [],
        "findings": "PRIVATE_FIXTURE_RESULT",
    })
envelope = {"type": "result", "session_id": session, "result": result, "usage": {"input_tokens": 42}}
print(json.dumps(envelope))
if os.environ.get("FACTORY_FIXTURE_DUPLICATE_RESULT"):
    print(json.dumps(envelope))
sys.exit(int(os.environ["FACTORY_FIXTURE_EXIT"]))
