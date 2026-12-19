## MODIFIED Requirements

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
- **AND** the new run uses the replacement model and records the old run ID and reason for replacement in its saved assignment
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
