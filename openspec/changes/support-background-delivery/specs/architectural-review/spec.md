## ADDED Requirements

### Requirement: Hand off an agreed refactoring during review

With the user's request for background delivery, Architect SHALL be able to
pass a settled refactoring to a fresh Coordinator and continue reviewing
the next question. Architect SHALL remain read-only. The Coordinator SHALL
record the agreed change in the project's usual requirements location in a
dedicated worktree and identify the accepted revision and exact binding
paths before starting a run. Project acceptance rules still apply.

#### Scenario: Settle an interface while continuing a review

- **WHEN** the engineer settles how callers recover the same information
  after removing a lookup option, sees the recap and says “go” while
  asking about an independent topic
- **THEN** Architect sends one bounded handoff with the example, behaviour
  to preserve, intentional changes, exclusions and checks
- **AND** the Coordinator records those decisions before delivery while
  Architect continues the review without editing the checkout

#### Scenario: A recommendation leaves a product decision open

- **WHEN** the engineer likes an option but the replacement behaviour
  remains undecided
- **THEN** Architect continues the discussion or brings the issue to
  Designer without launching implementation
- **AND** if a missing decision becomes apparent during recording, the
  Coordinator returns it to the conversation before starting affected work
