## ADDED Requirements

### Requirement: Recover or abandon an exact worker invocation

Factory SHALL recover a trustworthy terminal outcome or abandon a stopped
invocation without one using `dispatch --recover ID` or `dispatch --abandon ID`.
Both SHALL enforce checkout, active run and Coordinator ownership safeguards
and launch no worker. Ordinary `resume` SHALL expose unresolved invocation
identity, known outcome and next action without settling the invocation.

#### Scenario: Recover a finished capture after interrupted registration

- **WHEN** registration was interrupted after a successful terminal capture and the original report still qualifies
- **THEN** recovery validates the recorded worker outcome, report integrity and current registration context and registers the existing report in place
- **AND** repeating recovery returns the original report identity without changing a later decision

#### Scenario: Recover from incomplete or altered evidence

- **WHEN** a trustworthy terminal capture exists but execution failed, the report is missing, invalid or altered, or registration became stale before it completed
- **THEN** the current Coordinator can recover the invocation as a settled failure, with its available artifacts, recorded hash when present and the reason no report qualified
- **AND** this also applies after takeover when the launch owner is displaced and the report is stale
- **AND** repeating recovery returns the recorded outcome without granting approval, duplicating history or changing a newer decision

#### Scenario: Recovery cannot establish a terminal outcome

- **WHEN** a reserved invocation lacks a trustworthy terminal outcome, even if a report file exists
- **THEN** recovery leaves the invocation unresolved and identifies whether to wait or confirm the worker has stopped before abandonment

#### Scenario: Abandon a stopped invocation with no recoverable outcome

- **GIVEN** the Coordinator has confirmed the worker stopped and accounted for its effects
- **WHEN** the Coordinator abandons the unresolved invocation whose terminal outcome cannot be recovered
- **THEN** the Factory records the abandonment, preserves any available report file and capture, and settles that invocation without granting approval
- **AND** a delayed result cannot register for the abandoned invocation or restore an earlier Verifier approval

#### Scenario: Refuse an unsafe reconciliation

- **WHEN** the ID belongs to a different run, the caller has been displaced, or abandonment targets a known live worker or an invocation with a trustworthy terminal outcome
- **THEN** the Factory refuses the operation and identifies the applicable recovery or inspection step
- **AND** ordinary dispatch cannot replay a turn whose outcome is still unresolved

## MODIFIED Requirements

### Requirement: Apply settings before a fresh session starts

The Factory SHALL open fresh sessions in the selected runtime with the
requested model and effort. The settings SHALL be available before opening
a Designer or Coordinator chat. For manual launch, identify the role and
settings in the opening instructions. An automated Coordinator launch SHALL
apply the caller’s settings and carry the caller’s overrides into the run.

#### Scenario: Open a Coordinator after design acceptance

- **WHEN** the user opens a fresh Coordinator from an accepted design handoff with an explicit Coordinator selection
- **THEN** the choice is applied at peer-chat launch or provided to the user for manual selection before the chat starts

#### Scenario: The evaluation driver launches a Coordinator

- **WHEN** an evaluation driver supplies a Coordinator runtime, model and effort and explicit worker selections for an automated run
- **THEN** the driver opens the Coordinator in the requested runtime and applies the requested model and effort through its launch controls
- **AND** the Coordinator saves the caller's choices when starting the run and dispatch uses those saved choices for workers

#### Scenario: Start a Designer directly or dispatch the advisory Observer

- **WHEN** the operator opens a Designer directly or dispatches an advisory Observer with an explicit role selection
- **THEN** the launch uses that role's choice, with manual selection instructions where required for the Designer chat

#### Scenario: A Codex Coordinator launches the shipped Claude Verifier

- **WHEN** the Codex Coordinator dispatches a Verifier saved with Claude Code
- **THEN** Factory starts the installed Claude Code CLI with the Verifier's saved settings and pinned opening
- **AND** the invocation captures a worker conversation identity distinct from the Coordinator

#### Scenario: Dispatch a worker with the saved runtime

- **WHEN** dispatch selects a worker saved with Codex or Claude Code
- **THEN** the Factory starts the corresponding installed CLI with that worker's saved model and effort and a pinned opening for the exact invocation
- **AND** it preserves available identity and terminal outcome without holding the Coordinator write lock for the lifetime of the worker
- **AND** it registers a validated return under the checkout lock for the originating run and attempt

#### Scenario: Reject a launch that contradicts the saved role

- **WHEN** the selected CLI is unavailable or cannot apply a saved launch setting
- **THEN** Factory reports the launch failure with the role and saved selection and retains available diagnostics
- **AND** dispatch starts neither a native Codex subagent nor a substitute runtime or model

### Requirement: Launch only named Factory roles

