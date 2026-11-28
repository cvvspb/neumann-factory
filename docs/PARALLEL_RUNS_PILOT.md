# Parallel Factory runs pilot

On 28 November 2026, two Neumann Factory changes ran in separate local
worktrees against `main`. Both used the stable Factory pin `3b1701d904077`.
The live pair consisted of the [revised parallel worktree workflow](../openspec/changes/archive/2026-11-28-parallelize-factory-runs/proposal.md)
and the outstanding canonical OpenSpec sync for the [previously delivered
Designer handoff](../openspec/changes/archive/2026-11-28-add-designer-handoff/proposal.md).
The Designer scope was limited to the two canonical specs and later OpenSpec
archival. The earlier behavior and existing canonical requirements were
preserved.

## Live sessions

The workflow run resumed in its original worktree. Reconciliation retained the
earlier accepted inputs and replaced the assignment with the design at
`4b72658f60e0`. The interruption preceded any tracked
Builder edits. Each Coordinator owned their own run, integration, evidence
archive, and removal. The two active run windows overlapped from
17:11:27 to 17:16:43 UTC, from the later Builder checkpoint
until the first run completed (317 seconds).

| Run | Coordinator | Fresh Builder | Fresh Verifier |
| --- | --- | --- | --- |
| `parallel-workflow-20261128` | `01a22317-7520-7c81-80c6-ac00d8f70e0f` | `/root/pilot_workflow_builder_revised` | `/root/pilot_workflow_verifier` |
| `designer-spec-sync-20261128` | `01a22319-d0c4-7260-887f-954253cafbeb` | `01a22324-1529-7b30-82cd-68459e9444e0` | `01a22327-66fd-7333-95d7-1299a8039d73` |

The workflow workers are identified by their native session names where an
independent session UUID was unavailable. Model identities were unavailable.

## Feature branch checks and verdicts

Both committed candidates passed the 52-test unit suite, strict OpenSpec
validation and the Git whitespace check. The check IDs below are in the order
Git, OpenSpec, unit. Both runs reached Factory `complete` with a fresh passing
Verifier report.

| Feature branch | Accepted revision | Verified commit | Captured check IDs | Verifier report |
| --- | --- | --- | --- | --- |
| `codex/parallelize-factory-runs` | `4b72658f60e0` | `e8c9d6791d46` | `check-df12d6d44754`, `check-d1de57177695`, `check-fc73919a996f` | `verifier-7183b21625f9` |
| `codex/add-designer-handoff` | `e528790fb064` | `044e6fe33789` | `check-5f0d51f503ee`, `check-93028d293150`, `check-94b52e3a974e` | `verifier-941aa8befafa` |

## Combined checks and target updates

Both Coordinators finished checking their first combined candidate on
`9d97625475e7` before either took the shared repository-local `main` lock.
The captured combined checks overlapped from 17:18:51 to
17:19:40 UTC. The Designer Coordinator also retained the earlier
passing check of the same candidate on that tip.
Each candidate passed unit tests, strict OpenSpec validation, the Git check
and an additional whitespace check over its full integration range. The second
Coordinator observed the moved tip under the lock, released it, rebuilt their
candidate and passed all four checks again before advancing `main`.

| Coordinator | Base | Checked candidate | Checks finished (UTC) | Locked update (UTC) | Outcome |
| --- | --- | --- | --- | --- | --- |
| Designer Coordinator | `9d97625475e7` | `c333e7bfd39f` | 17:19:50 | 17:20:19 | Landed |
| Workflow Coordinator | `9d97625475e7` | `ef81992a2275` | 17:19:40 | 17:20:19 | Stale after `c333e7bfd39f` landed |
| Workflow Coordinator | `c333e7bfd39f` | `ccce5981b5f6` | 17:21:24 | 17:21:34 | Landed |

## Evidence archives and worktree removal

After confirming each run had completed, the workers had stopped, its verified
change was on `main`, and the feature worktree was clean, each Coordinator copied
and compared the run archive and removed their worktree with plain
`git worktree remove`. Both directories and Git worktree registrations were
gone on audit. Archived check streams and original Verifier reports still
matched the recorded SHA-256 hashes.

The archives are under
`~/.local/share/neumann-factory/archive/neumann-factory/.agent/runs/`, one
directory per run ID. Each contains the verified branch commit, input snapshots,
raw captured outputs, report and combined-candidate attempts. The cleanup
receipts and integrated commits are retained in the respective archives.

## Fixture checks

Separate temporary Git fixtures exercised default and external placement,
ignored and isolated records, lock contention, stale-tip refusal and retry,
and evidence surviving plain removal. The workflow Builder also exercised the
documented shell blocks against dirty checkout and archive mismatch cases.
These runs used fixture repositories and are separate from the live sessions
above.
