## Why

The Coordinator has to switch executables to launch a Claude Code worker even
though the Factory already owns the run, its role selections and its evidence.
That split also puts session preparation in Run and hides another caller in
the tracing adapter.

## What Changes

- **BREAKING** Replace the standalone Claude launcher with
  `neumann-factory --project PROJECT launch --run RUN --role ROLE`.
- Use the run's pinned instructions and saved choices. Keep the separate
  Coordinator checkpoint for importing a completed capture.
- Move session preparation into Session and update launch and trace retry
  callers. Native Codex workers continue to use the host.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `role-model-selection` — launch a Claude Code role from a saved run through
  the Factory CLI.

## Impact

The Factory entry point, run and session modules, Claude capture, tracing,
operating instructions and tests change together. No data migration is needed.
