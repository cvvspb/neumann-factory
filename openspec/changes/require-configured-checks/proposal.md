## Why

The project already determines which checks must pass. Choosing a subset for
a run can allow delivery despite a failed configured check. The assignment
can carry context about replacement runs without a separate start reason.

## What Changes

- **BREAKING** Remove `--required` from `start` and `checkpoint`. Require every
  currently configured check at start and after reconciliation.
- **BREAKING** Remove `start --reason`. Retain the generated history entry,
  record predecessor details in replacement assignments and keep checkpoint
  reasons.
- Keep individual checks available for development and preserve evidence,
  reconciliation and verification safeguards.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` defines the checks that govern completion.
- `role-model-selection` records why a new run replaces a previous selection.

## Impact

Update the CLI, run state, callers, tests, guidance and Coordinator
instructions. No additional configuration is needed.
