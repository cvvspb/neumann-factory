## REMOVED Requirements

### Requirement: Launch named Factory roles

**Reason**: Restated with the settings of one turn and without manual reconciliation.

**Migration**: See "Launch a worker role".

### Requirement: Recover or abandon an exact worker invocation

**Reason**: The Factory can check for itself if a worker still runs, so the Coordinator
no longer confirms it by hand.

**Migration**: See "Record a worker outcome that its launcher could not".

### Requirement: Preserve the Factory revision throughout delivery

**Reason**: A run no longer needs the exact version it started with.

**Migration**: See "Record each Factory version a run uses".

## MODIFIED Requirements

### Requirement: Load only the Factory package from the Factory folder

The Factory command, the bundled tracing plugin and the landing tool SHALL load
the `neumann_factory` package from the checkout that contains them. They SHALL
NOT load any other module from that checkout, so that no stray file there runs
before the Factory checks its own files.

#### Scenario: A stray file has the name of a standard-library module

- **WHEN** the Factory folder, `tracing/` or `tools/` holds a file such as `hashlib.py` or `argparse.py` and one of these commands runs
- **THEN** the command uses the standard library's module and the stray file does not run
- **AND** the same holds under `python -I`

#### Scenario: Python does not search the script's folder

- **WHEN** the command runs under `python -I` or with `PYTHONSAFEPATH` set
- **THEN** it still loads the package beside it

#### Scenario: Another Factory package is on the search path

- **WHEN** `PYTHONPATH` names a folder with a different `neumann_factory` package
- **THEN** the command loads the package beside it

#### Scenario: A planted module stands beside a module of the package

- **WHEN** the package folder holds a folder or compiled module with the name of one of its own modules, such as `role/` beside `role.py`
- **THEN** every command refuses and names it before any of its code runs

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
- **AND** the Coordinator saves the caller's choices when starting the run and dispatch uses those saved choices for workers unless the Coordinator names others

#### Scenario: Start a Designer directly or dispatch the advisory Observer

- **WHEN** the operator opens a Designer directly or dispatches an advisory Observer with an explicit role selection
- **THEN** the launch uses that role's choice, with manual selection instructions where required for the Designer chat

#### Scenario: A Codex Coordinator launches the shipped Claude Verifier

- **WHEN** the Codex Coordinator dispatches a Verifier saved with Claude Code
- **THEN** Factory starts the installed Claude Code CLI with the Verifier's saved settings and pinned opening
- **AND** the invocation captures a worker conversation identity distinct from the Coordinator

#### Scenario: Dispatch a worker with the saved runtime

- **WHEN** dispatch selects a worker with Codex or Claude Code settings
- **THEN** the Factory starts the corresponding installed CLI with that worker's requested model and effort and a pinned opening for the exact invocation
- **AND** it preserves available identity and terminal outcome without holding the Coordinator write lock for the lifetime of the worker
- **AND** it registers a validated return under the checkout lock for the originating run and attempt

#### Scenario: Reject a launch that contradicts the saved role

- **WHEN** the selected CLI is unavailable or cannot apply a requested launch setting
- **THEN** Factory reports the launch failure with the role and requested selection and retains available diagnostics
- **AND** dispatch starts neither a native Codex subagent nor a substitute runtime or model

### Requirement: Check the settings of an already-open Coordinator chat

An interactive Coordinator SHALL be able to start or resume a run in an
existing chat without a settings confirmation. The Factory SHALL retain
available runtime observations separately from the saved choices. Unknown
or differing Coordinator settings alone SHALL NOT block the run.

#### Scenario: An open chat uses a different Coordinator model

- **WHEN** an interactive Coordinator starts with a different model or unknown effort
- **THEN** the run can start without confirmation or a replacement chat
- **AND** reported observations are recorded and the chosen worker settings stay intact

#### Scenario: The Coordinator chat cannot observe its effort

- **WHEN** the chat reports its model and omits its reasoning effort
- **THEN** the recorded effort stays unknown and delivery can continue

#### Scenario: The user cannot confirm the open Coordinator's settings

- **WHEN** the user assigns the Coordinator role without any available settings
- **THEN** the Factory allows interactive startup without requesting confirmation

#### Scenario: An open chat cannot honour a saved Coordinator selection

- **WHEN** a returning Coordinator records a different model or effort
- **THEN** the difference alone does not prevent reporting, integration or completion with otherwise valid evidence
- **AND** a mismatch on a worker is shown and does not block that worker's result

#### Scenario: Compare controlled deliveries

- **WHEN** a model-matched evaluation observes a different Coordinator model or effort
- **THEN** the evaluation driver still reports the mismatch and rejects that comparison

### Requirement: Preserve selections across a bounded run

The Coordinator SHALL save the resolved run settings and their sources.
Fresh launches for the same run SHALL use the saved runtime, model ID and
effort. Observations from an existing interactive Coordinator chat do not
change the saved launch choices. A dispatch MAY name
other settings for one worker turn and SHALL leave the saved ones unchanged.

#### Scenario: Defaults change before a repair

