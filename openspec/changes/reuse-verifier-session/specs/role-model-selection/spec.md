## ADDED Requirements

### Requirement: Continue a Verifier conversation within one run

The Factory SHALL start verification in a conversation separate from the
Builder. Subsequent reviews in the same run SHALL normally continue the
existing Verifier conversation using the saved role settings. The Factory
SHALL distinguish conversation identity from the individual review and
require a new verdict for the current verification context. Reuse SHALL
introduce no public CLI options or configuration settings.

#### Scenario: Follow up on a repair

- **WHEN** the Coordinator integrates a repair after a failed verdict and obtains the required checks
- **THEN** a resumable Verifier continues the same run's conversation with the current candidate, requirements and evidence
- **AND** the Verifier checks prior findings, the repair and any regressions against the accepted requirements and returns a new verdict
- **AND** a previous failing verdict alone does not disqualify a later valid review by that Verifier

#### Scenario: Bind each review to its own evidence

- **WHEN** a native Verifier returns a new report or a Factory dispatch returns in a previously used Verifier session
- **THEN** the new review is attributed to the current run, assignment, attempt, integration, candidate, accepted inputs and required check results
- **AND** old reports and captures remain intact and separately identifiable, including when tracing is enabled
- **AND** stale reports, mismatched producers and delayed or ambiguous returns cannot replace the current decision or authorize completion
- **AND** retrying an import preserves the original review identity and cannot count the result twice

#### Scenario: Handle an unavailable or unreliable conversation

- **WHEN** no usable conversation can be resumed, its context is exhausted or unreliable, or the Coordinator identifies repeated misunderstanding or conflicting assessments
- **THEN** the Coordinator can obtain an independent fresh review with the saved settings and the latest accepted inputs, outstanding findings and evidence
- **AND** an unavailable session falls back to a fresh review without guessing a conversation or replaying an invocation whose outcome is unknown
- **AND** failure evidence stays visible and settings, producer and completion safeguards remain in force

#### Scenario: Keep separate runs and roles independent

- **WHEN** another checkout or run starts verification or a worker of another role returns
- **THEN** the Factory never continues another run's or another role's session as the Verifier
- **AND** reusing a Verifier cannot revive expired approval, bypass mandatory checks or grant the Builder authority to review its own work

### Requirement: Continue a Builder conversation within one run

The Coordinator SHALL normally continue the Builder conversation across
repairs within a run, including when revising an assignment. The Coordinator
SHALL decide when to use a fresh Builder. The Factory SHALL keep the
assignment, attempt and each distinct invocation and return identifiable
independently of conversation reuse. No new CLI option or setting is required.

#### Scenario: Repair in the same conversation

- **WHEN** the Coordinator returns an integrated result to building and continues an available Builder conversation
- **THEN** the Builder receives the current assignment and repair context and inspects the current checkout before editing
- **AND** the new return belongs to this attempt, preserving prior reports, captures and any changes integrated since the last turn
- **AND** a revised assignment may continue the same conversation without adopting work from an earlier attempt as its return

#### Scenario: Choose a fresh Builder

- **WHEN** continuation is unavailable or the Coordinator chooses to replace the Builder, for example after repeated failure or a change of direction
- **THEN** a fresh Builder can take the current assignment with the saved role settings without starting another run or losing progress
- **AND** the Coordinator accounts for outstanding workers before replacement to prevent overlapping edits

#### Scenario: Keep the provenance of continued work

- **WHEN** a native Builder supplies a return or a Factory dispatch completes
- **THEN** continuation cannot credit an old report or capture as a new return, mix roles or runs, or bypass producer and attempt validation
- **AND** distinct invocation records and their original evidence remain available with or without tracing
- **AND** ambiguous or delayed returns cannot supersede the current attempt and repeat imports cannot duplicate credit
