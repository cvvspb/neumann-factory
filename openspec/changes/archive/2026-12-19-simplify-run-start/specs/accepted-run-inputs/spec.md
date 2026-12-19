## ADDED Requirements

### Requirement: Generate run identity and the first action

The Factory SHALL generate and return a unique ID on every successful
`start` and SHALL record a next action to prepare Builder dispatch. It SHALL
reject `start --run` and `start --next`. Starting a run SHALL leave it in
the ready phase with its assignment available for resumption.

#### Scenario: Resume before the first dispatch

- **WHEN** the Coordinator starts a run and resumes it using the returned ID before dispatch
- **THEN** the handoff identifies the same run, includes the saved assignment and explains how to prepare Builder dispatch
- **AND** no Builder has been launched and the Coordinator can still set the next action at a checkpoint

#### Scenario: Start again for the same change

- **WHEN** the Coordinator ends a run and starts another for the same change
- **THEN** the new run receives a different ID and both runs remain separately addressable

#### Scenario: Obsolete start options

- **WHEN** a caller supplies either `--run` or `--next` to `start`
- **THEN** the CLI refuses before creating a run