- **WHEN** a fresh Coordinator resumes a run and launches a Builder repair after the project or user defaults have changed
- **THEN** both launches use their respective saved run selections
- **AND** a subsequent new run resolves its choices using the current defaults

#### Scenario: Choose other settings for one dispatch

- **WHEN** the Coordinator runs `dispatch` with `--model`, `--effort` or `--runtime`
- **THEN** the worker launches with those settings and the saved settings for the rest
- **AND** another runtime also needs `--model` and `--effort`, and an invalid choice is refused before launch
- **AND** the invocation records what was requested, and the next dispatch without these options uses the saved settings

### Requirement: Make launch failures and observations visible

The Factory SHALL record requested and automatically observed settings separately.
Dispatch requires no manual settings or failure registration. Missing observations
stay unknown. A mismatch reported by the runtime SHALL be shown and SHALL NOT
block the worker's result. If a launch cannot apply a setting, report the role, setting and failure.
Before a Designer chat opens, include its requested settings in the launch
instructions and use host evidence for observations.

#### Scenario: The runtime rejects an explicit Builder choice

- **WHEN** the runtime refuses the Builder model or reasoning effort requested for a dispatch
- **THEN** the launch record identifies the rejected selection and no substitute session starts automatically

#### Scenario: A saved model becomes unavailable before a repair

- **WHEN** the runtime refuses a saved Builder model on a repair attempt and the Coordinator chooses a different model
- **THEN** the Coordinator dispatches the Builder with that model in the same run
- **AND** the run keeps its saved settings, evidence and repair count

#### Scenario: The runtime reports the selected settings

- **WHEN** the runtime automatically supplies the saved model and effort to the Factory for a fresh role session
- **THEN** the run records those observations separately from the launch request

#### Scenario: The runtime reports a different model or effort

- **WHEN** the Verifier is launched with `claude-opus-5-5` at `high` and runtime evidence identifies a different model or effort
- **THEN** the dispatch result, session record and handoff show the requested and observed values
- **AND** an otherwise valid verdict counts

#### Scenario: The runtime omits the effective effort

- **WHEN** the runtime reports a model identity but no effort for a session with explicit settings
- **THEN** the session record includes the selected runtime, requested model and effort, reported model and unknown observed effort

#### Scenario: Show the Verifier at completion

- **WHEN** a run completes
- **THEN** the result shows the requested and observed settings of the Verifier whose review it relies on, with any difference between them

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
- **AND** Factory leaves older report files in place and keeps their recorded hashes and captures separately identifiable, including when tracing is enabled
- **AND** stale, mismatched or ambiguous returns cannot replace the current decision or authorize completion

#### Scenario: Handle an unavailable or unreliable conversation

- **WHEN** no usable conversation can be resumed, its context is exhausted or unreliable, or the Coordinator requests a fresh reviewer
- **THEN** Factory uses the requested settings and the latest accepted inputs, outstanding findings and evidence for the fresh review
- **AND** a fresh Verifier receives the initial review opening, including when a resume refusal triggered the fresh launch
- **AND** automatic fallback after a resume refusal requires a definite pre-start refusal for the addressed conversation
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
- **AND** automatic fallback requires a definite pre-start refusal of the requested continuation

#### Scenario: Keep the provenance of continued work

- **WHEN** a Builder continues after a prior assignment, attempt or invocation
- **THEN** an earlier report cannot count as the return of the current invocation
- **AND** delayed or ambiguous returns cannot supersede the current attempt and a later command cannot register a return twice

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

- **WHEN** launch or execution fails, the report is missing, a Verifier or Observer report is invalid, the return is ambiguous, or the invocation context is stale
- **THEN** available report bytes and diagnostics remain inspectable against the original invocation and Factory records the failure where ownership permits
- **AND** the result cannot grant approval or attach a report to another invocation
- **AND** stdout, a chat verdict and manually supplied bytes cannot substitute for the invocation's report file

#### Scenario: Review the integrated evidence

- **WHEN** Factory dispatches a delivery Verifier against an integrated candidate
- **THEN** its pinned opening identifies the applicable agreement with its amendments, configuration changes, candidate and latest required check executions, with their outcomes and output paths
- **AND** only a current Verifier verdict on the review context that the Factory saved at dispatch is eligible for approval

#### Scenario: Completion rechecks an in-place report

- **WHEN** a registered Verifier report has been changed or removed before completion
- **THEN** Factory refuses completion using that report and identifies the integrity failure
- **AND** Factory retains the recorded hash and available evidence without creating a backup copy, reconstructing the bytes or accepting a substitute report

#### Scenario: Reissue a malformed or missing report

- **WHEN** a worker's turn has ended in an identifiable, reusable conversation and its report was malformed or missing
- **THEN** a correction can continue the conversation with a new invocation and report path
- **AND** earlier report files and their failed outcomes are preserved

#### Scenario: Review work committed before the run started

- **WHEN** the feature branch had commits before `start` and Factory supplies `review.diff`
- **THEN** the diff covers every change since the branch left local `main`, up to the reviewed candidate
- **AND** it starts at the run's starting commit when the work is on `main` itself or shares no history with a local `main`

