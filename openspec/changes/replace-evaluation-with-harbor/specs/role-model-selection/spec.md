## MODIFIED Requirements

### Requirement: Check the settings of an already-open Coordinator chat

An interactive Coordinator SHALL be able to start or resume a run in an
existing chat without a settings confirmation. The Factory SHALL retain
available runtime observations separately from the saved choices. Unknown
or differing Coordinator settings alone SHALL NOT block the run.

#### Scenario: An open chat uses a different Coordinator model

- **WHEN** an interactive Coordinator starts with a different model or unknown effort
- **THEN** the run can start without confirmation or a replacement chat
- **AND** reported observations are recorded and the chosen worker settings stay intact

#### Scenario: The Coordinator chat cannot observe its effort

- **WHEN** the chat reports its model and omits its reasoning effort
- **THEN** the recorded effort stays unknown and delivery can continue

#### Scenario: The user cannot confirm the open Coordinator's settings

- **WHEN** the user assigns the Coordinator role without any available settings
- **THEN** the Factory allows interactive startup without requesting confirmation

#### Scenario: An open chat cannot honour a saved Coordinator selection

- **WHEN** a returning Coordinator records a different model or effort
- **THEN** the difference alone does not prevent reporting, integration or completion with otherwise valid evidence
- **AND** a mismatch on a worker is shown and does not block that worker's result

#### Scenario: Compare controlled deliveries

- **WHEN** a model-matched evaluation observes a different Coordinator model or effort
- **THEN** the evaluation's result shows the observed model and effort beside the requested ones

### Requirement: Read user role defaults from the home directory

The Factory SHALL ship complete role defaults and read the optional
`~/.config/neumann-factory/role-defaults.json` for fresh role lookups and
new runs. No Git setting or additional path selection SHALL be required.
Once a run starts, it SHALL use its saved choices.

#### Scenario: No personal file

- **WHEN** the conventional file is absent and no higher layer supplies a role
- **THEN** the Factory uses its shipped defaults without creating files

#### Scenario: Share preferences across clones

- **WHEN** two Factory clones resolve the same user file with no higher-priority overrides
- **THEN** both apply the user's settings for the named roles, report the user source and inherit remaining fields from matching runtimes
- **AND** editing or removing the file affects fresh lookups and new runs without changing saved selections

#### Scenario: Invalid user file

- **WHEN** the file exists but cannot be read or validated
- **THEN** fresh resolution fails before launch with a diagnostic identifying the file

#### Scenario: Isolate automated checks and delivery evaluations

- **WHEN** personal preferences exist on the host
- **THEN** contributor tests and the bundled evaluation launcher use isolated settings for both lookup and startup
- **AND** evaluation still honours explicit caller choices

### Requirement: Resolve optional caller overrides at run start

The Factory SHALL accept an optional `start --overrides FILE` with the same
partial `roles` JSON and validation as `roles --overrides FILE`.
Startup SHALL resolve the delivery roles using the current defaults and
caller overrides, save the resulting values and sources, and require no
prior lookup or generated selection file. Subsequent operations SHALL use
the saved choices without rereading the caller file.

#### Scenario: Override a single field

- **WHEN** the Coordinator runs `start --overrides FILE` with only Builder effort set to medium
- **THEN** the saved Builder effort is medium with source caller and all other fields follow their applicable defaults
- **AND** editing or removing the file after startup leaves dispatch, repair and resume choices unchanged

#### Scenario: Open a Coordinator before startup

- **WHEN** a launcher such as the evaluation launcher resolves launch arguments with one-run overrides
- **THEN** it applies the launch settings and makes the same original overrides available to the Coordinator through startup
- **AND** the Coordinator passes those overrides directly to start, which uses the defaults effective at startup even if they changed since lookup

#### Scenario: Use defaults

- **WHEN** a Coordinator starts a run without overrides
- **THEN** startup resolves the current defaults with no input file or confirmation of the interactive chat settings

#### Scenario: Reject invalid role input

- **WHEN** a caller supplies an unreadable or invalid overrides file or a resolved selection as overrides
- **THEN** startup refuses before creating a run

### Requirement: Apply role settings before opening a session

The Factory SHALL open fresh sessions in the selected runtime with the
requested model and effort. The settings SHALL be available before opening
a Designer or Coordinator chat. For manual launch, identify the role and
settings in the opening instructions. An automated Coordinator launch SHALL
apply the caller’s settings and carry the caller’s overrides into the run.

#### Scenario: Open a Coordinator after design acceptance

- **WHEN** the user opens a fresh Coordinator from an accepted design handoff with an explicit Coordinator selection
- **THEN** the choice is applied at peer-chat launch or provided to the user for manual selection before the chat starts

#### Scenario: The evaluation driver launches a Coordinator

- **WHEN** an evaluation launcher supplies a Coordinator runtime, model and effort and explicit worker selections for an automated run
- **THEN** the launcher opens the Coordinator in the requested runtime and applies the requested model and effort through its launch controls
- **AND** the Coordinator saves the caller's choices when starting the run and dispatch uses those saved choices for workers unless the Coordinator names others

#### Scenario: Start a Designer directly

- **WHEN** the operator opens a Designer directly with an explicit role selection
- **THEN** the launch uses that choice, with manual selection instructions where the chat requires them

#### Scenario: A Codex Coordinator launches the shipped Claude Verifier

- **WHEN** the Codex Coordinator dispatches a Verifier saved with Claude Code
- **THEN** Factory starts the installed Claude Code CLI with the Verifier's saved settings and pinned opening
- **AND** the invocation captures a worker conversation identity distinct from the Coordinator

#### Scenario: Dispatch a worker with the saved runtime

- **WHEN** dispatch selects a worker with Codex or Claude Code settings
- **THEN** the Factory starts the corresponding installed CLI with that worker's requested model and effort and a pinned opening for the exact invocation
- **AND** it preserves available identity and terminal outcome without holding the Coordinator write lock for the lifetime of the worker
- **AND** it registers a validated return under the checkout lock for the originating run and attempt

#### Scenario: Reject a launch that contradicts the saved role

- **WHEN** the selected CLI is unavailable or cannot apply a requested launch setting
- **THEN** Factory reports the launch failure with the role and requested selection and retains available diagnostics
- **AND** dispatch starts neither a native Codex subagent nor a substitute runtime or model
