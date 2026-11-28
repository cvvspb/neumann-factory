## ADDED Requirements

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

### Requirement: One Coordinator owns integration and cleanup

The workflow SHALL name one of the participating Coordinators as the
integration owner for the shared target branch before the runs start.
That Coordinator SHALL integrate one verified change at a time and require
passing checks on the combined commit before advancing the target branch.

#### Scenario: A change is integrated successfully

- **WHEN** the target branch contains the verified change, the run is
  complete, its workers have stopped and its worktree is clean
- **THEN** the integration Coordinator records the integrated commit,
  preserves the run record outside the worktree and removes the worktree
  using Git

#### Scenario: Integration or cleanup is blocked

- **WHEN** integration conflicts, a required check fails, a cleanup
  prerequisite is missing or Git refuses removal
- **THEN** the integration Coordinator retains the affected worktree and
  reports the blocker

### Requirement: Demonstrate parallel delivery on the Factory itself

The Factory SHALL document a pilot using two independent accepted changes
to Neumann Factory and real Coordinator, Builder and Verifier sessions.

#### Scenario: Both pilot changes are delivered

- **WHEN** the two pilot runs overlap and complete on their respective branches
- **THEN** the pilot record identifies the overlapping runs, their verified
  branch commits and evidence, and the designated integration Coordinator
- **AND** it records the integrated commits, the required check results and
  the cleanup outcome for both worktrees
