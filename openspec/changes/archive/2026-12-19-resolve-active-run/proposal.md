## Why

A checkout already permits just one active run. Repeating its generated ID
for every dispatch, check and checkpoint adds no selection in ordinary
delivery. Inspection and trace retries can still address older work.

## What Changes

- **BREAKING** Remove `--run` from `launch`, `checkpoint`, `check` and `complete`.
  Select the checkout's sole active run for delivery.
- Default `resume` to that run. Keep `resume --run ID` for explicit inspection
  and `role-settings --run ID` for reading saved choices.
- Retain run IDs and ownership checks in evidence and captures. Guard against
  delayed commands from an identifiable earlier Coordinator and support
  deliberate takeover using the existing Coordinator checkpoint.
- Locate a trace retry by its saved Claude session, even after the run ends.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` defines active run discovery and resumption.
- `role-model-selection` uses the active run when dispatching a worker.

## Impact

Update the helper, tracing retry callers, evaluation, documentation, roles,
workflows and tests. Keep the checked-out worktree as the scope of discovery.
