## ADDED Requirements

### Requirement: Evaluate the shared dispatch cutover

The cutover comparison SHALL exercise a pinned native Codex Factory baseline
and shared Codex CLI dispatch under the same frozen case and model settings.
Preserve the model matching rules, independent grader and isolated runner.
Record report fidelity and recoverability separately from grader results.

#### Scenario: Compare the same frozen case through both delivery routes

- **WHEN** the evaluator compares the pinned native baseline with shared dispatch
- **THEN** both routes use the same case inputs, runtime version, model, effort and deadline and the grader assesses each fresh submission independently
- **AND** the records distinguish observed report fidelity, missing or rejected returns and any recovery from grading results
- **AND** attempts without independently verified model and effort remain unverified under the existing rules

#### Scenario: Distinguish captured tests and actual sessions

- **WHEN** documenting cutover evidence
- **THEN** fixtures and actual installed CLI sessions are reported separately
- **AND** the actual CLI evidence exercises fresh launch, continuation and an interrupted registration recovered without a replacement turn

## MODIFIED Requirements

### Requirement: Attribute the Coordinator's runtime probe to its session

The Factory runtime preflight prompt SHALL direct the Coordinator to run the
exact probe command as its first tool call in a dedicated shell invocation.
The prompt SHALL require the raw terminal result before worker dispatch and
direct any needed process polls to their own supported calls.

#### Scenario: A runtime probe returns a process session ID

- **WHEN** the Coordinator's probe yields a process session ID
- **THEN** the Coordinator polls that ID using separate supported calls until the terminal shell result is available
- **AND** only then does the Coordinator request the four worker probe invocations through the route of the Factory revision under evaluation, separately from the probe and its polls

#### Scenario: The preflight qualifies the Factory launch path

- **WHEN** the runtime supplies matching model and effort and whole-attempt usage for the Coordinator and all four worker probe invocations
- **THEN** qualification requires five distinct attributable public relay receipts, one for the Coordinator's probe and one for each worker invocation
- **AND** each worker receipt is linked to that invocation and its runtime session, even when a follow-up reuses the session

#### Scenario: Qualify shared CLI dispatch in the evaluator

- **WHEN** the evaluator qualifies a Factory revision using shared dispatch
- **THEN** the Builder, Verifier and advisory Observer use the installed worker CLI through Factory dispatch and the probe accounts for a Builder follow-up
- **AND** driver-private evidence associates every worker turn with its invocation, checks the expected isolation and establishes observed model and effort
- **AND** child CLI launches, their public relay requests, descendants, deadline and usage remain within the existing attempt controls
- **AND** a pinned historical revision uses its own native route for its preflight without adding a native route to current Factory delivery
