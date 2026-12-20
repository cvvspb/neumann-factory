## MODIFIED Requirements

### Requirement: Existing LangSmith tracing remains usable
The factory SHALL preserve existing LangSmith opt-ins, publication destinations, content controls and correlation across factory runs and workers.

#### Scenario: An existing checkout uses its configured tracing mode
- **WHEN** the operator runs the same commands with an existing EU LangSmith configuration and has made no new tracing selection
- **THEN** Factory metadata mode continues to publish run and worker trace links for eligible runs without submitting prompts, responses or raw tool content
- **AND** a checkout configured for native content tracing and Codex nesting retains those capabilities under its existing opt-ins
- **AND** explicitly disabling tracing in repository settings suppresses Factory tracing even when LangSmith settings exist

#### Scenario: Prepare metadata or explicit native tracing

- **WHEN** the bundled adapter prepares metadata-only tracing
- **THEN** it may return an empty worker argument list while malformed preparations remain invalid
- **AND** the explicitly selected native plugin path retains its existing startup controls and opt-in for content tracing

#### Scenario: Dispatch using repository tracing settings

- **WHEN** a Coordinator dispatches a worker
- **THEN** the Factory uses existing repository settings for integration selection and the LangSmith adapter obtains any project, profile and native plugin choice from existing configuration
- **AND** an unconfigured repository needs no tracing inputs, services or new settings
- **AND** a non-LangSmith selection takes precedence over saved LangSmith settings and native content export requires its existing opt-in

#### Scenario: Obsolete tracing options

- **WHEN** a caller supplies `--langsmith-eu-project`, `--langsmith-profile`, `--langsmith-native-plugin` or `--local-only` to dispatch
- **THEN** the CLI refuses before worker startup, capture, receipt changes or trace submission
- **AND** no replacement tracing switch, per-run setting or alias is introduced

#### Scenario: The operator retries a saved capture

- **WHEN** a caller supplies `--publish-session` or `--nest-dispatch` even with a valid saved capture
- **THEN** the CLI refuses before dispatch, capture, receipt mutation or publication
- **AND** the task options remain `--role` and `--brief`, and `--recover` and `--abandon` settle local worker records without requesting publication, nesting or other tracing retries

#### Scenario: Publish saved metadata without CLI destination arguments

- **WHEN** a project enables tracing after an untraced worker has finished
- **THEN** dispatch does not retroactively publish that saved session or accept any manual publication request
- **AND** the integration continues to publish eligible metadata for new worker outcomes according to the configured opt-in

#### Scenario: Nest an eligible worker automatically

- **WHEN** the configured LangSmith integration successfully publishes an eligible native worker trace with the required Coordinator context and opt-ins
- **THEN** the integration starts its own bounded background nesting job without invoking Factory dispatch or waiting for cloud visibility in the delivery path
- **AND** the job uses the original capture and validates checkout, run, assignment, attempt, worker, event, parent and receipt identities before trusting a receipt or submitting spans
- **AND** it retains existing deduplication, locking, recorded destinations, receipt status and the one-hour retry window for delayed ingestion
- **AND** an active run change cannot redirect the job, and deselecting LangSmith stops further nesting as before

#### Scenario: Tracing cannot finish

- **WHEN** the worker trace fails to publish, lacks nesting eligibility or the nesting job exhausts its retry window
- **THEN** the integration never nests an unpublished or ineligible trace and retains available diagnostics and receipts on failure
- **AND** the original worker result, local capture and verification decision remain independent of tracing
