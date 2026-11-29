## Why

The Factory's landing recipe can create a merge commit when it prepares a
candidate in a detached worktree. The final fast-forward then brings that
merge commit into `main`. Keeping future landings linear makes the Factory's
delivery history easier to follow.

## What Changes

- Rebase verified feature commits in a detached worktree before checking
  and landing them on Neumann Factory's `main`.
- Apply the same linear-history check to Coordinator deliveries and requested
  Designer spec-only landings.
- Retain the exact verified or accepted source revision and the evidence for
  the candidate that lands.

## Capabilities

### Modified Capabilities

- `parallel-factory-runs` adds the linear landing rule for Neumann Factory.

## Impact

Update the operating guide, the workflow and the Factory's contributor
instructions. The policy applies to new commits on Neumann Factory's
`main`. Consumer projects follow their own conventions.
