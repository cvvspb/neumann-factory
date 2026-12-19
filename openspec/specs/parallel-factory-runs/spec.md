# Parallel Factory runs

## Purpose

Define how separate accepted changes run concurrently in one local project
and how each Coordinator verifies, integrates and cleans up their change.

## Requirements

### Requirement: Run independent changes in separate Git worktrees

The Factory workflow SHALL support concurrent runs for separate accepted
changes in one project. Each run SHALL have its own Git worktree, feature
branch and checkout-local run records. The default worktree path SHALL be
`.worktrees/<change-slug>/` under the primary checkout and ignored by Git.
The workflow SHALL allow an explicitly selected external worktree path.

#### Scenario: Two runs start in the same project

- **WHEN** two Coordinators start accepted changes with different slugs
- **THEN** each run can build, verify and resume on its own branch and at its
  own checkout path while the other is active
- **AND** each run's commits, run state and check evidence are independent

### Requirement: Each feature Coordinator owns integration and cleanup

Each feature Coordinator SHALL integrate its own verified change and clean
up its own worktree and dedicated local feature branch. Only the delivery
Coordinator SHALL remove that branch, after preserving the evidence and
successfully removing the worktree. The workflow SHALL serialize
updates to the shared target branch. A Coordinator SHALL advance it only to
a combined commit with passing required checks based on the current target tip.

#### Scenario: Two Coordinators prepare to update the same branch

- **WHEN** two Coordinators check separate integration candidates against
  the same target tip and one advances the branch
- **THEN** the other Coordinator leaves that update in place, combines its
  change with the new tip and reruns the required checks before advancing it

#### Scenario: Combining a change causes a conflict

- **WHEN** a Coordinator's change conflicts with the current target branch
- **THEN** that Coordinator owns the resolution and reruns the required
  checks on the resolved candidate before advancing the branch
- **AND** if the resolution would change either accepted feature's behavior,
  the Coordinator leaves the branch untouched and asks the user to decide

#### Scenario: A change is integrated successfully

- **WHEN** the target contains the recorded landing of the verified change,
  the run is complete, workers and checks have stopped and the clean worktree
  is still on its dedicated branch at the verified tip
- **THEN** the Coordinator records the source and integrated commits, confirms
  the external run archive and removes the worktree using Git
- **AND** the Coordinator deletes only that local branch if it is still at
  the verified tip and unused by any worktree

#### Scenario: The landing rewrites the verified commits

- **WHEN** the verified tip is absent from the integrated commit's history
- **THEN** the Coordinator confirms the recorded correspondence between the
  verified source and the checked landing and preserves the original commits
  in the archive before removing the worktree and branch

#### Scenario: Integration or cleanup is blocked

- **WHEN** a conflict remains unresolved, a required check fails, the branch
  or tip differs, a prerequisite is missing, the archive cannot be confirmed
  or Git refuses worktree removal
- **THEN** the Coordinator retains the worktree and branch and reports the blocker

#### Scenario: Branch cleanup is blocked after removing the worktree

- **WHEN** the branch moves, another checkout uses it or Git refuses deletion
- **THEN** the Coordinator leaves the branch and the successful landing intact,
  retains the archive and reports incomplete cleanup

#### Scenario: The Designer lands only the accepted specs

- **WHEN** a Designer lands specs before delivery
- **THEN** the feature branch and worktree remain available for the Coordinator

### Requirement: Demonstrate parallel delivery on the Factory itself

The Factory SHALL document a pilot using two independent accepted changes
to Neumann Factory and real Coordinator, Builder and Verifier sessions.

#### Scenario: Both pilot changes are delivered

- **WHEN** the two pilot runs overlap and complete on their respective branches
- **THEN** the pilot record identifies the overlapping runs, their verified
  branch commits and evidence, and the Coordinator responsible for each
- **AND** it records the integrated commits, the required check results and
  the cleanup outcome for both worktrees

### Requirement: Land linearly on Neumann Factory main

A Coordinator delivery, a requested Designer spec-only landing or a manual
landing on Neumann Factory's `main` SHALL advance the branch only by
fast-forwarding to the exact checked candidate. The candidate SHALL descend
from the recorded target tip and introduce zero merge commits. Before the
update, the landing procedure SHALL confirm under the shared branch lock that
the target is still at the recorded tip.

#### Scenario: The verified feature and main have diverged

- **WHEN** the Coordinator prepares a verified linear feature for landing
- **THEN** the Coordinator rebases the feature commits onto the recorded
  target tip in a detached worktree and checks the resulting committed candidate
- **AND** the original feature branch remains at the verified source revision
  through landing and evidence preservation
- **AND** the Coordinator records the source and landed revisions

#### Scenario: The source has a merge absent from main

- **WHEN** a Coordinator delivery would replay a feature range containing a
  merge commit that is absent from the target
- **THEN** the Coordinator reports the blocker and retains the feature
  worktree and source revision for resolution

#### Scenario: The Designer is asked to land specs from a mixed feature branch

- **WHEN** the user explicitly requests a spec-only landing and the feature
  history outside the target includes other work or merge commits
- **THEN** the Designer prepares a candidate limited to the agreed spec changes
  on the recorded target tip and checks it before using the same landing procedure
- **AND** the landed spec files match the exact accepted versions

#### Scenario: A checked candidate contains a new merge commit

- **WHEN** the candidate introduces a merge commit beyond the recorded target tip
- **THEN** the landing procedure rejects it and leaves the target at its current
  revision
- **AND** merge commits already reachable from the recorded target tip do not
  prevent a linear candidate from landing

### Requirement: Check only the diff and links for a README-only landing

For Neumann Factory's local main, a clean linear candidate whose incoming
changes consist solely of edits to the root `README.md` SHALL require only
a Git diff check and a local README link check for landing. The procedure
SHALL record the selection against the current tip and candidate and keep
the shared update safeguards. Run verification and consumer project checks
SHALL remain unchanged.

#### Scenario: Land a README edit

- **WHEN** the incoming history and nonempty diff from the recorded tip change only the root README text
- **THEN** the landing checks the diff and committed README links without running unit tests, installing dependencies or invoking OpenSpec
- **AND** only the exact passing candidate can advance the branch under the existing lock

#### Scenario: Reject broken references or whitespace

- **WHEN** a local target or Markdown heading is missing or the incoming diff fails the Git whitespace check
- **THEN** the check identifies the problem and blocks landing even if the ordinary suite would pass

#### Scenario: Preserve normal scope

- **WHEN** a candidate edits a nested README, another file, or includes a non-README change earlier in its incoming history
- **THEN** the full required checks still apply even when the last commit only edits the root README

#### Scenario: Rebuild on a new tip

- **WHEN** the target moves after check selection
- **THEN** the previous result cannot authorize landing and the procedure reselects and reruns checks against the new tip
