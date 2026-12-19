## MODIFIED Requirements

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
