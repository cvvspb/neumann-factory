## MODIFIED Requirements

### Requirement: Continue a Verifier conversation within one run

Factory SHALL start delivery verification separately from the Builder and
normally continue the Verifier conversation within the run when the requested
settings are the same. It SHALL distinguish conversation identity from each review and
require a new verdict for the current context. Reuse SHALL add no public CLI
options or configuration settings. A newer pending Verifier invocation for
the current integration SHALL make the earlier pass ineligible.

#### Scenario: Follow up on a repair

- **WHEN** the Coordinator integrates a repair after a failed verdict and obtains the required checks
- **THEN** a resumable Verifier continues the same run's conversation with the current candidate, requirements and evidence
- **AND** the Verifier reviews prior findings, the repair and relevant regressions against the accepted requirements and writes a new verdict
- **AND** a previous failing verdict alone does not disqualify a later valid review by that Verifier

#### Scenario: Bind each review to its own evidence

- **WHEN** a Verifier writes a report in a reused conversation
- **THEN** the new review is attributed to the current run, assignment, attempt, integration, candidate, accepted inputs and required check results
- **AND** Factory leaves older report files in place and keeps their recorded hashes and captures separately identifiable
- **AND** stale, mismatched or ambiguous returns cannot replace the current decision or authorize completion

#### Scenario: Handle an unavailable or unreliable conversation

- **WHEN** no usable conversation can be resumed, its context is exhausted or unreliable, or the Coordinator requests a fresh reviewer
- **THEN** Factory uses the requested settings and the latest accepted inputs, outstanding findings and evidence for the fresh review
- **AND** a fresh Verifier receives the initial review opening
- **AND** a CLI that refuses to continue the conversation leaves a failed return, and the next dispatch starts the fresh review
- **AND** a previous turn that may still be running prevents a new one, and failure evidence stays on record

#### Scenario: Request another review of an unchanged candidate

- **GIVEN** an eligible pass for the current candidate and captured checks
- **WHEN** the Coordinator starts a newer review against those same inputs
- **THEN** completion cannot use the earlier pass while the newer review is pending
- **AND** an invalid or lost return cannot restore that earlier approval
- **AND** completion requires an eligible pass for the current review

#### Scenario: Take over with a newer review still pending

- **GIVEN** an earlier pass is ineligible because a newer review is pending for the same candidate and check executions
- **WHEN** a different Coordinator runs `resume --takeover` for the active run
- **THEN** takeover changes the Coordinator identity and leaves the newer invocation pending until its outcome is recorded
- **AND** the newer review registers when its worker returns, or with the next command if its launcher could not record it
- **AND** completion still refuses to use the earlier pass

#### Scenario: Keep separate runs and roles independent

- **WHEN** another checkout or run starts verification or a worker of another role returns
- **THEN** Factory never continues another run's or role's session as the Verifier
- **AND** reuse cannot bypass mandatory evidence, revive expired approval or grant the Builder authority to review its own work

### Requirement: Continue a Builder conversation within one run

Factory SHALL normally continue the Builder conversation across repairs
within a run, including when revising an assignment. The Coordinator SHALL
decide when to request a fresh Builder. Factory SHALL keep the assignment,
attempt and distinct invocations and reports identifiable independently of
conversation reuse. Reuse SHALL introduce no public CLI option or setting.

#### Scenario: Repair in the same conversation

- **WHEN** the Coordinator returns an integrated result to building and the same Builder conversation is available
- **THEN** Factory continues it with the current assignment and repair context, and the Builder inspects the checkout before editing
- **AND** the Builder writes a new report for the current invocation and earlier reports and changes are preserved

#### Scenario: Choose a fresh Builder

- **WHEN** continuation is unavailable or the Coordinator requests a replacement
- **THEN** a fresh Builder can take the current assignment once no other Builder is running
- **AND** Factory never launches a replacement by itself

#### Scenario: Keep the provenance of continued work

- **WHEN** a Builder continues after a prior assignment, attempt or invocation
- **THEN** an earlier report cannot count as the return of the current invocation
- **AND** delayed or ambiguous returns cannot supersede the current attempt and a later command cannot register a return twice

### Requirement: Launch a worker role

`dispatch` SHALL launch only Builder and Verifier.
It SHALL accept a role, a brief and the settings of this turn. It SHALL supply
the pinned role instructions, agreement with its amendments, current assignment
and applicable review and check references. It SHALL record the available
Coordinator context and keep invocation and conversation identities distinct.
Each conversation SHALL have at most one unresolved turn.

#### Scenario: Select a default or explicit role

- **WHEN** the Coordinator omits the role during building or verifying
- **THEN** Factory selects Builder or Verifier respectively
- **AND** an explicit Builder or Verifier role requests a fresh conversation

#### Scenario: Request a review while a check fails

- **WHEN** the Coordinator dispatches a Verifier during verification with a failed or missing required check
- **THEN** the Verifier starts and its opening shows the latest result of each required check
- **AND** no verdict permits completion until every required check passes and a current review covers those results

#### Scenario: Refuse conflicting launch inputs

- **WHEN** a caller requests a non-worker role or names an invalid model or effort
- **THEN** the CLI refuses before launching, creating a capture or mutating state

#### Scenario: Use the current dispatch context

- **WHEN** a different Coordinator thread dispatches a worker after resumption
- **THEN** dispatch records the current unambiguous thread as the one that launched the worker
- **AND** a missing thread neither blocks a valid launch nor causes an earlier thread to be attributed to it

#### Scenario: Continue an identifiable conversation

- **WHEN** Factory considers continuing a worker conversation
- **THEN** it continues only if the session identity is known and the latest invocation used the same requested settings and has a trustworthy, recorded terminal outcome suitable for continuation

#### Scenario: A conversation has an outstanding or lost turn

- **WHEN** the latest invocation of a conversation is still running or was lost
- **THEN** Factory sends no other turn to that conversation and selects no older invocation as the continuation point
- **AND** a dispatch after a lost turn starts a fresh conversation

#### Scenario: A resumed conversation is definitely unavailable

- **WHEN** the CLI refuses to continue the addressed conversation
- **THEN** Factory launches no other worker, records the failed return with its captured output and says that the next dispatch starts a fresh conversation
- **AND** that dispatch uses a distinct invocation ID, a rebuilt opening and a new report path

#### Scenario: Interpret the output of a turn once

- **WHEN** a turn has ended and its outcome is recorded
- **THEN** every later command uses that record and does not interpret the output again
- **AND** a command refuses the record if a captured file is altered or missing, or if the record does not match its reservation and saved events
