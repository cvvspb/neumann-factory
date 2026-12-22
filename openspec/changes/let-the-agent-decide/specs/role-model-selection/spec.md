## REMOVED Requirements

### Requirement: Resolve launch settings independently for each Factory role

**Reason**: Restated without scenarios for removed options or rules.

**Migration**: See "Resolve launch settings for each Factory role".

### Requirement: Resolve Architect independently of delivery

**Reason**: Restated without scenarios for removed options or rules.

**Migration**: See "Keep Architect outside delivery".

### Requirement: Capture initial Coordinator identity automatically

**Reason**: Restated without scenarios for removed options or rules.

**Migration**: See "Record the initial Coordinator identity".

### Requirement: Launch only named Factory roles

**Reason**: Restated without scenarios for removed options or rules.

**Migration**: See "Launch named Factory roles".

### Requirement: Look up role settings with an optional positional role

**Reason**: Restated without scenarios for removed options or rules.

**Migration**: See "Look up settings for one role or all roles".

### Requirement: Associate returns with their worker automatically

**Reason**: Restated without scenarios for removed options or rules.

**Migration**: See "Register each return with its worker".

## MODIFIED Requirements

### Requirement: Resolve optional caller overrides at run start

The Factory SHALL accept an optional `start --overrides FILE` with the same
partial `roles` JSON and validation as `roles --overrides FILE`.
Startup SHALL resolve the delivery roles using the current defaults and
caller overrides, save the resulting values and sources, and require no
prior lookup or generated selection file. Subsequent operations SHALL use
the saved choices without rereading the caller file.

#### Scenario: Override a single field

- **WHEN** the Coordinator runs `start --overrides FILE` with only Builder effort set to medium
- **THEN** the saved Builder effort is medium with source caller and all other fields follow their applicable defaults
- **AND** editing or removing the file after startup leaves dispatch, repair and resume choices unchanged

#### Scenario: Open a Coordinator before startup

- **WHEN** a launcher such as the evaluation driver resolves launch arguments with one-run overrides
- **THEN** it applies the launch settings and makes the same original overrides available to the Coordinator through startup
- **AND** the Coordinator passes those overrides directly to start, which uses the defaults effective at startup even if they changed since lookup

#### Scenario: Use defaults

- **WHEN** a Coordinator starts a run without overrides
- **THEN** startup resolves the current defaults with no input file or confirmation of the interactive chat settings

#### Scenario: Reject invalid role input

- **WHEN** a caller supplies an unreadable or invalid overrides file or a resolved selection as overrides
- **THEN** startup refuses before creating a run

### Requirement: Continue a Verifier conversation within one run

Factory SHALL start delivery verification separately from the Builder and
normally continue the Verifier conversation within the run using the saved
settings. It SHALL distinguish conversation identity from each review and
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
- **AND** the newer review registers when its worker returns or the current Coordinator recovers it
- **AND** completion still refuses to use the earlier pass

#### Scenario: Keep separate runs and roles independent

- **WHEN** another checkout or run starts verification or a worker of another role returns
- **THEN** Factory never continues another run's or role's session as the Verifier
- **AND** reuse cannot bypass mandatory evidence, revive expired approval or grant the Builder authority to review its own work

### Requirement: Recover or abandon an exact worker invocation

Factory SHALL recover a trustworthy terminal outcome or abandon a stopped
invocation without one using `dispatch --recover ID` or `dispatch --abandon ID`.
Both SHALL enforce checkout, active run and Coordinator ownership safeguards
and launch no worker. Ordinary `resume` SHALL expose unresolved invocation
identity and known outcome without settling the invocation. A Coordinator
takeover SHALL NOT make a worker's report stale.

#### Scenario: Recover a finished capture after interrupted registration

- **WHEN** registration was interrupted after a successful terminal capture and the original report still qualifies
- **THEN** recovery validates the recorded worker outcome, report integrity and current registration context and registers the existing report in place
- **AND** repeating recovery returns the original report identity without changing a later decision

#### Scenario: Take over while a worker runs

- **WHEN** a different Coordinator takes over the run before a worker returns
- **THEN** the dispatch that launched the worker still records its return, and a qualifying report counts
- **AND** only the current Coordinator can recover or abandon an invocation whose return was not recorded

#### Scenario: Recover from incomplete or altered evidence

- **WHEN** a trustworthy terminal capture exists but execution failed, the report is missing, invalid or altered, or registration became stale before it completed
- **THEN** the current Coordinator can recover the invocation as a settled failure, with its available artifacts, recorded hash when present and the reason no report qualified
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

## ADDED Requirements

### Requirement: Resolve launch settings for each Factory role

For each role, the Factory SHALL resolve runtime, concrete model ID
and effort in this order.

1. Caller override at run start
2. Project default in `.agent/project.json`
3. User default in `~/.config/neumann-factory/role-defaults.json`
4. Shipped Factory default

Project and user entries SHALL name a runtime. Inherit only fields for the
selected runtime. The caller MAY override model or effort independently.
To switch runtimes, the caller SHALL give a concrete model ID and any
missing effort.

