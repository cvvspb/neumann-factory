## MODIFIED Requirements

### Requirement: Optional tracing plugin
The operator SHALL be able to select one tracing plugin for a checkout or explicitly disable factory tracing. LangSmith and additional consumers SHALL use a documented plugin interface. The selection and the availability of the plugin SHALL preserve worker execution, local evidence, resume and verification semantics.

#### Scenario: A checkout switches away from LangSmith
- **GIVEN** a checkout with saved LangSmith settings
- **WHEN** the operator selects another installed tracing plugin using the documented procedure and starts a run and worker
- **THEN** only the selected plugin receives factory observations, with no change to the factory source or the operator's run and dispatch commands

#### Scenario: Tracing is off
- **GIVEN** a checkout with saved LangSmith settings and an operator who explicitly turns factory tracing off
- **WHEN** the operator starts or continues a run, dispatches a worker, resumes and verifies the result
- **THEN** the Factory starts no tracing plugin or native tracing hook of its own and makes no trace submission, even if the run already has a LangSmith receipt
- **AND** the worker exit status, local capture, eligible evidence and completion decision follow the same rules as on a checkout with no tracing configured

#### Scenario: A selected plugin fails
- **WHEN** the selected plugin is missing, fails during a callback or exceeds its timeout
- **THEN** the operator can identify the tracing failure and the underlying factory command returns its own outcome
- **AND** a worker exit of 17 remains 17, a passing verification can still complete, and a missing required check still blocks completion

#### Scenario: A trusted runtime has independent integrations

- **WHEN** a worker opens in a trusted project with runtime-configured hooks or other integrations
- **THEN** guidance explains that unattended startup can use project configuration and execute integrations without an interactive trust prompt
- **AND** turning off Factory tracing neither disables those integrations nor prevents the worker communicating with its model provider

### Requirement: Existing LangSmith tracing remains usable
The factory SHALL preserve existing LangSmith opt-ins, publication destinations, content controls and correlation across factory runs and workers.

#### Scenario: An existing checkout uses its configured tracing mode
- **WHEN** the operator runs the same commands with an existing EU LangSmith configuration and has made no new tracing selection
- **THEN** Factory metadata mode continues to publish run and worker trace links for eligible runs without submitting prompts, responses or raw tool content
- **AND** a checkout configured for native content tracing and Codex nesting retains those capabilities under its existing opt-ins
- **AND** a dispatch with `--local-only` keeps its capture local and skips Factory tracing for that dispatch

#### Scenario: The operator retries a saved capture
- **WHEN** the operator retries an eligible capture recorded before the change using its existing publication or nesting command
- **THEN** the operation targets the original trace identities and the operator can inspect the resulting receipt

#### Scenario: Prepare metadata or explicit native tracing

- **WHEN** the bundled adapter prepares metadata-only tracing
- **THEN** it may return an empty worker argument list while malformed preparations remain invalid
- **AND** the explicitly selected native plugin path retains its existing startup controls and opt-in for content tracing
