## Why

The Coordinator can already let the Factory generate a unique run ID. The
first action is also predictable once the assignment is saved. Asking a
Coordinator to choose a name and repeat the first action adds work for every run.

## What Changes

- **BREAKING** Remove `--run` and `--next` from `start`. Generate the run ID
  every time and return it for use by later commands.
- Set an actionable initial handoff for preparing Builder dispatch. Keep
  the run ready for the Coordinator and preserve the saved assignment.
- Update callers to use the returned ID and keep existing options on other commands.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` defines the inputs and initial handoff for a new run.

## Impact

The start parser, run creation, delivery instructions, evaluation callers
and test fixtures must agree on how to start and refer to a run.