A launching `dispatch [--role ROLE] [--brief FILE]` SHALL accept only Builder,
Verifier and the in-run advisory Observer. It SHALL use the saved role
settings, the pinned role instructions, the original agreement, the current
assignment and applicable review and check references. It SHALL obtain available
Coordinator context automatically and preserve distinct invocation and
worker conversation identities. Factory SHALL continue a conversation only if
its session identity is known and its latest invocation started and has a
trustworthy, recorded terminal outcome suitable for continuation. It SHALL
allow at most one unresolved turn in a conversation. `dispatch --recover ID` and
`dispatch --abandon ID` SHALL accept neither launch options nor one another.

#### Scenario: Select a default or explicit role

- **WHEN** the Coordinator omits the role during building or during verifying with all required checks passing
- **THEN** Factory selects Builder or Verifier respectively
- **AND** an explicit Builder or Verifier role requests a fresh conversation, and an explicit Observer role starts a fresh advisory investigation

#### Scenario: No default role applies

- **WHEN** the Coordinator requests default dispatch during verification with a failed or missing required check
- **THEN** the helper refuses before creating a capture or starting a worker and suggests retrying integration or dispatching an advisory Observer for diagnosis

#### Scenario: Remove redundant inputs

- **WHEN** a caller requests a non-worker role, uses a removed dispatch flag, mixes recovery or abandonment with launch options, invokes `report`, or supplies manual report arguments to `integrate`
- **THEN** the CLI refuses before launching, creating a capture, mutating state or executing checks

#### Scenario: Use the current dispatch context

- **WHEN** a different Coordinator thread dispatches a worker after resumption
- **THEN** dispatch uses the current unambiguous thread and available turn for correlation
- **AND** a missing thread neither blocks a valid launch nor causes an earlier thread to be attributed to it

#### Scenario: A conversation has an outstanding or abandoned turn

- **WHEN** a dispatch would continue a conversation whose latest invocation is unresolved or abandoned
- **THEN** Factory does not send another turn to that conversation or select an older invocation as the continuation point
- **AND** it identifies the applicable reconciliation or fresh launch path

#### Scenario: A resumed conversation is definitely unavailable

- **WHEN** the CLI definitively refuses the addressed conversation before starting the requested turn
- **THEN** Factory retains the refusal under the original invocation and starts fresh with the saved settings, a distinct invocation ID, a rebuilt opening and a new report path

### Requirement: Associate returns with their worker automatically

Factory SHALL assign each worker invocation its own `report.json` path under
the run's artifacts. The worker SHALL create the file and write one
role-appropriate JSON object at that path. Factory SHALL preserve the pinned
opening, raw output, available observations and terminal outcome.
Successful registration SHALL reference the original report at its assigned
path, record its hash and bind it to the originating worker, run, assignment
and attempt. The assigned file SHALL be the sole stored report.
Reports SHALL remain claims. Configured check captures SHALL remain separate.

#### Scenario: Import an external worker return

- **WHEN** the Coordinator attempts to register an external report through the former import command or an integration option
- **THEN** Factory refuses the removed interface before mutation and accepts returns only from their own Factory invocation

#### Scenario: Capture a successful dispatch

- **WHEN** the expected worker finishes successfully and leaves a valid report for its reserved invocation
- **THEN** Factory registers the bytes once at their assigned path without Coordinator transcription or file import
- **AND** registration checks the originating context, available producer identity and observations
- **AND** recording a Builder return does not integrate work, and an advisory Observer return grants no delivery approval

#### Scenario: Protect against stale and ambiguous returns

- **WHEN** launch or execution fails, the report is missing or invalid, the return is ambiguous, observed settings disagree, or the invocation context is stale
- **THEN** available report bytes and diagnostics remain inspectable against the original invocation and Factory records the failure where ownership permits
- **AND** the result cannot grant approval or attach a report to another invocation
- **AND** stdout, a chat verdict and manually supplied bytes cannot substitute for the invocation's report file

#### Scenario: Review the integrated evidence

- **WHEN** Factory dispatches a delivery Verifier against an integrated candidate
- **THEN** its pinned opening identifies the applicable agreement, candidate, review ID and latest required check executions and their output paths
- **AND** only a valid current Verifier verdict citing those checks is eligible for approval

#### Scenario: Completion rechecks an in-place report

- **WHEN** a registered Verifier report has been changed or removed before completion
- **THEN** Factory refuses completion using that report and identifies the integrity failure
- **AND** Factory retains the recorded hash and available evidence without creating a backup copy, reconstructing the bytes or accepting a substitute report

#### Scenario: Reissue a malformed or missing report

- **WHEN** a worker's turn has ended in an identifiable, reusable conversation and its report was malformed or missing
- **THEN** a correction can continue the conversation with a new invocation and report path
- **AND** earlier report files and their failed outcomes are preserved

