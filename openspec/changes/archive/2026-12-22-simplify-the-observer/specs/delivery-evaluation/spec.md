## MODIFIED Requirements

### Requirement: Attribute the Coordinator's runtime probe to its session

The Factory runtime preflight prompt SHALL direct the Coordinator to run the
exact probe command as its first tool call in a dedicated shell invocation.
The prompt SHALL require the raw terminal result before worker dispatch and
direct any needed process polls to their own supported calls.

#### Scenario: A runtime probe returns a process session ID

- **WHEN** the Coordinator's probe yields a process session ID
- **THEN** the Coordinator polls that ID using separate supported calls until the terminal shell result is available
- **AND** only then does the Coordinator request the three worker probe invocations through Factory dispatch, separately from the probe and its polls

#### Scenario: The preflight qualifies the Factory launch path

- **WHEN** the runtime supplies matching model and effort and whole-attempt usage for the Coordinator and all three worker probe invocations
- **THEN** qualification requires four distinct attributable public relay receipts, one for the Coordinator's probe and one for each worker invocation
- **AND** each worker receipt is linked to that invocation and its runtime session, even when a follow-up reuses the session

#### Scenario: Qualify shared CLI dispatch in the evaluator

- **WHEN** the evaluator qualifies a Factory revision
- **THEN** the Builder and Verifier use the installed worker CLI through Factory dispatch and the probe accounts for a Builder follow-up
- **AND** driver-private evidence associates every worker turn with its invocation, checks the expected isolation and establishes observed model and effort
- **AND** child CLI launches, their public relay requests, descendants, deadline and usage remain within the existing attempt controls
