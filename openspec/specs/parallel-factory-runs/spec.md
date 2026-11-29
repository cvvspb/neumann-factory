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
up its own worktree. The workflow SHALL serialize updates to the shared
target branch. A Coordinator SHALL advance it only to a combined commit
with passing required checks based on the current target tip.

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

- **WHEN** the target branch contains the verified change, the run is
  complete, its workers have stopped and its worktree is clean
- **THEN** that feature's Coordinator records the integrated commit,
  preserves the run record outside the worktree and removes the worktree
  using Git

#### Scenario: Integration or cleanup is blocked

- **WHEN** a conflict remains unresolved, a required check fails, a cleanup
  prerequisite is missing or Git refuses removal
- **THEN** that feature's Coordinator retains the affected worktree and
  reports the blocker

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
- **AND** the original feature branch and source revision remain available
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
