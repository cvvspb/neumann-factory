## MODIFIED Requirements

### Requirement: Apply settings before a fresh session starts

The Factory SHALL open fresh sessions in the selected runtime with the
requested model and effort. The settings SHALL be available before opening
a Designer or Coordinator chat. For manual launch, identify the role and
settings in the opening instructions. An automated Coordinator launch SHALL
apply the caller’s settings and carry the caller’s overrides into the run.

#### Scenario: Open a Coordinator after design acceptance

- **WHEN** the user opens a fresh Coordinator from an accepted design handoff with an explicit Coordinator selection
- **THEN** the choice is applied at peer-chat launch or provided to the user for manual selection before the chat starts

#### Scenario: The evaluation driver launches a Coordinator

- **WHEN** an evaluation driver supplies a Coordinator runtime, model and effort and explicit worker selections for an automated run
- **THEN** the driver opens the Coordinator in the requested runtime and applies the requested model and effort through its launch controls
- **AND** the Coordinator saves the caller's choices when starting the run and uses the saved selections for its worker launches

#### Scenario: Start a Designer directly or dispatch the advisory Observer

- **WHEN** the operator opens a Designer directly or dispatches an advisory Observer with an explicit role selection
- **THEN** the launch uses that role's choice, with manual selection instructions where required for the Designer chat

#### Scenario: A Codex Coordinator launches the shipped Claude Verifier

- **WHEN** the Coordinator invokes `neumann-factory --project PROJECT launch --run RUN --role verifier`
- **THEN** the Factory launches the pinned Claude Code Verifier with the saved model and effort from the run
- **AND** it captures the session identity and outcome without holding the Coordinator write lock or modifying run state
- **AND** the Coordinator can import the finished invocation with `checkpoint --session-capture` for the current assignment and attempt

#### Scenario: Reject a launch that contradicts the saved role

- **WHEN** the selected role belongs to Codex
- **THEN** `launch` refuses before starting Claude or creating a capture
- **AND** the run remains unchanged

## ADDED Requirements

### Requirement: Launch only named Factory roles

A fresh `launch` SHALL select a named delivery role and use its saved model
and effort when configured. It SHALL obtain available Coordinator context
automatically at dispatch, preserve worker identity and enforce observed
settings. It SHALL reject `--role worker`, `--model`, `--effort` and
`--coordinator-chat-id`.

#### Scenario: Select a default or explicit role

- **WHEN** the Coordinator omits the role during building or verifying
- **THEN** the Factory selects Builder or Verifier respectively and applies the saved runtime checks
- **AND** the Coordinator can explicitly select a named Factory role such as Observer

#### Scenario: No default role applies

- **WHEN** the Coordinator requests a fresh launch while blocked without a role
- **THEN** the helper asks for a named Factory role and refuses before creating a capture or starting Claude

#### Scenario: Remove redundant inputs

- **WHEN** a caller requests a generic worker or supplies a removed launch flag even with a matching value
- **THEN** the helper rejects the invocation without dispatch or capture

#### Scenario: Use the current dispatch context

- **WHEN** a different Coordinator thread dispatches a worker after resumption
- **THEN** the dispatch uses the current unambiguous thread and available turn for correlation
- **AND** a missing thread does not block a valid launch or cause an earlier thread to be attributed to it
