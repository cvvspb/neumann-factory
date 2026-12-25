# Role model selection

## Purpose

Resolve and apply a runtime, concrete model ID and reasoning effort for each Factory role. Preserve the resolved settings across a bounded run and record runtime observations separately from requested settings.

## Requirements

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
- **THEN** the evaluation's result shows the observed model and effort beside the requested ones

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
- **THEN** contributor tests and the bundled evaluation launcher use isolated settings for both lookup and startup
- **AND** evaluation still honours explicit caller choices

### Requirement: Delegate tool permissions to the runtime

The Factory SHALL leave tool availability, permission modes and sandbox policy
to the runtime for every role. It SHALL preserve role instructions and
coordination duties, apply the selected model and effort, and enforce the
existing evidence and session checks. It SHALL introduce no permission
settings, caller overrides or automatic approval bypasses.

#### Scenario: Dispatch any delivery role

- **WHEN** the Factory dispatches an implicit or explicit Claude Code role
- **THEN** it supplies no Factory tool lists, permission mode, role-specific MCP or browser restrictions, or permission bypass
- **AND** it retains unattended prompt handling with `--permission-prompts none`
- **AND** the CLI continues to reject `launch`, `--tools` and `--allowed-tools` before side effects

#### Scenario: Investigate with available tools

- **WHEN** a Verifier investigates the candidate
- **THEN** it may use available tools for independent diagnostics while its instructions require preserving the candidate, acceptance criteria, shared run state and evidence
- **AND** the existing review context remains available to the Verifier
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

- **WHEN** a Coordinator dispatches any Claude Code role
- **THEN** Factory omits `--safe-mode` and adds no substitute that disables the runtime's usual customisations
- **AND** it leaves the runtime's own safe-mode choice intact, including an inherited `CLAUDE_CODE_SAFE_MODE`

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

- **WHEN** a launcher such as the evaluation launcher resolves launch arguments with one-run overrides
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

### Requirement: Use the Claude subscription for every Claude Code session

The Factory SHALL open every Claude Code session with the user's subscription,
for worker turns and Observer reviews alike. It SHALL use Claude Code's normal
sign-in when there is one. Otherwise it SHALL accept a subscription token in
`CLAUDE_CODE_OAUTH_TOKEN`. It SHALL remove Anthropic API credentials, an
alternative API address and cloud provider switches from that session's
environment. It SHALL also remove the identity of the launching chat from every
agent session it opens.

#### Scenario: An API key is set in the terminal

- **WHEN** the environment holds an Anthropic API key or a Bedrock, Vertex or Foundry switch and the Factory opens a Claude Code session of any kind
- **THEN** the session receives none of them
- **AND** other environment settings pass through unchanged

#### Scenario: A token is set beside the normal sign-in

- **WHEN** Claude Code is signed in to a subscription and `CLAUDE_CODE_OAUTH_TOKEN` is set
- **THEN** the session uses the normal sign-in and does not receive the token

#### Scenario: Only a token is available

- **WHEN** Claude Code has no normal sign-in, `CLAUDE_CODE_OAUTH_TOKEN` is set and Claude Code reports that it would use that token with Anthropic
- **THEN** the session starts and receives the token
- **AND** it still receives no API key, alternative API address or cloud provider switch

#### Scenario: The subscription is signed out

- **WHEN** a worker turn would start Claude Code without a normal sign-in or an accepted token
- **THEN** no Claude Code session starts
- **AND** the worker turn records the sign-in problem

### Requirement: Load only the Factory package from the Factory folder

The Factory command, the trace command and the landing tool SHALL load
the `neumann_factory` package from the checkout that contains them. They SHALL
NOT load any other module from that checkout, so that no stray file there runs
before the Factory checks its own files.

#### Scenario: A stray file has the name of a standard-library module

- **WHEN** the Factory folder or `tools/` holds a file such as `hashlib.py` or `argparse.py` and one of these commands runs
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

#### Scenario: The search path names a Factory folder

- **WHEN** `PYTHONPATH` names the Factory folder or its `tools/` folder, by a relative or an absolute path, and that folder holds a stray module that Python does not load while it starts
- **THEN** each of these commands uses the standard library's module and the stray file does not run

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
- **AND** recording a Builder return does not integrate work

#### Scenario: Protect against stale and ambiguous returns

- **WHEN** launch or execution fails, the report is missing, a Verifier report is invalid, the return is ambiguous, or the invocation context is stale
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

### Requirement: Apply role settings before opening a session

The Factory SHALL open fresh sessions in the selected runtime with the
requested model and effort. The settings SHALL be available before opening
a Designer or Coordinator chat. For manual launch, identify the role and
settings in the opening instructions. An automated Coordinator launch SHALL
apply the caller’s settings and carry the caller’s overrides into the run.

#### Scenario: Open a Coordinator after design acceptance

- **WHEN** the user opens a fresh Coordinator from an accepted design handoff with an explicit Coordinator selection
- **THEN** the choice is applied at peer-chat launch or provided to the user for manual selection before the chat starts

#### Scenario: The evaluation driver launches a Coordinator

- **WHEN** an evaluation launcher supplies a Coordinator runtime, model and effort and explicit worker selections for an automated run
- **THEN** the launcher opens the Coordinator in the requested runtime and applies the requested model and effort through its launch controls
- **AND** the Coordinator saves the caller's choices when starting the run and dispatch uses those saved choices for workers unless the Coordinator names others

#### Scenario: Start a Designer directly

- **WHEN** the operator opens a Designer directly with an explicit role selection
- **THEN** the launch uses that choice, with manual selection instructions where the chat requires them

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

### Requirement: Run a worker turn in three steps

`dispatch` SHALL reserve a turn, run the worker and settle its return. Reserving and
settling SHALL hold the checkout lock and compare the checkout and the worker's inputs.
Running SHALL use only the turn's own folder, its settings and the worker locks. It
SHALL neither read nor change the run, and other commands SHALL be able to take the
checkout lock while the worker runs.

#### Scenario: Reserve a turn

- **WHEN** the Coordinator dispatches a worker and the checkout and inputs qualify for its role
- **THEN** the Factory writes the complete opening into the turn's folder and saves the reservation before the worker starts
- **AND** if the opening cannot be written, no turn is reserved and no worker starts

#### Scenario: The checkout changes during a review

- **WHEN** the checkout or the Verifier's inputs differ from the reservation when its return is settled
- **THEN** the report does not count, whether they changed before the worker started or while it ran
- **AND** the report and the captured output stay available

#### Scenario: The run ends before the return is settled

- **WHEN** the run is cancelled or replaced after a worker was reserved
- **THEN** no return of that worker is accepted by any run

#### Scenario: A later command settles the return

- **WHEN** a launcher could not settle a finished turn and the next delivery command does
- **THEN** that command applies the same comparisons and rules as the launcher

### Requirement: Repeat a sign-in check that timed out

If a check of the Claude Code sign-in times out before a worker turn or an
Observer review, the Factory SHALL repeat that check once.

#### Scenario: A sign-in check does not answer in time

- **WHEN** a check of the sign-in times out before a worker turn or an Observer review
- **THEN** the Factory repeats that check once with its own time limit and goes on with the answer
- **AND** if the second check times out too, no session starts and the problem is recorded
- **AND** any other answer or failure of a check is not repeated
