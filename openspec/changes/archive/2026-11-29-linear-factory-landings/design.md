## Candidate preparation

Record the feature worktree's base, the exact verified feature tip and the
current target tip. Confirm the base is an ancestor of both tips and check the
feature commits absent from the target for merge commits. A rebase can omit
changes made in such a merge, so stop Coordinator preparation when those
commits include one. Rebase the feature onto the target tip from a separate
detached worktree with ref updates disabled. Inspect the resulting scope and
run the required checks on the clean committed candidate. If a conflict
resolution changes the verified feature result, obtain fresh feature evidence
and a verdict under the existing conflict rules.

For an explicitly requested Designer landing, use this preparation when every
commit to be replayed is linear and limited to the agreed spec paths. Otherwise
apply the accepted, path-limited spec diff on the detached target tip and
commit it there. Compare the candidate to the accepted spec versions and
confirm its changes and introduced history are confined to the requested paths.
Keep the accepted commit and original worktree for the Coordinator.

## Shared branch update

Use the existing short per-branch lock. Before the fast-forward, confirm the
candidate descends from the recorded target tip and inspect only the range of
commits it would introduce for merges. A merge already in the target's history
is outside that range. Recheck the target tip under the lock. If it moved,
release the lock, rebuild on the new tip and rerun the checks. Land the exact
checked candidate and retain its relationship to the source revision in the
delivery evidence or Designer handoff.
