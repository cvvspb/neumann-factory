## MODIFIED Requirements

### Requirement: Select the active run in the checkout

The Factory SHALL use the selected checkout's sole active run for fresh
`dispatch`, `checkpoint`, `check`, `complete` and unqualified `resume`. The first
four commands SHALL reject `--run`. The Factory SHALL retain generated run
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

- **WHEN** the caller requests publication or nesting by Claude session ID after cancellation, completion or replacement
- **THEN** the helper locates the unique matching capture in the selected checkout, validates its original run and worker identity and retries only that trace
- **AND** missing or ambiguous matches are refused without dispatch or publication