## ADDED Requirements

### Requirement: Launch a worker role

`dispatch` SHALL launch only Builder, Verifier and the in-run advisory Observer.
It SHALL accept a role, a brief and the settings of this turn. It SHALL supply
the pinned role instructions, agreement with its amendments, current assignment
and applicable review and check references. It SHALL record the available
Coordinator context and keep invocation and conversation identities distinct.
Each conversation SHALL have at most one unresolved turn.

#### Scenario: Select a default or explicit role

- **WHEN** the Coordinator omits the role during building or verifying
- **THEN** Factory selects Builder or Verifier respectively
- **AND** an explicit Builder or Verifier role requests a fresh conversation, and an explicit Observer role starts a fresh advisory investigation

#### Scenario: Request a review while a check fails

- **WHEN** the Coordinator dispatches a Verifier during verification with a failed or missing required check
- **THEN** the Verifier starts and its opening shows the latest result of each required check
- **AND** no verdict permits completion until every required check passes and a current review covers those results

#### Scenario: Refuse conflicting launch inputs

- **WHEN** a caller requests a non-worker role or names an invalid model or effort
- **THEN** the CLI refuses before launching, creating a capture or mutating state

#### Scenario: Use the current dispatch context

- **WHEN** a different Coordinator thread dispatches a worker after resumption
- **THEN** dispatch uses the current unambiguous thread and available turn for correlation
- **AND** a missing thread neither blocks a valid launch nor causes an earlier thread to be attributed to it

#### Scenario: Continue an identifiable conversation

- **WHEN** Factory considers continuing a worker conversation
- **THEN** it continues only if the session identity is known and the latest invocation used the same requested settings and has a trustworthy, recorded terminal outcome suitable for continuation

#### Scenario: A conversation has an outstanding or lost turn

- **WHEN** the latest invocation of a conversation is still running or was lost
- **THEN** Factory sends no other turn to that conversation and selects no older invocation as the continuation point
- **AND** a dispatch after a lost turn starts a fresh conversation

#### Scenario: A resumed conversation is definitely unavailable

- **WHEN** the CLI definitively refuses the addressed conversation before starting the requested turn
- **THEN** Factory retains the refusal under the original invocation and starts fresh with the same requested settings, a distinct invocation ID, a rebuilt opening and a new report path

### Requirement: Record a worker outcome that its launcher could not

The next delivery command SHALL record the outcome of a worker that ended
without its launcher recording it. The Factory SHALL determine from its own
lock and capture if the worker still runs, finished or stopped, and SHALL ask
for no confirmation. It SHALL launch no worker for this. Ordinary `resume`
SHALL show the invocation and its outcome without recording it. A Coordinator
takeover SHALL NOT make a worker's report stale.

#### Scenario: The worker finished

- **WHEN** a worker finished but its launcher could not record the return, and the Coordinator runs the next dispatch, integration, repair, amendment or completion
- **THEN** that command first validates the saved capture and report and registers the report, or records why it does not count
- **AND** a report that is missing, invalid, altered or stale is recorded as a failure with its available artifacts
- **AND** each return is recorded once and cannot change a newer decision

#### Scenario: The worker stopped without a result

- **WHEN** an invocation's process has ended and left no trustworthy outcome, even if a report file exists
- **THEN** the next of these commands records the invocation as lost and keeps its files
- **AND** a delayed result cannot register for it or restore an earlier Verifier approval

#### Scenario: The worker still runs

- **WHEN** the worker of an unrecorded invocation is still running
- **THEN** the Factory keeps the invocation and starts no second turn in that conversation and no second Builder
- **AND** initial integration refuses while it is a Builder, and completion does not rely on a review that a running Verifier replaces

#### Scenario: Take over while a worker runs

- **WHEN** a different Coordinator takes over the run before a worker returns
- **THEN** the dispatch that launched the worker still records its return, and a qualifying report counts
- **AND** a displaced Coordinator cannot record outcomes with a later command

### Requirement: Record each Factory version a run uses

A saved run SHALL keep the Factory revision and role instructions it started
with. Any committed Factory version MAY continue it, and the run SHALL record
each version that changes it. A Factory with uncommitted changes to its own
files SHALL refuse to change a run other than by cancelling it.

#### Scenario: Update the installation with a run in progress

- **GIVEN** a run started at Factory revision B
- **WHEN** local main advances to C or the operator changes the installation policy
- **THEN** the installation at C continues the run with its saved settings and role instructions
- **AND** the run status and handoff list B and C, and inspecting the run alone records nothing

#### Scenario: The Factory has uncommitted changes

- **WHEN** the executable or a module of the running Factory differs from its own commit
- **THEN** delivery commands refuse and name the changed files, and `resume` shows the problem
- **AND** the Coordinator can still cancel the run

#### Scenario: The Factory is not a Git checkout

- **WHEN** a copy of the Factory outside Git runs a delivery command
- **THEN** it can continue only a run that started with the same Factory files
