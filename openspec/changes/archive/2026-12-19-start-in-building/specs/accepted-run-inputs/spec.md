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
- **AND** no Builder has been launched and the Coordinator can still set the next action at a checkpoint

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
