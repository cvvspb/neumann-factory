## MODIFIED Requirements

### Requirement: Take over the same worktree with the accepted inputs

The Designer SHALL hand off the existing worktree, target branch, feature
branch, base commit, bounded outcome, accepted project revision and exact
binding paths. The Coordinator SHALL verify the accepted contents against that
revision, take over the same worktree, start the run there and own delivery
integration and cleanup. The Builder SHALL make the changes to the project.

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
