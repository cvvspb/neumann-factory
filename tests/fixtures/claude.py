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
if os.environ.get("FACTORY_NATIVE_PLUGIN"):
    assert sys.argv[sys.argv.index("--plugin-dir") + 1] == os.environ["FACTORY_NATIVE_PLUGIN"]
    assert "--safe-mode" not in sys.argv and "--strict-mcp-config" in sys.argv
    assert os.environ["TRACE_TO_LANGSMITH"] == "true" and os.environ["CC_LANGSMITH_PROJECT"] == "fixture"
    assert os.environ["LANGSMITH_ENDPOINT"] == "https://eu.api.smith.langchain.com"
    assert os.environ["LANGSMITH_PROFILE"] == "eu" and "LANGSMITH_API_KEY" not in os.environ
if os.environ.get("FACTORY_REQUIRE_SAFE_MODE"):
    assert "--safe-mode" in sys.argv and "--plugin-dir" not in sys.argv
    assert os.environ.get("TRACE_TO_LANGSMITH") == "false"
def option(field):
    return sys.argv[sys.argv.index(field) + 1] if field in sys.argv else None

assert option("--permission-prompts") == "none"
assert "--add-dir" not in sys.argv and "--dangerously-skip-permissions" not in sys.argv
assert "--allow-dangerously-skip-permissions" not in sys.argv
role = dispatch["worker_role"]
tools = set(option("--tools").split(","))
read_tools = {"Read", "Glob", "Grep"}
review_path = capture / "review.diff"
if role in {"verifier", "observer"}:
    assert tools == read_tools and option("--permission-mode") == "dontAsk"
    assert "--allowedTools" not in sys.argv and option("--disallowedTools") == "mcp__*"
    assert "--no-chrome" in sys.argv and sys.argv.count("--strict-mcp-config") == 1
    assert json.loads(option("--mcp-config")) == {"mcpServers": {}}
    assert review_path.is_file() and str(review_path.resolve()).encode() in prompt
else:
    assert tools == read_tools | {"Edit", "Write", "Bash"} | ({"Agent"} if role in {"coordinator", "designer"} else set())
    assert option("--permission-mode") == "auto"
    assert "--allowedTools" not in sys.argv and "--allowed-tools" not in sys.argv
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
print(json.dumps({"type": "result", "session_id": session,
                  "result": "PRIVATE_FIXTURE_RESULT", "usage": {"input_tokens": 42}}))
sys.exit(int(os.environ["FACTORY_FIXTURE_EXIT"]))
