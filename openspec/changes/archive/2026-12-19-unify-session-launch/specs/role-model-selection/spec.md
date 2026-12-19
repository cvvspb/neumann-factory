## MODIFIED Requirements

### Requirement: Apply settings before a fresh session starts

The Factory SHALL open fresh sessions in the selected runtime with the
requested model and effort. The settings SHALL be available before opening
a Designer or Coordinator chat. For manual launch, identify the role and
settings in the opening instructions. An automated Coordinator launch SHALL
apply the caller's settings and carry the caller's overrides into the run.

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
- **THEN** the Factory launches the pinned Claude Code Verifier with the saved model and effort without requiring either flag
- **AND** it captures the session identity and outcome without holding the Coordinator write lock or modifying run state
- **AND** the Coordinator can import the finished invocation with `checkpoint --session-capture` for the current assignment and attempt

#### Scenario: Reject a launch that contradicts the saved role

- **WHEN** the selected role belongs to Codex or an explicit model or effort conflicts with its saved Claude Code settings
- **THEN** `launch` refuses before starting Claude or creating a capture
- **AND** the run remains unchanged
