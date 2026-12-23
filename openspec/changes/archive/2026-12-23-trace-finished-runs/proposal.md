# Trace a run after it has finished

## Why

Tracing runs inside delivery. The commands send observations at the start, at each
saved step and around each worker. With LangSmith selected, tracing also chooses a
Claude worker's options and environment, and one upload can hold a command for 90
seconds. Codex workers get no steps. No archived run on the maintainer's computer
has a trace.

The user agreed on 2026-12-23 to replace this with one command that reads a
finished run ("OK go ahead with 3").

## What Changes

- Add `tools/trace_run.py RUN_DIRECTORY`. It reads the saved files of a finished
  run and prints its trace as JSON. With `--langsmith` it also uploads the trace to
  the EU LangSmith project and profile that the checkout already configures.
- A trace holds the run, its delivery steps and each worker turn with its model
  responses and tool calls. For Codex the steps come from Codex's own session log
  on this computer. Without that log the turn is shown without steps.
- Prompts, responses, tool arguments and results stay out of traces.
- **Removed:** tracing from every delivery command and from the worker launch, the
  tracing plugin interface, live run traces, native LangSmith capture of full
  conversations and nesting inside a Codex chat. The settings
  `neumannFactory.tracingPlugin`, `langsmithRunTracing`, `langsmithNativePlugin` and
  `langsmithCodexNesting` go with them.
- Withdraw `adopt-opentelemetry-tracing`, which adds more live tracing, and close
  NF-4 in `TODO.md`.

## Capabilities

- `factory-tracing` describes the command and keeps delivery free of tracing.
- `role-model-selection` and `accepted-run-inputs` lose their mentions of live
  tracing.

## Limits

- Only finished runs in the record format of the Factory that reads them can be
  traced. Runs archived before the format last changed cannot.
- Codex's session log has no documented format. If it changes or is deleted, the
  steps of Codex workers are missing and the rest of the trace still works.
- The Factory keeps setting `TRACE_TO_LANGSMITH=false` for Claude Code workers, so
  that a LangSmith plugin installed for other work does not upload them.
