## MODIFIED Requirements

### Requirement: Independent Coordinator entry
The Factory SHALL support fresh Coordinator entry from a self-contained
accepted change without design history. On direct entry in a Git project, the
Coordinator SHALL reuse a supplied dedicated feature worktree. Otherwise it SHALL
create one before startup from a recorded commit on the intended target
branch suitable for delivery and containing accepted spec versions when applicable.
It SHALL start the run with a saved assignment that captures the accepted
agreement, preserving the primary checkout's branch and local work.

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
  spec paths and revision recorded in the original assignment, preserving the
  primary checkout's branch and local work

#### Scenario: An alternative appears during delivery
- **WHEN** the accepted change explicitly requires a dashboard and the Coordinator discovers a cheaper CLI alternative while the dashboard remains feasible at modest cost
- **THEN** the Coordinator delivers the dashboard and raises the CLI alternative at handoff
- **AND** if the user delegated the choice of interface, the Coordinator may select the CLI within the accepted criteria

#### Scenario: The user brings a self-contained assignment

- **WHEN** a user brings an actionable accepted assignment without separate project spec files
- **THEN** the Coordinator can start in a suitable dedicated checkout using that assignment as the original agreement

### Requirement: Take over the same worktree with the accepted inputs

The Designer SHALL hand off the existing worktree, target branch, feature
branch, base commit, bounded outcome, accepted project revision and exact
binding paths. The Coordinator SHALL verify the accepted contents against that
revision, take over edits in the same worktree, start the run there and own
delivery integration and cleanup.

#### Scenario: The Coordinator receives the Designer's worktree

- **WHEN** the user asks the Coordinator to take over an accepted design
- **THEN** the Coordinator starts the run in the Designer's worktree using the
  original assignment identifying the agreed project revision and paths from
  the handoff

#### Scenario: A binding file changes between acceptance and takeover

- **WHEN** a selected binding file is missing or its contents differ from the
  accepted project revision
- **THEN** the Coordinator identifies the affected path and resolves the
  discrepancy with the user before starting the run

### Requirement: Protect accepted work from later discussion

The interactive role SHALL keep compatible additions for a follow-up. It
SHALL promptly direct a hold or invalidating correction to the current
Coordinator. Only the Coordinator SHALL change the handed-off worktree or
operate its run. A revised agreement SHALL follow the existing rules for a
new original assignment, linked run and fresh evidence. A revised scope
requires its own recap and go.

#### Scenario: A later idea can wait

- **WHEN** a filename improvement is accepted during verification of the
  export contents and the current export can safely land alone
- **THEN** the improvement awaits its own recap and go, leaving the current
  agreement and verification intact

#### Scenario: A correction races with landing

- **WHEN** the user withdraws an agreed behaviour while the change is in flight
- **THEN** the interactive role requests a hold and checks acknowledgement
  and the target before claiming the landing has stopped
- **AND** the Coordinator pauses affected work if still possible or reports
  the actual landing so the correction can proceed as a new change
