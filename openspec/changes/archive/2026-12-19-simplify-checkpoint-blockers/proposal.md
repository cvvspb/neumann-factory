## Why

A Coordinator currently has to explain routine checkpoints that the Factory
can describe from the operation itself. Separately setting a blocked phase
and a list of blockers creates contradictory states. Even with an outstanding
blocker, completion can currently succeed and discard it.

## What Changes

- Make `checkpoint --reason` optional for every operation. Generate useful
  history automatically and retain supplied explanations as human context.
- **BREAKING** Remove `blocked` as a phase. Derive blocked status for an active
  run from outstanding blockers and preserve whether it is building or
  verifying. Unresolved blockers prevent completion.
- Keep repeatable `--blocker` and `--clear-blockers` as mutually exclusive
  operations. Clearing a pause alone never consumes a repair.
- Keep explicit entry to verifying and cancellation, the agreed automatic
  next-action guidance, evidence gates and recovery safeguards. Automatic
  entry to verifying is a separate decision.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` defines optional reasons and blocker handling throughout
  the run lifecycle.

## Impact

Update CLI parsing, history and invalidation records, status and handoffs,
worker dispatch, checks, completion, tracing observations, instructions,
workflows, docs and tests where affected. Preserve prior history and
authoritative evidence. Do not expose free-text reasons or blockers in
metadata traces.
