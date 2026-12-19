## Why

Removing a worktree leaves its local branch behind. After a detached rebase,
even a successfully delivered branch can appear unmerged. This makes it hard
to tell which changes still need attention.

## What Changes

- Finish Coordinator delivery by deleting the dedicated local feature branch
  after confirming the landing, archiving the evidence and removing its worktree.
- Preserve the verified source across rebases. Keep any branch whose ownership,
  tip or landing is uncertain, and report what remains.

## Capabilities

### Modified Capabilities

- `parallel-factory-runs` covers the lifetime of the feature branch through
  delivery and cleanup.

## Impact

Update the Coordinator instructions, change workflow and Git recipe. Designer
handoffs keep their branch and worktree. Remote branches, unrelated checkouts,
the helper CLI and the landing protocol remain unchanged.
