## Why

Coordinators have supplied agent names in place of runtime IDs and often
cannot observe their own model and reasoning effort. Native runtime
identifiers can link a run to its originating session and individual thread
without requiring the caller to transcribe them.

## What Changes

- **BREAKING** Remove `--session-id`, `--runtime`, `--model` and `--effort` from
  `start`. Detect the initial Coordinator's identity from the runtime environment.
- Distinguish a Codex session from its individual threads. Keep unavailable
  observations unknown and avoid misattributing inherited identifiers.
- Preserve the parent trace context separately from the worker's environment.
  Retain checkpoint observations, captured launches and evaluation checks.

## Capabilities

### Modified Capabilities

- `role-model-selection` records automatic Coordinator observations on startup.
- `factory-tracing` distinguishes parent context and worker identity.

## Impact

Update the CLI, initial session record, tracing and worker environment, affected
callers including evaluation, role instructions, documentation and tests.
