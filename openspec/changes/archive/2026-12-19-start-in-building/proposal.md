## Why

A run already has a saved assignment, validated inputs and role settings at
creation. The first checkpoint usually repeats those checks and changes the
phase without adding a delivery decision.

## What Changes

- **BREAKING** Remove the `ready` phase. Start in `building` with the required
  assignment and authorise immediate Builder dispatch without a checkpoint.
- Keep dispatch explicit. After an interruption use `resume` to check for
  drift and resolve discrepancies before dispatching.
- Report the initial phase in the start event and keep subsequent checkpoints.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` defines the first action and resumption safeguards.
- `factory-tracing` reports the initial building phase on the start event.

## Impact

Update the run lifecycle, handoff, affected callers, delivery instructions,
tests and trace expectations. Preserve verification, repair, reconciliation
and the checks on accepted inputs. Keep the existing role choices.
