# architectural-review Specification

## Purpose
Help engineers decide which module or interface is worth refactoring and
how to test whether the change reduces the work of maintaining the system.
Keep the review advisory and independent of delivery.

## Requirements

### Requirement: Open an independent architectural review

Architect SHALL start directly in a target repository without a project
attachment, design interview, accepted spec or run. It SHALL read the shared
`architectural-investigation` and its own `module-review` base skills at the
selected Factory revision. Only Architect SHALL start with `module-review`.
Review SHALL leave the target and Factory run state unchanged.

#### Scenario: Request a broad review

- **WHEN** the engineer asks where to start refactoring an unfamiliar repository
- **THEN** Architect investigates before presenting a short prioritised assessment, stating the scope and any material gaps
- **AND** it creates no report, proposal, glossary entry or run

### Requirement: Diagnose interface costs from evidence

Architect SHALL show a module's responsibility, what its callers must know
and which decisions it hides or leaks. It SHALL relate findings to concrete
usage, failure cases and the cost and likelihood of change. It SHALL distinguish
observations from predictions and weigh evidence for keeping the design.

#### Scenario: One decision appears twice

- **WHEN** a batch records a concurrency limit and independently chooses the number of workers
- **THEN** Architect identifies both decision sites and explains how a policy change could cause a mismatch
- **AND** it distinguishes a possible mismatch from an observed one

#### Scenario: A large module already hides the decision

- **WHEN** the implementation is long but a likely change remains local behind a stable interface
- **THEN** Architect can recommend leaving the module intact and explains what would justify revisiting it

### Requirement: Guide a selected refactoring

For a selected problem that warrants redesign, Architect SHALL compare two
materially different interface choices and the existing design against the
same change. It SHALL recommend a bounded first step, identify behaviour to
preserve, separate any intentional behaviour change and propose a test of
whether the next change gets easier. Recommendations SHALL remain advisory.

#### Scenario: Compare ways to prepare a worker dispatch

- **WHEN** the engineer asks how to stop a launcher depending on snapshot storage
- **THEN** Architect shows what the caller would know under each option, costs and risks, and which module would own validation
- **AND** it identifies a failure that must still be rejected and a follow-up change that would test the boundary
- **AND** the engineer can pass the reasoning to Designer without treating it as accepted work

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
