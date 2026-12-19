## Source and landing

Use the full recorded source and integrated commit IDs. For a detached rebase,
the integration record relates the verified source to the checked commit on
the target. Preserve any source commits missing from that history in a verified
Git bundle in the run archive before removing the worktree.

## Ownership and order

Use the dedicated local branch recorded at setup. Confirm its checkout and
verified tip before removing the clean worktree. Check again for another
checkout, then condition deletion on the exact original object ID. A moved
branch survives. Report partial cleanup separately from delivery and preserve
the archive. Never sweep other branches or delete a branch for a spec-only
landing.
