## ADDED Requirements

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
