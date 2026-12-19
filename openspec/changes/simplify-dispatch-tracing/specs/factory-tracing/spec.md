## MODIFIED Requirements

### Requirement: Existing LangSmith tracing remains usable
The factory SHALL preserve existing LangSmith opt-ins, publication destinations, content controls and correlation across factory runs and workers.

#### Scenario: An existing checkout uses its configured tracing mode
- **WHEN** the operator runs the same commands with an existing EU LangSmith configuration and has made no new tracing selection
- **THEN** Factory metadata mode continues to publish run and worker trace links for eligible runs without submitting prompts, responses or raw tool content
- **AND** a checkout configured for native content tracing and Codex nesting retains those capabilities under its existing opt-ins
- **AND** explicitly disabling tracing in repository settings suppresses Factory tracing even when LangSmith settings exist

#### Scenario: The operator retries a saved capture
- **WHEN** the operator retries an eligible capture recorded before the change using `dispatch --publish-session ID` or `dispatch --nest-dispatch ID`
- **THEN** the operation targets the original trace identities and the operator can inspect the resulting receipt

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

- **WHEN** a caller supplies `--langsmith-eu-project`, `--langsmith-profile`, `--langsmith-native-plugin` or `--local-only` to dispatch, including on a saved capture
- **THEN** the CLI refuses before worker startup, capture, receipt changes or trace submission
- **AND** no replacement tracing switch, per-run setting or alias is introduced

#### Scenario: Publish saved metadata without CLI destination arguments

- **WHEN** publication is requested for a saved Claude session
- **THEN** the adapter uses the configured LangSmith destination and profile, refuses missing or incomplete publication settings, and avoids silently redirecting an existing trace receipt
- **AND** both saved operations preserve original identity validation and never start a worker
- **AND** the existing automatic nesting path remains available for eligible submissions
