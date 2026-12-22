# Role model selection

## Purpose

Resolve and apply a runtime, concrete model ID and reasoning effort for each Factory role. Preserve the resolved settings across a bounded run and record runtime observations separately from requested settings.

## Requirements

### Requirement: Resolve launch settings independently for each Factory role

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

#### Scenario: Resume a run created before role settings existed

- **WHEN** the user resumes an earlier run record without saved role settings
- **THEN** its sessions keep their existing launch behaviour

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
- **AND** a mismatch on a worker still blocks that worker's result

#### Scenario: Compare controlled deliveries

- **WHEN** a model-matched evaluation observes a different Coordinator model or effort
- **THEN** the evaluation driver still reports the mismatch and rejects that comparison

### Requirement: Preserve selections across a bounded run

The Coordinator SHALL save the resolved run settings and their sources.
Fresh launches for the same run SHALL use the saved runtime, model ID and
effort. Observations from an existing interactive Coordinator chat do not
change the saved launch choices. Changing one of these selections SHALL require a new run.

#### Scenario: Defaults change before a repair

- **WHEN** a fresh Coordinator resumes a run and launches a Builder repair after the project or user defaults have changed
- **THEN** both launches use their respective saved run selections
- **AND** a subsequent new run resolves its choices using the current defaults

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

### Requirement: Resolve Explorer independently of a delivery run

The Factory SHALL support `roles explorer` before opening
an Explorer chat, using the existing runtime, model and effort precedence,
validation, pin and launch rules. Explorer SHALL have its own configurable
entry. It SHALL remain outside the roles stored or dispatched by delivery.

#### Scenario: Explore an unattached checkout

- **WHEN** the caller resolves Explorer for a Git project without Factory configuration or overrides
- **THEN** the result includes the shipped Explorer runtime, concrete model, effort, sources and launch arguments
- **AND** no attachment or run is created

#### Scenario: Override only Explorer's effort

- **WHEN** a caller overrides only Explorer's effort in a project with an Explorer default
- **THEN** the selection retains the applicable runtime and model and uses the requested effort for this launch
- **AND** neither the saved defaults nor the Designer's launch changes

#### Scenario: Keep delivery independent of exploration

- **WHEN** a Coordinator starts or resumes a run after Explorer becomes available
- **THEN** the delivery role set, snapshots, preflight and resume behaviour remain compatible with existing runs
- **AND** `roles explorer` resolves fresh settings independently of any saved run

### Requirement: Select a Factory revision for fresh sessions

For fresh role resolution and new runs, the Factory SHALL honour an installation-local `neumannFactory.versionPolicy=latest` by selecting the full commit of its local `refs/heads/main`. Without this setting, the Factory SHALL retain the existing attached project pin and unattached lookup behaviour. Selection SHALL leave project files unchanged and require no network access.

#### Scenario: Use a new role without repinning

- **GIVEN** a project pinned to A and a Factory installation with the latest policy and local main at B
- **WHEN** the operator resolves Explorer, Designer or Coordinator for a fresh session
- **THEN** the selected framework revision is B and the project's stored pin remains A
- **AND** a new run started while B is still selected records and snapshots B

#### Scenario: Return to the default

- **WHEN** the operator removes the local setting
- **THEN** fresh lookups use the project pin for attached projects and committed Factory HEAD for unattached projects

#### Scenario: Local main advances during launch

- **WHEN** a Coordinator was selected at B and the effective Factory revision becomes C before start
- **THEN** start selects and snapshots C with a matching helper, independently of the earlier lookup
- **AND** a helper that does not match C still fails the revision check before creating a run

#### Scenario: The requested revision cannot be used

- **WHEN** the policy is invalid or ambiguous, local main is unavailable under latest, or the executing helper differs from the selected commit
- **THEN** the helper explains the failure without silently substituting a different revision

### Requirement: Preserve the Factory revision throughout delivery

A saved run SHALL keep its recorded Factory revision for subsequent launches within that run, resume, integration, verification and completion. Existing checks on helper identity and changes to project inputs SHALL remain effective.

