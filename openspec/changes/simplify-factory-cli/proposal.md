## Why

The helper already knows its own location and Git can identify the current
project. Repeating both paths invites mistakes between worktrees. The static
release label cannot identify the pinned code, and the primary change path
already identifies the agreement.

## What Changes

- Default to the current Git worktree. Keep an explicit project root for callers targeting another checkout.
- **BREAKING** Remove the version display, Factory path override and separate change ID option. Remove release branding from current instructions.
- Preserve Git revision checks and JSON format checks.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` — select the target checkout and identify the change.

## Impact

The CLI, run creation, saved trace retry, role instructions, examples and
temporary repository tests change together. Historical records stay intact.
