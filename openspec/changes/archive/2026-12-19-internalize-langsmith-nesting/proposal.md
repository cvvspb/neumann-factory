## Why

Dispatch should send one task to a worker. Manual publication of old captures
and restarting LangSmith nesting complicate the same interface. The normal
nesting path also re-enters the public CLI to locate a capture the integration
already knows about.

## What Changes

- **BREAKING** Remove `--publish-session` and `--nest-dispatch` without aliases
  or replacement user commands. A dispatch accepts only its role and brief.
- Keep automatic publication of configured worker metadata. Remove manual
  publication and manual recovery of saved captures. Retain local records
  and make failures visible without changing delivery or evidence outcomes.
- Keep automatic, bounded, asynchronous Codex nesting within the LangSmith
  integration for eligible published native traces. Preserve its existing
  opt-ins, identity validation, deduplication, receipts and response to a
  change in integration selection. No persistent worker or scheduler.

## Capabilities

### Modified Capabilities

- `factory-tracing` owns automatic nesting without public retry operations.
- `accepted-run-inputs` selects the active run for every dispatch.

## Impact

Simplify the CLI and run logic, remove obsolete manual retry dependencies
and update affected callers, tests and operator guidance. Retain the
repository tracing settings, worker outcome, local session capture and
verification behaviour. Preserve unrelated changes and historical records.
