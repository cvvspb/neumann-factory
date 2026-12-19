# factory-tracing Specification

## Purpose
Let operators select a tracing plugin for each checkout and let integrations correlate factory runs and worker sessions while preserving local execution and verification.

## Requirements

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

### Requirement: Observable factory and worker activity
The factory SHALL expose its run lifecycle and observed Claude dispatch activity to a tracing integration independently of LangSmith. An integration SHALL be able to correlate a worker outcome and its observed model and tool activity with the run, assignment and attempt that produced them.

#### Scenario: A second consumer observes a failed worker
- **GIVEN** a checkout with LangSmith absent and another tracing plugin selected
- **WHEN** the coordinator starts a run in building, immediately dispatches a worker that makes a tool call and exits with status 17, then cancels the run
- **THEN** the consumer can identify the run and its initial building phase from `run_started` without an initial checkpoint, the worker's assignment and attempt, the observed tool call, the worker exit status and the final cancelled phase
- **AND** connecting that consumer requires no edits to the run lifecycle or Claude dispatch logic and no knowledge of LangSmith payloads or receipts

#### Scenario: The same role runs with different models
- **WHEN** two Builder dispatches run through Claude Code and their captures report different models
- **THEN** a tracing consumer can identify both as Builder dispatches through the same runtime and read the observed model for each
- **AND** if another Builder capture omits the model, the role remains identifiable and the model is reported as unknown or omitted

#### Scenario: A Coordinator turn launches a Builder
- **WHEN** the runtime identifies the Coordinator turn that dispatched a Builder session
- **THEN** the selected plugin can link that turn to that worker session using the common metadata, with LangSmith absent and conversation capture disabled
- **AND** prompt text, responses, tool arguments and raw results are absent from the metadata
- **AND** if only the Coordinator chat is known, the plugin can still correlate the worker to the factory run and the turn is left unknown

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

### Requirement: Separate Coordinator and worker identifiers

The Factory SHALL use the Codex Coordinator thread for chat correlation,
preserve available dispatch turn context and keep the worker's own identity
distinct from the parent. Ambiguous parent identity SHALL NOT be guessed.

#### Scenario: A Codex Coordinator dispatches Claude Code

- **WHEN** the Coordinator launches a Claude Code worker from a Codex thread
- **THEN** the parent correlation uses the dispatching thread even when the root session ID differs
- **AND** the worker receives its own session ID without inheriting the parent's runtime session and thread identifiers
- **AND** the recorded parent and worker remain distinct when tracing is disabled
