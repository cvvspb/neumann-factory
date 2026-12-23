## ADDED Requirements

### Requirement: Trace a finished run on request

`tools/trace_run.py RUN_DIRECTORY` SHALL build a trace of a finished run from its
saved files and print it as JSON. It SHALL read the run through the package's
reading interface and change neither the run nor its checkout.

#### Scenario: Trace a run with several workers

- **WHEN** the user traces a completed or cancelled run, in its checkout or in an archive
- **THEN** the trace shows the run, its delivery steps in saved order and each worker turn, with their times
- **AND** each worker turn names its role, runtime, observed model, assignment, attempt, outcome and duration
- **AND** a model that the runtime did not report is shown as unknown

#### Scenario: Show the steps of a worker

- **WHEN** a worker's output or its Codex session log records timed model responses and tool calls
- **THEN** the trace shows them under that worker's turn with tool names, outcomes, times and available token counts
- **AND** prompts, response text, tool arguments and raw results are absent

#### Scenario: A Codex session log is missing or unreadable

- **WHEN** the log of a Codex worker's session is not on this computer or cannot be read
- **THEN** the trace shows that turn without steps and says why
- **AND** the rest of the trace is complete

#### Scenario: The run cannot be traced

- **WHEN** the run is still active, is damaged or uses another record format
- **THEN** the command names the problem and prints no trace

#### Scenario: Upload to LangSmith

- **WHEN** the user adds `--langsmith` and the project's checkout configures an EU LangSmith project and profile
- **THEN** the command uploads the same trace there and reports the link or the failure
- **AND** tracing the same run again uses the same trace and span identities
- **AND** without `--langsmith` nothing leaves the computer

### Requirement: Keep tracing out of delivery

Delivery commands SHALL neither send trace data nor read a tracing setting. No
tracing choice SHALL affect how a worker is launched or what a run records.

#### Scenario: Deliver in a checkout with earlier tracing settings

- **WHEN** a checkout still has LangSmith or tracing plugin settings and the Coordinator starts, delivers and completes a run
- **THEN** no tracing program starts and nothing is uploaded
- **AND** worker options, results and records are the same as in a checkout without those settings

#### Scenario: A LangSmith plugin is installed for other work

- **WHEN** the Factory launches a Claude Code worker on a computer with a LangSmith plugin installed
- **THEN** the worker's environment turns that plugin's upload off

#### Scenario: A trusted runtime has independent integrations

- **WHEN** a worker opens in a trusted project with runtime-configured hooks or other integrations
- **THEN** guidance explains that unattended startup can use project configuration and execute integrations without an interactive trust prompt
- **AND** the Factory neither disables those integrations nor prevents the worker communicating with its model provider

## MODIFIED Requirements

### Requirement: Separate Coordinator and worker identifiers

The Factory SHALL keep a worker's identity distinct from the Coordinator that
launched it. Ambiguous Coordinator identity SHALL NOT be guessed.

#### Scenario: A Codex Coordinator dispatches Claude Code

- **WHEN** the Coordinator launches a Claude Code worker from a Codex thread
- **THEN** the run records the dispatching thread even when the root session ID differs
- **AND** the worker receives its own session ID without inheriting the parent's runtime session and thread identifiers

## REMOVED Requirements

### Requirement: Optional tracing plugin

**Reason**: Delivery no longer calls tracing code, so there is nothing to select or turn off.
**Migration**: Trace a finished run with `tools/trace_run.py`. Another consumer can read its JSON.

### Requirement: Observable factory and worker activity

**Reason**: Replaced by "Trace a finished run on request".
**Migration**: Trace a finished run with `tools/trace_run.py`.

### Requirement: Existing LangSmith tracing keeps working

**Reason**: Live run traces, native capture and nesting are removed.
**Migration**: Use `tools/trace_run.py --langsmith`. The project and profile settings stay.