#### Scenario: Update the installation with a run in progress

- **GIVEN** a run started at Factory revision B
- **WHEN** local main advances to C or the operator changes the installation policy
- **THEN** the run continues against B using a matching helper and its saved settings
- **AND** integrating a project change does not switch the run to C or back to an older project pin
- **AND** existing runs created before the policy was introduced retain their recorded revision

### Requirement: Resolve Architect independently of delivery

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

#### Scenario: Refuse a run-based review

- **WHEN** a caller requests `roles architect --run ID`
- **THEN** the CLI rejects the removed option and leaves the saved run unchanged

#### Scenario: Review a checkout with a saved run

- **WHEN** a caller requests `roles architect` in a checkout with a saved run
- **THEN** the helper resolves fresh Architect settings and leaves the saved run unchanged

### Requirement: Read user role defaults from the home directory

The Factory SHALL ship complete role defaults and read the optional
`~/.config/neumann-factory/role-defaults.json` for fresh role lookups and
new runs. No Git setting or additional path selection SHALL be required.
Once a run starts, it SHALL use its saved choices.

#### Scenario: No personal file

- **WHEN** the conventional file is absent and no higher layer supplies a role
- **THEN** the Factory uses its shipped defaults without creating files

#### Scenario: Share preferences across clones

- **WHEN** two Factory clones resolve the same user file with no higher-priority overrides
- **THEN** both apply the user's settings for the named roles, report the user source and inherit remaining fields from matching runtimes
- **AND** editing or removing the file affects fresh lookups and new runs without changing saved selections

#### Scenario: Invalid user file

- **WHEN** the file exists but cannot be read or validated
- **THEN** fresh resolution fails before launch with a diagnostic identifying the file

#### Scenario: Isolate automated checks and delivery evaluations

- **WHEN** personal preferences exist on the host
- **THEN** contributor tests and the bundled evaluation driver use isolated settings for both lookup and startup
- **AND** evaluation still honours explicit caller choices and frozen settings

### Requirement: Capture initial Coordinator identity automatically

At `start` the Factory SHALL record the available Coordinator runtime, session
and thread IDs from unambiguous runtime environment data. Missing or ambiguous
observations SHALL stay unknown without blocking delivery. The Factory SHALL
preserve requested settings separately and reject `--session-id`, `--runtime`,
`--model` and `--effort` on `start`.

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

#### Scenario: Reject manual start observations

- **WHEN** a caller passes any removed flag to start
- **THEN** the helper refuses before creating a run
- **AND** automatic capture, external report submission, worker enforcement and controlled evaluation continue to operate

### Requirement: Launch only named Factory roles

A launching `dispatch [--role ROLE] [--brief FILE]` SHALL accept only Builder,
Verifier and the in-run advisory Observer. It SHALL use the saved role
settings, pinned role instructions, original agreement, current assignment and
applicable review and check references. It SHALL automatically obtain available
Coordinator context and preserve distinct invocation and conversation identities.
Each conversation SHALL have at most one unresolved turn.

#### Scenario: Select a default or explicit role

- **WHEN** the Coordinator omits the role during building or during verifying with all required checks passing
- **THEN** Factory selects Builder or Verifier respectively
- **AND** an explicit Builder or Verifier role requests a fresh conversation, and an explicit Observer role starts a fresh advisory investigation

#### Scenario: No default role applies

- **WHEN** the Coordinator requests default dispatch during verification with a failed or missing required check
- **THEN** the helper refuses before creating a capture or starting a worker and suggests retrying integration or dispatching an advisory Observer for diagnosis

#### Scenario: Remove redundant inputs

- **WHEN** a caller requests a non-worker role, uses a removed dispatch flag, mixes `dispatch --recover ID` or `dispatch --abandon ID` with launch options or each other, invokes `report`, or supplies manual report arguments to `integrate`
- **THEN** the CLI refuses before launching, creating a capture, mutating state or executing checks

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

### Requirement: Delegate tool permissions to the runtime

