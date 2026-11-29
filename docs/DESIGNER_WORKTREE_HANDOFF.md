# NF-5 Designer worktree handoff

## Actual Designer and Coordinator sessions

On 29 November 2026, the Designer started from `main` at
`b055a119e3b55e69e8729cfb00ec4684925351c4`. The Designer ran
`git worktree add` before generating the first OpenSpec draft, then wrote and
committed the accepted design in
`.worktrees/nf-5-designer-worktree-handoff` on
`codex/nf-5-designer-worktree-handoff`.

The Designer recorded acceptance in
`07a4f75230af4a5cf0b50f05b21c80ecce54d0f9`. On the user's instruction, the
Designer opened a fresh user-facing Coordinator chat and transferred ownership
of the same checkout. The Coordinator attached the registered worktree, verified
its branch and HEAD, and started run `nf-5-designer-worktree-handoff` there.
At startup, `main` still pointed to the starting commit.

The pinned Factory helper at `3b1701d904077ec75adf8fce581db9ddbc0755ff`
accepted the supplied project revision and these exact inputs under
`openspec/changes/hand-off-designer-worktree/`.

- Primary change `proposal.md`
- Binding design `design.md`
- Binding behaviour `specs/change-design/spec.md`

The first `resume` found the clean acceptance commit and reported no
mismatches. The Coordinator took over edits and run records. The two chat IDs
and the worktree and input records are in the run's
`artifacts/live-designer-coordinator-handoff.txt`. The desktop host exposed
the Coordinator's chat ID and Codex runtime. The installation's Codex
`gpt-6.2-sol` at `high` recommendation was a separate lookup. The running
Coordinator's model and effort were unobserved.

## Temporary Git fixture

A separate temporary repository exercised the cases that the live delivery
did not need. Drafting and the acceptance commit preserved the primary
checkout's tracked edits and untracked file. The feature branch held the
accepted commit while the target remained at its base.

For a simulated explicit request, the fixture validated a detached
candidate containing only the accepted spec files. The update acquired the
target lock and stopped at the cleanliness check. After the fixture owner set
aside its changes, the locked fast-forward landed only the specs
and left the feature checkout available at its previous tip. An earlier
unrelated commit on the feature branch stayed out of the target history.

The pinned helper refused both a modified and a missing binding file, named
the affected path, and created no run state for either refusal. With the
accepted bytes restored, the helper started successfully in the feature
worktree using the same accepted revision. The fixture script and command
output are in the delivery run's artifacts.
