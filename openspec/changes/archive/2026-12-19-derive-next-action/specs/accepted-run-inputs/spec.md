## MODIFIED Requirements

### Requirement: Generate run identity and the first action

The Factory SHALL generate and return a unique ID on every successful
`start`, save the required assignment and enter `building` directly.
The handoff SHALL direct the Coordinator to dispatch the Builder without
an initial checkpoint. The Factory SHALL remove the `ready` phase and
continue to reject `start --run` and `start --next`.

#### Scenario: Dispatch immediately

- **WHEN** the Coordinator starts a run with valid inputs and a nonempty assignment
- **THEN** the first assignment is on its first attempt with no repairs used and the Coordinator can dispatch the selected Builder immediately
- **AND** start itself neither launches a Builder nor records a Builder session

#### Scenario: Resume before the first dispatch

- **WHEN** the Coordinator starts a run and resumes it using the returned ID before dispatch
- **THEN** the handoff identifies the same run in building, includes the saved assignment and explains how to dispatch the Builder
- **AND** no Builder has been launched and the handoff needs no caller-supplied next action

#### Scenario: An interruption before dispatch

- **WHEN** the Coordinator returns after an interruption and the checkout or saved inputs have changed
- **THEN** the Coordinator checks the resume result and resolves any mismatches before dispatch
- **AND** an altered accepted agreement still prevents dispatch against the altered files

#### Scenario: Start again for the same change

- **WHEN** the Coordinator ends a run and starts another for the same change
- **THEN** the new run receives a different ID and both runs remain separately addressable

#### Scenario: Obsolete start options

- **WHEN** a caller supplies either `--run` or `--next` to `start`
- **THEN** the CLI refuses before creating a run

## ADDED Requirements

### Requirement: Derive the next action from current progress

The Factory SHALL reject `checkpoint --next` before mutation and derive
next-action guidance from the current run and evidence. The checkpoint
result, generated handoff and `resume` SHALL agree for the same state and
observations. Guidance SHALL neither execute a step nor change eligibility,
control flow or approval. Resume SHALL preserve the authoritative run record.

#### Scenario: Follow verification to completion

- **WHEN** the Coordinator integrates a Builder return and moves to verifying without supplying a next action
- **THEN** guidance points to the outstanding or failed required checks and then fresh verification when all latest required results qualify
- **AND** after a matching eligible passing review the guidance points to completion, never another Builder dispatch
- **AND** a failed, inconclusive, superseded or invalid review does not suggest that approval is complete

#### Scenario: Recover and finish

- **WHEN** a run has unfinished checks, input or candidate drift, blockers or an exhausted repair budget
- **THEN** guidance surfaces the applicable inspection or recovery step before ordinary delivery and respects existing recovery safeguards
- **AND** a repair or new assignment gives guidance for the current attempt and ignores superseded evidence
- **AND** completed and cancelled runs give terminal guidance without directing further delivery

#### Scenario: Reject the removed option

- **WHEN** the caller supplies `--next` to checkpoint, including alongside another valid change
- **THEN** the CLI refuses before changing run state or the handoff and does not expose a replacement override