The Factory SHALL leave tool availability, permission modes and sandbox policy
to the runtime for every role. It SHALL preserve role instructions and
coordination duties, apply the selected model and effort, and enforce the
existing evidence and session checks. It SHALL introduce no permission
settings, caller overrides or automatic approval bypasses.

#### Scenario: Dispatch any delivery role

- **WHEN** the Factory dispatches an implicit or explicit Claude Code role
- **THEN** it supplies no Factory tool lists, permission mode, role-specific MCP or browser restrictions, or permission bypass
- **AND** it retains unattended prompt handling with `--permission-prompts none` and the existing explicitly selected native tracing startup
- **AND** the CLI continues to reject `launch`, `--tools` and `--allowed-tools` before side effects

#### Scenario: Investigate with available tools

- **WHEN** a Verifier investigates the candidate
- **THEN** it may use available tools for independent diagnostics while its instructions require preserving the candidate, acceptance criteria, shared run state and evidence
- **AND** the existing review context remains available to Verifier and Observer
- **AND** diagnostics do not replace captured checks or grant permission to repair the candidate

#### Scenario: A runtime refuses access

- **WHEN** a required action or source is unavailable
- **THEN** role guidance requires the agent to report the limitation and continue independent work without silently escalating access
- **AND** missing mandatory evidence prevents a passing verification

#### Scenario: Use a native host

- **WHEN** an operator opens a Factory role directly, including Explorer or Architect
- **THEN** instructions describe its duties and leave technical access decisions to the host without claiming Factory enforcement
- **AND** controlled evaluation retains its independent isolation requirements

#### Scenario: Ordinary Claude Code startup

- **WHEN** a Coordinator dispatches any Claude Code role without a selected native tracing plugin
- **THEN** Factory omits `--safe-mode` and adds no substitute that disables the runtime's usual customisations
- **AND** it leaves the runtime's own safe-mode choice intact, including an inherited `CLAUDE_CODE_SAFE_MODE`
- **AND** this applies with Factory tracing off, in metadata mode and when tracing preparation fails

### Requirement: Look up role settings with an optional positional role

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

#### Scenario: Reject obsolete or invalid lookups

- **WHEN** a caller uses the former `role-settings` command, `roles --role ROLE`, `roles --run ID`, an unknown role or multiple positional roles
- **THEN** the CLI reports a usage error without launching a session or changing project or run state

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

- **WHEN** a caller supplies an unreadable or invalid overrides file, a resolved selection as overrides, or a removed startup flag such as `--role-settings`, `--role-overrides` or `--coordinator-selection`
- **THEN** startup refuses before creating a run

### Requirement: Associate returns with their worker automatically

Factory SHALL assign each invocation its own `report.json` path under the
run's artifacts. The worker SHALL write one role-appropriate JSON object there.
Factory SHALL preserve the pinned opening, raw output, available observations
and terminal outcome. Registration SHALL reference and hash the original
report and bind it to the worker, run, assignment and attempt. The assigned
file SHALL be the sole stored report. Reports SHALL remain claims and
configured check captures SHALL remain separate.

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

### Requirement: Use the Claude subscription for every Claude Code session

The Factory SHALL open every Claude Code session with the user's subscription:
worker turns, Observer reviews, approved Observer handoffs and feedback chats.
It SHALL remove Anthropic API credentials, an alternative API address and
cloud provider switches from that session's environment. It SHALL also remove
the identity of the launching chat from every agent session it opens.

#### Scenario: An API key is set in the terminal

- **WHEN** the environment holds an Anthropic API key or a Bedrock, Vertex or Foundry switch and the Factory opens a Claude Code session of any kind
- **THEN** the session receives none of them
- **AND** other environment settings pass through unchanged

#### Scenario: The subscription is signed out

- **WHEN** a worker turn or an approved handoff would start Claude Code without a subscription sign-in
- **THEN** no Claude Code session starts
- **AND** the worker turn records the sign-in problem, and the handoff becomes available for manual opening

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
