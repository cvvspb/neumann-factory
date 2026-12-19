## MODIFIED Requirements

### Requirement: Select the active run in the checkout

The Factory SHALL use the selected checkout's sole active run for
`dispatch`, `checkpoint`, `integrate`, `repair`, `cancel`, `check`, `complete` and
unqualified `resume`. Only `resume` among these SHALL accept `--run`. The Factory SHALL retain generated run
IDs, checkout ownership checks, evidence identity and explicit lookups via
`resume --run ID` and `role-settings --run ID`.

#### Scenario: Work in a linked worktree

- **WHEN** two worktrees each have an active run and older completed or cancelled runs
- **THEN** a delivery command targets only the active run in the selected worktree, including when it is blocked
- **AND** explicit resume can still inspect a terminal run without selecting it for delivery

#### Scenario: No safe selection

- **WHEN** an active run is required but no active run exists, the choice is ambiguous or an unsafe or incomplete record prevents reliable selection
- **THEN** the helper refuses with a diagnostic before dispatch or mutation and never guesses from recency
- **AND** a fresh dispatch uses the selected snapshot without holding the Coordinator write lock for the worker's lifetime

#### Scenario: A Coordinator returns after replacement

- **WHEN** a delayed command targets the active run from a known different Coordinator thread or independently identifiable session
- **THEN** the Factory prevents unintended dispatch or mutation and explains how to inspect the handoff and explicitly record a takeover
- **AND** a returning Coordinator can inspect with resume and register via the existing Coordinator checkpoint before continuing
- **AND** missing runtime identity alone does not prevent delivery

#### Scenario: Retry a saved trace

- **WHEN** the caller tries to use a saved Claude session ID for a manual publication or nesting retry
- **THEN** dispatch refuses the removed operation even if the original run has ended and a different run is active
- **AND** automatic integration work remains tied to the original capture independently of active-run selection

## ADDED Requirements

### Requirement: Use explicit commands for lifecycle decisions

The Coordinator SHALL be able to integrate, repair and cancel with separate
commands. Each SHALL operate under the existing checkout lock and Coordinator
identity rules, record meaningful history with optional `--reason`, derive
current guidance and retain the applicable tracing and evidence safeguards.
The Factory SHALL reject `checkpoint --phase` and `checkpoint --repair`
before mutation and SHALL offer no compatibility aliases.

#### Scenario: Integrate and verify the current implementation

- **WHEN** the Coordinator reviews and commits work in building and runs `integrate --report builder.md`
- **THEN** the Factory validates the candidate against the accepted inputs, adopts the clean committed checkout and records the supplied report as a Builder claim without requiring a role or phase
- **AND** the Coordinator can include the relevant native session observations or finished Builder capture while preserving producer and attempt validation
- **AND** the run enters verifying with superseded checks and approval invalidated and guidance to collect required evidence, all without a separate reconciliation of ordinary implementation changes

#### Scenario: Verify a previously integrated candidate

- **WHEN** the reviewed clean candidate already exists at the recorded commit or the Builder's report was recorded separately
- **THEN** `integrate` can start verification without a new commit or duplicate report
- **AND** merely recording a Builder return, changing HEAD or reconciling progress never declares an implementation ready

#### Scenario: Integration cannot proceed

- **WHEN** the candidate is dirty, the accepted revision no longer matches, a required safeguard fails or supplied Builder evidence is invalid
- **THEN** integration cannot advance to verifying or silently replace the agreement, skip blockers or grant acceptance
- **AND** an invalid return cannot partially adopt a new candidate while failed sessions retain the existing accountability guarantees

#### Scenario: Repair the same assignment

- **WHEN** the Coordinator runs `repair` after verification or an eligible blocked result
- **THEN** the Factory returns to building, advances the current attempt once, consumes the existing repair budget and invalidates preceding evidence
- **AND** ineligible attempts are refused and exhausted limits retain the existing blocker and recovery guidance

#### Scenario: Cancel active work

- **WHEN** the Coordinator runs `cancel` during an active run, including while blocked
- **THEN** the run ends as cancelled without requiring successful verification or adopting unrelated changes and preserves its records for inspection
- **AND** unfinished checks still require explicit `cancel --ack-stopped` after confirming their processes and descendants have stopped

#### Scenario: Continue checkpointing progress

- **WHEN** the Coordinator checkpoints progress, changes blockers, reconciles inputs or records a session or report
- **THEN** the existing operations and validation remain available without any generic phase setter
- **AND** only successful `complete` can grant completion after all required evidence passes