### Requirement: Continue a Verifier conversation within one run

Factory SHALL start delivery verification in a conversation separate from the
Builder. Subsequent reviews in the same run SHALL normally continue the
existing Verifier conversation using the saved settings. Factory SHALL
distinguish conversation identity from the individual review and require a
new verdict for the current verification context. Reuse SHALL introduce no
public CLI options or configuration settings. A pending newer Verifier
invocation for the current integration SHALL make the earlier pass ineligible.

#### Scenario: Follow up on a repair

- **WHEN** the Coordinator integrates a repair after a failed verdict and obtains the required checks
- **THEN** a resumable Verifier continues the same run's conversation with the current candidate, requirements and evidence
- **AND** the Verifier reviews prior findings, the repair and relevant regressions against the accepted requirements and writes a new verdict
- **AND** a previous failing verdict alone does not disqualify a later valid review by that Verifier

#### Scenario: Bind each review to its own evidence

- **WHEN** a Verifier writes a report in a reused conversation
- **THEN** the new review is attributed to the current run, assignment, attempt, integration, candidate, accepted inputs and required check results
- **AND** Factory leaves older report files in place and keeps their recorded hashes and captures separately identifiable, including when tracing is enabled
- **AND** stale, mismatched or ambiguous returns cannot replace the current decision or authorize completion

#### Scenario: Handle an unavailable or unreliable conversation

- **WHEN** no usable conversation can be resumed, its context is exhausted or unreliable, or the Coordinator requests a fresh reviewer
- **THEN** Factory uses saved settings and the latest accepted inputs, outstanding findings and evidence for the fresh review
- **AND** a fresh Verifier receives the initial review opening, including when a resume refusal triggered the fresh launch
- **AND** automatic fallback after a resume refusal requires a definite pre-start refusal for the addressed conversation
- **AND** uncertainty about a previous turn requires reconciliation, and failure evidence and settings safeguards remain in force

#### Scenario: Request another review of an unchanged candidate

- **GIVEN** an eligible pass for the current candidate and captured checks
- **WHEN** the Coordinator starts a newer review against those same inputs
- **THEN** completion cannot use the earlier pass while the newer review is pending
- **AND** an invalid return or abandonment cannot restore that earlier approval
- **AND** completion requires an eligible pass for the current review

#### Scenario: Take over with a newer review still pending

- **GIVEN** an earlier pass is ineligible because a newer review is pending for the same candidate and check executions
- **WHEN** a different Coordinator runs `resume --takeover` for the active run
- **THEN** takeover changes the Coordinator identity and leaves the newer invocation pending until it is reconciled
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
- **THEN** a fresh Builder can take the current assignment with saved settings after outstanding workers are accounted for
- **AND** automatic fallback requires a definite pre-start refusal of the requested continuation

#### Scenario: Keep the provenance of continued work

- **WHEN** a Builder continues after a prior assignment, attempt or invocation
- **THEN** an earlier report cannot count as the return of the current invocation
- **AND** delayed or ambiguous returns cannot supersede the current attempt and recovery cannot duplicate a registration

### Requirement: Make launch failures and observations visible

The Factory SHALL record requested and automatically observed settings separately.
Dispatch requires no manual settings or failure registration. Missing observations
stay unknown. A runtime-reported mismatch for a worker SHALL block that worker's
result. If a launch cannot apply a setting, report the role, setting and failure.
Before a Designer chat opens, include its requested settings in the launch
instructions and use host evidence for observations.

#### Scenario: The runtime rejects an explicit Builder choice

- **WHEN** the runtime refuses the Builder model or reasoning effort requested for a dispatch
- **THEN** the launch record identifies the rejected selection and no substitute session starts automatically

#### Scenario: A saved model becomes unavailable before a repair

- **WHEN** the runtime refuses a saved Builder model on a repair attempt and the operator chooses a different model
- **THEN** the Coordinator accounts for any surviving workers and cancels the old run, preserving its settings and evidence
- **AND** the new run uses the replacement model and records the old run ID and reason for replacement in its saved assignment
- **AND** the replacement uses the existing per-run repair rules, including the user scope decision if the old run's budget was exhausted

#### Scenario: The runtime reports the selected settings

- **WHEN** the runtime automatically supplies the saved model and effort to the Factory for a fresh role session
- **THEN** the run records those observations separately from the launch request

#### Scenario: The runtime reports a different model or effort

- **WHEN** the Verifier is launched with `claude-opus-5-5` at `high` and runtime evidence identifies a different model or effort
- **THEN** the session record shows the requested and observed values and the Verifier result is blocked

#### Scenario: The runtime omits the effective effort

- **WHEN** the runtime reports a model identity but no effort for a session with explicit settings
- **THEN** the session record includes the selected runtime, requested model and effort, reported model and unknown observed effort
