## Why

A user can assign delivery to an open chat or resume it with a different
model. An unavailable effort setting or a different observed Coordinator
model currently stops work even when the checks and Verifier agree.

## What Changes

- Treat interactive Coordinator settings as observations. Preserve available
  observations separately from launch choices and leave missing values unknown.
- **BREAKING** Remove the open-chat comparison and confirmation flags from
  startup, and the open-chat comparison and observation flags from role lookup.
- Keep fresh launch selection, revision and preflight checks, saved worker
  settings, report attribution, verification rules and model-matched evaluation.

## Capabilities

### Modified Capabilities

- `role-model-selection` — let an interactive Coordinator continue across changes of chat.

## Impact

Update the CLI, role and session handling, checkpoints, instructions and tests.
Keep the four role configuration sources and their precedence unchanged.
