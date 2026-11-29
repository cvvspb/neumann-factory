## ADDED Requirements

### Requirement: Attribute the Coordinator's runtime probe to its session

The Factory runtime preflight prompt SHALL direct the Coordinator to run the
exact probe command as its first tool call in a dedicated shell invocation.
The prompt SHALL require the raw terminal result before worker dispatch and
direct any needed process polls to their own supported calls.

#### Scenario: A runtime probe returns a process session ID

- **WHEN** the Coordinator's probe yields a process session ID
- **THEN** the Coordinator polls that ID using separate supported calls until the terminal shell result is available
- **AND** only then does the Coordinator dispatch the four native workers through separate tool calls from the probe and its polls

#### Scenario: The preflight qualifies the Factory launch path

- **WHEN** the runtime supplies matching model and effort and whole-attempt usage for the Coordinator and all four workers
- **THEN** qualification still requires five distinct attributable public relay receipts, each linked to its own session's isolation probe
