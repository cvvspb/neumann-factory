## ADDED Requirements

### Requirement: Portable native worker traces
When the operator selects OpenTelemetry, the factory SHALL export its run, assignment and dispatch observations as spans to the configured OTLP destination. It SHALL propagate the dispatch span's W3C trace context into a headless Claude Code worker. The default export SHALL contain metadata only.

#### Scenario: A native tool call joins its dispatch trace
- **GIVEN** a checkout configured for a local OTLP receiver with conversation content disabled and LangSmith absent
- **WHEN** the Coordinator starts a run and dispatches a Builder through `neumann-factory launch`, and the headless Claude worker makes a model request and executes a tool
- **THEN** the receiver sees the same trace ID on the factory dispatch and the native Claude interaction, and the interaction's parent span ID equals that dispatch span's ID
- **AND** the native model and tool spans descend from the interaction, each observed operation appears once, and the dispatch identifies the factory run, assignment, attempt, role and runtime
- **AND** known test strings from the prompt, response, tool arguments and raw result are absent from the exported payloads

#### Scenario: The host supplies an active Coordinator span
- **WHEN** the host supplies valid W3C context for the turn that launches a worker
- **THEN** the exported dispatch records its relationship to that upstream span through parentage or a span link, retains the factory run and assignment IDs, and parents the native worker interaction

#### Scenario: The host provides only a Coordinator thread or turn ID
- **WHEN** a dispatch has a known Coordinator identifier and no upstream W3C span context
- **THEN** the factory preserves the observed identifier as correlation metadata, establishes its own dispatch context and can still parent the worker interaction
- **AND** the trace makes no claim about an unobserved Coordinator parent span

#### Scenario: The operator changes or loses the destination
- **WHEN** the operator points the same integration at a different compatible OTLP receiver and starts a new run
- **THEN** the new receiver receives the traces using the same run and dispatch commands
- **AND** if the receiver is unavailable, export failure has a bounded wait and the worker exit status, local capture, resume and verification decisions follow their usual rules

#### Scenario: Tracing is disabled
- **WHEN** factory tracing is off, or the operator uses `--local-only` for the worker, even with saved tracing settings
- **THEN** the affected operation requires no OTel installation, initiates no trace export or native tracing hook, and still produces its normal local records

### Requirement: Equivalent tracing integration selection
The factory SHALL apply the same supported tracing operations to an integration selected by its alias or by its installed executable. It SHALL preserve existing LangSmith behaviour and the documented version 1 executable callback.

#### Scenario: The same LangSmith adapter is selected two ways
- **GIVEN** equivalent fresh checkouts with identical EU LangSmith settings and native content opt-in
- **WHEN** the operator dispatches the same fixture worker once per checkout, selecting the alias in one and an executable invoking the identical adapter in the other
- **THEN** both enable native tracing, submit once, return the trace receipt, save it locally and preserve the worker's exit status of 17
- **AND** for an eligible saved capture, the existing publication and nesting commands honour the selection and reuse the original trace identities through either route

#### Scenario: An existing metadata-only plugin is selected
- **WHEN** an operator selects an unmodified version 1 tracing executable
- **THEN** it receives the documented JSON observations through its existing no-argument invocation, including worker outcome, without implementing a preparation or retry operation