#### Scenario: Override the Builder model for one run

- **WHEN** a project supplies distinct Builder and Verifier defaults and the user overrides only the Builder model for a new run
- **THEN** the Builder launch uses the override and the Builder's resolved effort
- **AND** the Verifier launch uses its own project defaults

#### Scenario: A project selects a different runtime from the user default

- **WHEN** the Builder project entry selects Codex and `gpt-6-luna`, the user entry selects Claude Code at `xhigh`, and the shipped Codex effort is `high`
- **THEN** the Builder resolves to Codex with `gpt-6-luna` at `high`

#### Scenario: A caller overrides only effort

- **WHEN** a caller selects Builder effort medium for a Builder already resolved to Codex and gpt-6-luna
- **THEN** the launch uses the same runtime and model with medium effort

#### Scenario: A saved role entry omits its runtime

- **WHEN** a project or user role entry sets a model or effort without naming a runtime
- **THEN** resolution identifies the missing runtime before launch

#### Scenario: Use different runtime defaults within one run

- **WHEN** a project sets Codex defaults for its Coordinator and Builder and a Claude Code default for its Verifier
- **THEN** each role launches through its configured runtime with its own model and effort

#### Scenario: Override the Verifier runtime for one run

- **WHEN** a project defaults its Verifier to Claude Code and the caller overrides it to Codex with `gpt-6.2-sol` at `high` effort
- **THEN** the Verifier launches through Codex with the specified model and effort
- **AND** other roles use their own resolved settings and the project configuration retains the Claude Code Verifier default for subsequent runs

#### Scenario: A runtime switch omits a model

- **WHEN** a caller switches a role to a different runtime without naming a model for it
- **THEN** resolution fails before that role launches and identifies the missing model

#### Scenario: No applicable layer supplies an effort

- **WHEN** a caller switches a role to a different runtime, names a model and omits effort, and no applicable lower layer supplies effort for that runtime
- **THEN** resolution asks for an explicit effort before launching the role

#### Scenario: A run uses values from all four layers

- **WHEN** the caller overrides the Builder model, the project sets the Verifier model, the user file sets the Coordinator effort and the Designer has no higher-precedence settings
- **THEN** those fields come from their respective layers and the Designer uses the shipped Factory entry

### Requirement: Keep Architect outside delivery

The Factory SHALL support `roles architect` with its own
settings, existing precedence, validation, revision selection and launch
arguments. Only an explicit direct lookup SHALL select Architect. Delivery
preflight, snapshots, worker dispatch, report submission, resume and evaluation
SHALL retain their existing role sets.

#### Scenario: Review an unattached project

- **WHEN** a caller resolves Architect without a project attachment
- **THEN** only Architect's settings, sources and arguments are returned alongside the selected revision
- **AND** the lookup leaves the project untouched

#### Scenario: Override Architect alone

- **WHEN** a caller overrides Architect's effort
- **THEN** the applicable model and runtime are retained and Explorer and delivery selections are unchanged

#### Scenario: Review a checkout with a saved run

- **WHEN** a caller requests `roles architect` in a checkout with a saved run
- **THEN** the helper resolves fresh Architect settings and leaves the saved run unchanged

### Requirement: Record the initial Coordinator identity

At `start` the Factory SHALL record the available Coordinator runtime, session
and thread IDs from unambiguous runtime environment data. Missing or ambiguous
observations SHALL stay unknown without blocking delivery. The Factory SHALL
preserve requested settings separately.

#### Scenario: Two Coordinators in one Codex session

- **WHEN** two Coordinators have the same `CODEX_SESSION_ID` and different `CODEX_THREAD_ID` values
- **THEN** each run records its own thread and the shared session separately with runtime codex
- **AND** observing one thread does not attribute its failures to another thread

#### Scenario: A Claude Code Coordinator

- **WHEN** the Coordinator runs start with only a valid `CLAUDE_CODE_SESSION_ID` identifying its runtime
- **THEN** the record identifies Claude Code and its session without inventing a Codex thread

#### Scenario: Partial or conflicting runtime data

- **WHEN** only one Codex identifier is available or the environment is missing, malformed or identifies conflicting runtimes
- **THEN** the helper records only unambiguous valid identity data without asking the caller for missing information
- **AND** it does not copy requested model or effort into the observed fields

### Requirement: Launch named Factory roles

A launching `dispatch [--role ROLE] [--brief FILE]` SHALL accept only Builder,
Verifier and the in-run advisory Observer. It SHALL use the saved role
settings, pinned role instructions, original agreement, current assignment and
applicable review and check references. It SHALL automatically obtain available
Coordinator context and preserve distinct invocation and conversation identities.
Each conversation SHALL have at most one unresolved turn.

#### Scenario: Select a default or explicit role

- **WHEN** the Coordinator omits the role during building or verifying
- **THEN** Factory selects Builder or Verifier respectively
- **AND** an explicit Builder or Verifier role requests a fresh conversation, and an explicit Observer role starts a fresh advisory investigation

