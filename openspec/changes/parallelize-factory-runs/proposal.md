## Why

Two accepted changes in the same project should be able to progress at the
same time. The Factory already keeps run state per checkout. A consistent
worktree location and a named integration owner make parallel runs easy to
find, merge and clean up.

## What Changes

- Give each concurrent run its own Git worktree and feature branch. Default
  to `.worktrees/<change-slug>/` under the primary checkout.
- Name one existing Coordinator to own merges into the shared target branch
  and remove worktrees after preserving their run records.
- Demonstrate the workflow with two real Factory runs on Neumann Factory.

## Capabilities

### New Capabilities

- `parallel-factory-runs` covers worktree placement, integration ownership,
  cleanup and the self-hosted pilot.

## Impact

Deliver a documented local workflow using Git and the installed agent
runtime. Automated worktree management and remote publication are out of scope.
