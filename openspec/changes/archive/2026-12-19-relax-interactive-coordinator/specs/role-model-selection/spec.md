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
- **THEN** the difference alone does not prevent checkpoints, checks or completion with otherwise valid evidence
- **AND** a mismatch on a worker still blocks that worker's result

#### Scenario: Compare controlled deliveries

- **WHEN** a model-matched evaluation observes a different Coordinator model or effort
- **THEN** the evaluation driver still reports the mismatch and rejects that comparison

### Requirement: Preserve selections across a bounded run

The Coordinator SHALL save the resolved run settings and their sources.
Fresh launches for the same run SHALL use the saved runtime, model ID and
effort. Observations from an existing interactive Coordinator chat do not
change the saved launch choices. Changing one of these selections SHALL require a new run.

#### Scenario: Defaults change before a repair

- **WHEN** a fresh Coordinator resumes a run and launches a Builder repair after the project or installation defaults have changed and any required reconciliation has completed
- **THEN** both launches use their respective saved run selections
- **AND** a subsequent new run resolves its choices using the current defaults

### Requirement: Make launch failures and observations visible

The Factory SHALL record requested and observed settings separately. Missing
observations stay unknown. A runtime-reported mismatch for a worker SHALL block
that worker's result. If a launch cannot apply a setting, report the role, setting
and failure. Before a Designer chat opens, include its requested settings
in the launch instructions and use host evidence for observations.

#### Scenario: The runtime rejects an explicit Builder choice

- **WHEN** the runtime refuses the Builder model or reasoning effort requested for a dispatch
- **THEN** the launch record identifies the rejected selection and no substitute session starts automatically

#### Scenario: A saved model becomes unavailable before a repair

- **WHEN** the runtime refuses a saved Builder model on a repair attempt and the operator chooses a different model
- **THEN** the Coordinator accounts for any surviving workers and cancels the old run, preserving its settings and evidence
- **AND** the new run uses the replacement model and records the old run ID and reason for replacement in its start reason
- **AND** the replacement uses the existing per-run repair rules, including the user scope decision if the old run's budget was exhausted

#### Scenario: The runtime reports the selected settings

- **WHEN** the runtime reports the saved model and effort for a fresh role session
- **THEN** the run records those observations separately from the launch request

#### Scenario: The runtime reports a different model or effort

- **WHEN** the Verifier is launched with `claude-opus-5-5` at `high` and runtime evidence identifies a different model or effort
- **THEN** the session record shows the requested and observed values and the Verifier result is blocked

#### Scenario: The runtime omits the effective effort

- **WHEN** the runtime reports a model identity but no effort for a session with explicit settings
- **THEN** the session record includes the selected runtime, requested model and effort, reported model and unknown observed effort

### Requirement: Resolve Architect independently of delivery

The Factory SHALL support `role-settings --role architect` with its own
settings, existing precedence, validation, revision selection and launch
arguments. Only an explicit direct lookup SHALL select Architect. Delivery
preflight, snapshots, worker dispatch, checkpoints, resume and evaluation
SHALL retain their existing role sets.

#### Scenario: Review an unattached project

- **WHEN** a caller resolves Architect without a project attachment
- **THEN** only Architect's settings, sources and arguments are returned alongside the selected revision
- **AND** the lookup leaves the project untouched

#### Scenario: Override Architect alone

- **WHEN** a caller overrides Architect's effort
- **THEN** the applicable model and runtime are retained and Explorer and delivery selections are unchanged

#### Scenario: Refuse a run-based review

- **WHEN** a caller requests Architect with `--run`
- **THEN** the helper refuses with direct launch guidance and leaves any saved run unchanged
