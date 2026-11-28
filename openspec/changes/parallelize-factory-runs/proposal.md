## Why

Two accepted changes in the same project should be able to progress at the
same time. The Factory already keeps run state per checkout. A consistent
worktree location and clear ownership make parallel runs easy to find,
merge and clean up.

## What Changes

- Give each concurrent run its own Git worktree and feature branch. Default
  to `.worktrees/<change-slug>/` under the primary checkout.
- Have each feature Coordinator merge its own change and remove its worktree
  after preserving the run record. Serialize updates to the shared branch.
- Demonstrate the workflow with two real Factory runs on Neumann Factory.

## Capabilities

### New Capabilities

- `parallel-factory-runs` covers worktree placement, integration ownership,
  cleanup and the self-hosted pilot.

## Impact

Deliver a documented local workflow using Git and the installed agent
runtime. Automated worktree management and remote publication are out of scope.
