## Why

The Coordinator already receives a selection containing all resolved delivery
roles, per-field sources and the Factory revision. Passing the original
overrides again at run creation makes two files describe the same choices.

## What Changes

- **BREAKING** Replace `start --role-overrides` and `start --coordinator-selection`
  with one optional `start --role-settings FILE`.
- Use the Coordinator selection from `role-settings --role coordinator`.
  Apply caller overrides once at lookup and recover caller-sourced fields
  at start. Recheck the effective settings and Factory revision.
- Keep starting without a selection for an existing chat using defaults.
  Update fresh-session handoffs and evaluation callers.

## Capabilities

### Modified Capabilities

- `role-model-selection` carries the effective settings in one handoff.

## Impact

Update parsing, validation, consumers, role instructions, workflow, guides and
tests. Keep the four configuration layers and existing saved-run behaviour.
