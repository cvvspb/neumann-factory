## Why

A Designer can start writing specs while other work is in progress in the
target checkout. A dedicated worktree isolates drafting and gives the
Coordinator a place to continue from the exact revision the Designer recorded
at acceptance.

## What Changes

- Before writing the first spec, the Designer creates a dedicated feature
  worktree from the intended target branch and records its starting commit.
- On acceptance, the Designer commits the agreed specs on the feature branch.
  The Designer merges the spec-only change to the shared target branch
  (`main` in Neumann Factory) only when the user explicitly asks.
- The Designer hands over the same worktree, accepted commit and exact binding
  paths. The Coordinator takes over edits, starts the run in that worktree
  and owns implementation integration and cleanup.
- A Coordinator starting directly from accepted specs reuses a supplied
  feature worktree. Otherwise, the Coordinator creates one before starting
  the run from a committed target revision that contains the accepted files.

## Capabilities

### Modified Capabilities

- `change-design`: Isolate spec drafting, record accepted specs and transfer
  the Designer's worktree to the Coordinator.

## Impact

Update the Designer and Coordinator roles, the change workflow and contributor
guidance. Align the glossary's design handoff definition and reuse the existing
revision-bound run interface.
