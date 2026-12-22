# Give the Codex and Claude Code CLIs one owning module

## Why

Four launchers each know the command lines, environment and output formats of
both CLIs: worker dispatch, the Observer review, the approved Observer handoff
and the feedback chat. They disagree. Worker dispatch ignores Anthropic API
keys and cloud provider switches, and the other three would use them. The
handoff launcher has no test.

## What Changes

- Add `neumann_factory/agents.py` with a small interface: `Turn` runs one
  background turn, `read_turn` interprets its captured output, `ask` returns
  one answer, `read_activity` lists the steps of a captured Claude Code
  session for tracing, `open_chat` opens an interactive chat, `current_chat` identifies
  the chat running a command and `launch_args` gives the model and effort
  arguments.
- Remove `claude.py` and `codex.py`, the launch code in `session.py`,
  `feedback_hosts.py`, `role.py` and `common.py`, and the decoding of Claude
  Code output in `tracing.py`. Tracing keeps its own summary.
- **BREAKING** Every Claude Code session the Factory opens uses the
  subscription. API keys and Bedrock, Vertex and Foundry switches are ignored
  for reviews, handoffs and chats too.
- An approved handoff to Claude Code checks the sign-in first and uses
  `--permission-prompts none`, as worker dispatch does. If the Coordinator
  cannot start, the handoff becomes manual.
- Test the module through its interface with stand-in CLIs, test the handoff
  launcher, and drop the feedback tests that repeated the command lines.
- Restore the two `stop_group` tests written for the test split.

`session.py` still decides which worker runs and owns its evidence. Reading
chat transcripts stays in the feedback code. LangSmith keeps adding its own
options to a worker turn, and the saved `claude_session_id` stays because
tracing uses it.

## Capabilities

### Modified Capabilities

- `role-model-selection` adds one rule for the account of Claude Code sessions.

## Impact

`neumann_factory/`, its tests, `AGENTS.md` and the operating guide. Commands,
flags, run records and captured evidence keep their format.
