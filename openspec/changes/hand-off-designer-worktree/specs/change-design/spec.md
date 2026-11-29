## ADDED Requirements

### Requirement: Draft specs in a dedicated worktree

For a Git target project, the Designer SHALL use a dedicated feature worktree
for spec writes by default. Before the first spec write, it SHALL create that
worktree from a recorded commit on the intended target branch or use the
worktree already dedicated to the design. When pausing a draft, the Designer
SHALL leave it available at its path. Before acceptance, the Designer SHALL
commit a draft checkpoint only when the user asks.

#### Scenario: First spec write while the primary checkout has other work

- **WHEN** the problem and a success example are clear and the Designer is
  ready to write specs
- **THEN** the Designer drafts in a feature worktree based on the intended
  target branch and leaves the primary checkout's work as it was

#### Scenario: The user postpones delivery

- **WHEN** the user asks to return to the draft later
- **THEN** the Designer reports the worktree and branch and leaves the draft
  available there
- **AND** if the user requested a Git checkpoint, the Designer commits the
  requested draft files and reports the commit

### Requirement: Record acceptance on the feature branch

At acceptance, the Designer SHALL commit the agreed spec files in the feature
worktree or identify a commit on that branch that already contains their
accepted versions. A spec-only merge to the shared target branch SHALL require
an explicit request from the user. The Designer SHALL use the project's
validation and shared-branch update safeguards for that merge.

#### Scenario: The user accepts the specs for delivery

- **WHEN** the user accepts newly written or edited specs and asks to start
  delivery
- **THEN** the Designer commits the agreed files on the feature branch, keeping
  unrelated changes out of the commit
- **AND** the shared target branch stays at its existing revision

#### Scenario: The user explicitly asks to merge the accepted specs

- **WHEN** the user asks the Designer to merge the accepted specs to the shared
  target branch ahead of delivery
- **THEN** the Designer validates and merges the spec-only change using the
  shared-branch update safeguards
- **AND** the Designer reports the landing revision and keeps the worktree
  available for the Coordinator

### Requirement: Take over the same worktree with the accepted inputs

The Designer SHALL hand off the existing worktree, target branch, feature
branch, base commit, bounded outcome, accepted project revision and exact
binding paths. The Coordinator SHALL verify the accepted contents against that
revision, take over edits in the same worktree, start the run there and own
delivery integration and cleanup.

#### Scenario: The Coordinator receives the Designer's worktree

- **WHEN** the user asks the Coordinator to take over an accepted design
- **THEN** the Coordinator starts the run in the Designer's worktree using the
  accepted project revision and exact binding paths from the handoff

#### Scenario: A binding file changes between acceptance and takeover

- **WHEN** a selected binding file is missing or its contents differ from the
  accepted project revision
- **THEN** the Coordinator identifies the affected path and resolves the
  discrepancy with the user before starting the run

## MODIFIED Requirements

### Requirement: Independent Coordinator entry
The factory SHALL support starting execution from a self-contained, accepted change in a fresh Coordinator chat. Design discussion history SHALL be optional.

For a Git target project, a Coordinator who starts directly from accepted
specs SHALL use the supplied dedicated feature worktree when one is available.
Otherwise, before starting the run, the Coordinator SHALL create a dedicated
feature worktree from a recorded committed revision of the intended target
branch that contains the accepted spec versions. The Coordinator SHALL start
the run in that worktree using the accepted project revision and exact binding
paths, preserving the primary checkout's branch and local work.

#### Scenario: The user asks the Designer to start implementation in a new chat
- **WHEN** the user accepts a change and requests implementation in a new Coordinator chat
- **THEN** on a host supporting peer-chat creation, the Designer opens that chat for the existing feature worktree with the bounded outcome, accepted project revision and binding paths
- **AND** the user follows execution directly with the Coordinator, which owns the run even after the Designer chat closes

#### Scenario: The user already has a spec

- **WHEN** a user brings an actionable, accepted change and its dedicated
  feature worktree directly to a fresh Coordinator
- **THEN** the Coordinator verifies the accepted inputs and starts the run in
  that checkout without a Designer session or interview transcript

#### Scenario: The user brings an accepted spec on the target branch

- **WHEN** a user brings an actionable, accepted change directly to a fresh
  Coordinator without a dedicated feature worktree
- **THEN** the Coordinator records a committed revision of the intended target
  branch containing the accepted spec versions, and creates a dedicated
  feature worktree at that base before starting the run
- **AND** the Coordinator starts the run in that checkout with the accepted
  project revision and exact binding paths, preserving the primary checkout's
  branch and local work

#### Scenario: An alternative appears during delivery
- **WHEN** the accepted change explicitly requires a dashboard and the Coordinator discovers a cheaper CLI alternative while the dashboard remains feasible at modest cost
- **THEN** the Coordinator delivers the dashboard and raises the CLI alternative at handoff
- **AND** if the user delegated the choice of interface, the Coordinator may select the CLI within the accepted criteria
