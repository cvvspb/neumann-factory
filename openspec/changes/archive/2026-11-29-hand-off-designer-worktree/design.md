## Draft location and ownership

Start the interview in the target project. When the problem and one success
example are clear, create the feature worktree before the first spec write.
Use the intended target branch's recorded committed tip as the base and the
project's usual worktree location. Reuse a worktree already dedicated to this
design. A conversation that ends without a draft needs no worktree.

If the user pauses the work, leave the checkout available and report its path
and branch. Before acceptance, the Designer can commit a draft checkpoint at
the user's request.

## Acceptance and optional merge

When the user accepts the specs, the Designer commits the agreed files on
the feature branch. If a commit on that branch already contains the accepted
versions, use it as the accepted project revision. Preserve unrelated
working-tree changes and keep them out of the commit. Include agreed delivery
files as appropriate and leave the task checklist outside the binding inputs.

Merge the accepted specs to the shared target branch (`main` in Neumann
Factory) only at the user's explicit request. Confirm the change against the
current target tip is limited to the agreed spec files. Use the project's
validation and the shared branch locking and tip-check procedure. Report the
landing revision and keep the feature worktree available for delivery.
If landing is blocked, report the blocker and retain the accepted commit and
worktree.

## Handoff and run startup

Give the Coordinator the absolute worktree path, feature branch, target branch,
base commit, bounded outcome, accepted project revision, primary change and
exact additional binding paths. Include delivery guidance and the spec landing
revision when applicable. The Designer stops editing at handoff. Open the
Coordinator in the existing checkout when the host supports this. The manual
opening identifies that same checkout.

The Coordinator checks the selected files against the accepted project revision
through the existing `start` interface. Resolve a missing or mismatched
binding file before run startup. The Coordinator takes over edits and follows
the existing landing and cleanup procedure after successful delivery.

## Direct Coordinator entry

A Coordinator can start with an actionable accepted spec and exact accepted
paths without a Designer session. Reuse an existing dedicated feature worktree
when one is supplied. Otherwise, record a base commit on the intended target
branch that contains the accepted versions of those files, and use the
project's existing worktree recipe to create a dedicated feature worktree
before running `start`. The target tip can serve as the base when it contains
the accepted versions. Preserve the primary checkout's branch and local work.

Run `start` from the supplied or newly created feature worktree with the
accepted project revision and exact binding paths. The accepted revision
identifies the agreement and can be earlier than the worktree's base. Resolve
discrepancies before startup if no suitable target revision or matching
checkout is available.
