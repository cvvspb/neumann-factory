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

- **WHEN** the Coordinator invokes `neumann-factory --project PROJECT dispatch --role verifier`
- **THEN** the Factory launches the pinned Claude Code Verifier with the saved model and effort from the run
- **AND** it captures the session identity and outcome without holding the Coordinator write lock or modifying run state
- **AND** the Coordinator can import the finished invocation with `checkpoint --session-capture` for the current assignment and attempt

#### Scenario: Reject a launch that contradicts the saved role

- **WHEN** the selected role belongs to Codex
- **THEN** `dispatch` refuses before starting Claude or creating a capture
- **AND** the run remains unchanged

### Requirement: Launch only named Factory roles

A fresh `dispatch` SHALL select a named delivery role and use its saved model
and effort when configured. It SHALL obtain available Coordinator context
automatically at dispatch, preserve worker identity and enforce observed
settings. It SHALL reject `--role worker`, `--model`, `--effort` and
`--coordinator-chat-id`.

#### Scenario: Select a default or explicit role

- **WHEN** the Coordinator omits the role during building or verifying
- **THEN** the Factory selects Builder or Verifier respectively and applies the saved runtime checks
- **AND** the Coordinator can explicitly select a named Factory role such as Observer

#### Scenario: No default role applies

- **WHEN** the Coordinator requests a fresh dispatch while blocked without a role
- **THEN** the helper asks for a named Factory role and refuses before creating a capture or starting Claude

#### Scenario: Remove redundant inputs

- **WHEN** a caller requests a generic worker or supplies a removed dispatch flag even with a matching value
- **THEN** the helper rejects the invocation without dispatch or capture

#### Scenario: Use the current dispatch context

- **WHEN** a different Coordinator thread dispatches a worker after resumption
- **THEN** the dispatch uses the current unambiguous thread and available turn for correlation
- **AND** a missing thread does not block a valid launch or cause an earlier thread to be attributed to it

## ADDED Requirements

### Requirement: Choose access from the resolved role

The Factory SHALL use built-in role defaults when preparing a fresh dispatch.
The CLI SHALL reject the former `launch` command and the Factory options
`--tools` and `--allowed-tools`. It SHALL provide no new permission settings
or caller overrides. It SHALL use the runtime's permission controls and
respect tighter host restrictions. Role instructions SHALL distinguish
permitted duties from restrictions the runtime can enforce.

#### Scenario: Verify or observe without manual permissions

- **WHEN** the Coordinator invokes `neumann-factory dispatch` in verifying with the shipped Verifier or explicitly dispatches a Claude Code Observer
- **THEN** the selected role can read and search the project, inspect relevant changes, accepted inputs, pinned instructions and captured evidence
- **AND** the Factory grants read-only access with no general-purpose writable shell, edits to the candidate or run state, or automatic grants to unrelated files
- **AND** additional authoritative checks remain the Coordinator's responsibility

#### Scenario: Implement and diagnose in the workspace

- **WHEN** a Claude Code Builder is selected by phase or explicit role
- **THEN** the Builder receives workspace development access to read, search, edit, create files and run local builds, tests and diagnostics within runtime restrictions
- **AND** diagnostic results remain worker claims and the Coordinator owns integration and recorded checks

#### Scenario: Support design and coordination

- **WHEN** the Factory dispatches a Designer or Coordinator in Claude Code
- **THEN** Designer receives workspace access for specifications, validation and the agreed local Git workflow
- **AND** Coordinator receives access for the Factory lifecycle, delegated work, checks and authorised local integration
- **AND** no role gets blanket approval to bypass host restrictions, publish to a remote or deploy

#### Scenario: Use native sessions

- **WHEN** a role is opened through the native host
- **THEN** guidance describes equivalent access for that role and keeps Explorer and Architect read-only by default and outside run dispatch
- **AND** the Factory does not claim to enforce permissions for a session it does not control

#### Scenario: Reject obsolete interfaces and preserve tracing

- **WHEN** a caller uses the former subcommand or either removed tool option
- **THEN** the helper refuses before starting a worker, creating a capture or publishing a trace
- **AND** valid `dispatch` trace retries use the existing saved capture without creating a worker or applying fresh permissions