#### Scenario: Request a review while a check fails

- **WHEN** the Coordinator dispatches a Verifier during verification with a failed or missing required check
- **THEN** the Verifier starts and its opening shows the current result of each required check, whether it can count and which are missing
- **AND** no verdict permits completion until every required check passes and a current review covers those results

#### Scenario: Refuse conflicting launch inputs

- **WHEN** a caller requests a non-worker role or mixes `dispatch --recover ID` or `dispatch --abandon ID` with launch options or each other
- **THEN** the CLI refuses before launching, creating a capture or mutating state

#### Scenario: Use the current dispatch context

- **WHEN** a different Coordinator thread dispatches a worker after resumption
- **THEN** dispatch uses the current unambiguous thread and available turn for correlation
- **AND** a missing thread neither blocks a valid launch nor causes an earlier thread to be attributed to it

#### Scenario: Continue an identifiable conversation

- **WHEN** Factory considers continuing a worker conversation
- **THEN** it continues only if the session identity is known and the latest invocation started and has a trustworthy, recorded terminal outcome suitable for continuation

#### Scenario: A conversation has an outstanding or abandoned turn

- **WHEN** a dispatch would continue a conversation whose latest invocation is unresolved or abandoned
- **THEN** Factory does not send another turn to that conversation or select an older invocation as the continuation point
- **AND** it identifies the applicable reconciliation or fresh launch path

#### Scenario: A resumed conversation is definitely unavailable

- **WHEN** the CLI definitively refuses the addressed conversation before starting the requested turn
- **THEN** Factory retains the refusal under the original invocation and starts fresh with the saved settings, a distinct invocation ID, a rebuilt opening and a new report path

### Requirement: Look up settings for one role or all roles

The Factory SHALL support `roles [ROLE] [--overrides FILE]` as a read-only
lookup of fresh settings independent of any saved run. The positional role
SHALL select the native launch arguments to include. The Factory SHALL
preserve field sources, revision selection and role scope for each lookup.

#### Scenario: Inspect fresh choices

- **WHEN** the caller runs `roles` with optional caller overrides
- **THEN** the result includes the selected Factory revision and all delivery role settings with sources
- **AND** `roles coordinator` with the same inputs additionally returns the selected role and its native launch arguments

#### Scenario: Resolve fresh choices during an active run

- **WHEN** the caller runs `roles verifier` after the Verifier defaults change
- **THEN** the lookup uses the current defaults without refreshing the handoff
- **AND** `resume` returns the run's saved Verifier settings and Factory revision

#### Scenario: Reject invalid lookups

- **WHEN** a caller names an unknown role or multiple positional roles
- **THEN** the CLI reports a usage error without launching a session or changing project or run state

### Requirement: Register each return with its worker

Factory SHALL assign each invocation its own `report.json` path under the
run's artifacts, as the sole stored report. It SHALL preserve the pinned
opening, raw output, observations and terminal outcome. Registration SHALL
hash the original report and bind it to the worker, run, assignment and
attempt. Reports SHALL remain claims, separate from captured checks.

#### Scenario: Write a report

- **WHEN** a Verifier writes its report
- **THEN** a JSON object with its verdict, omissions and findings is enough
- **AND** the Factory takes the candidate, inputs, check results and review identity from its own record of that review
- **AND** a Builder report can take any form

#### Scenario: Capture a successful dispatch

- **WHEN** the expected worker finishes successfully and leaves a report for its reserved invocation
- **THEN** Factory registers the bytes once at their assigned path without Coordinator transcription or file import
- **AND** registration checks the originating context, available producer identity and observations
- **AND** recording a Builder return does not integrate work, and an advisory Observer return grants no delivery approval

#### Scenario: Protect against stale and ambiguous returns

- **WHEN** launch or execution fails, the report is missing, a Verifier or Observer report is invalid, the return is ambiguous, observed settings disagree, or the invocation context is stale
- **THEN** available report bytes and diagnostics remain inspectable against the original invocation and Factory records the failure where ownership permits
- **AND** the result cannot grant approval or attach a report to another invocation
- **AND** stdout, a chat verdict and manually supplied bytes cannot substitute for the invocation's report file

#### Scenario: Review the integrated evidence

- **WHEN** Factory dispatches a delivery Verifier against an integrated candidate
- **THEN** its pinned opening identifies the applicable agreement, candidate and latest required check executions, with their outcomes and output paths
- **AND** only a current Verifier verdict on the review context that the Factory saved at dispatch is eligible for approval

#### Scenario: Completion rechecks an in-place report

- **WHEN** a registered Verifier report has been changed or removed before completion
- **THEN** Factory refuses completion using that report and identifies the integrity failure
- **AND** Factory retains the recorded hash and available evidence without creating a backup copy, reconstructing the bytes or accepting a substitute report

#### Scenario: Reissue a malformed or missing report

- **WHEN** a worker's turn has ended in an identifiable, reusable conversation and its report was malformed or missing
- **THEN** a correction can continue the conversation with a new invocation and report path
- **AND** earlier report files and their failed outcomes are preserved
