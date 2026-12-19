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
- **AND** the Coordinator saves the caller's choices when starting the run and uses the saved selections for its worker launches

#### Scenario: Start a Designer directly or dispatch the advisory Observer

- **WHEN** the operator opens a Designer directly or dispatches an advisory Observer with an explicit role selection
- **THEN** the launch uses that role's choice, with manual selection instructions where required for the Designer chat

#### Scenario: A Codex Coordinator launches the shipped Claude Verifier

- **WHEN** the Coordinator invokes `neumann-factory --project PROJECT dispatch --role verifier`
- **THEN** the Factory launches the pinned Claude Code Verifier with the saved model and effort from the run
- **AND** it captures the session identity and outcome without holding the Coordinator write lock for the lifetime of the worker
- **AND** the Factory records the finished invocation and validated return for the originating run and attempt automatically under the checkout lock

#### Scenario: Reject a launch that contradicts the saved role

- **WHEN** the selected role belongs to Codex
- **THEN** `dispatch` refuses before starting Claude or creating a capture
- **AND** the run remains unchanged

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

The Factory SHALL record requested and automatically observed settings separately. Native workers need no manual settings or failure registration. Missing
observations stay unknown. A runtime-reported mismatch for a worker SHALL block
that worker's result. If a launch cannot apply a setting, report the role, setting
and failure. Before a Designer chat opens, include its requested settings
in the launch instructions and use host evidence for observations.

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

A fresh `dispatch` SHALL select a named delivery role and use its saved model
and effort when configured. It SHALL obtain available Coordinator context
automatically at dispatch, preserve worker identity and enforce observed
settings. It SHALL reject `--role worker`, `--model`, `--effort` and
`--coordinator-chat-id`.

#### Scenario: Select a default or explicit role

- **WHEN** the Coordinator omits the role during building or during verifying with all required checks passing
- **THEN** the Factory selects Builder or Verifier respectively and applies the saved runtime checks
- **AND** the Coordinator can explicitly select a named Factory role such as Observer

#### Scenario: No default role applies

- **WHEN** the Coordinator requests default dispatch during verification with a failed or missing required check
- **THEN** the helper refuses before creating a capture or starting Claude and suggests retrying integration or naming a role for investigation

#### Scenario: Remove redundant inputs

- **WHEN** a caller requests a generic worker or supplies a removed dispatch flag even with a matching value
- **THEN** the helper rejects the invocation without dispatch or capture

#### Scenario: Use the current dispatch context

- **WHEN** a different Coordinator thread dispatches a worker after resumption
- **THEN** the dispatch uses the current unambiguous thread and available turn for correlation
- **AND** a missing thread does not block a valid launch or cause an earlier thread to be attributed to it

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

The Factory SHALL keep native reports and Factory dispatches bound to their
actual role and originating assignment attempt. It SHALL preserve the
difference between observations, claims and captured checks. The public
interface SHALL omit manual session registration, capture paths, settings,
launch failures and duplicate producer or role options.

#### Scenario: Import an external worker return

- **WHEN** the Coordinator supplies `report ROLE FILE [--session-id ID]` for a builder, verifier or observer, or a native Builder report on integrate
- **THEN** the Factory records the report together with available identity, without requiring advance registration or a separate report-producer flag
- **AND** conflicting IDs, known stale sessions or wrong attempts cannot be accepted, and reports cannot bypass a failed or mismatched producer
- **AND** the Coordinator must obtain a fresh native verdict for the current integration and checks, and the Factory still verifies its evidence and known provenance

#### Scenario: Capture a successful dispatch

- **WHEN** a Factory-dispatched reporting worker returns
- **THEN** the helper preserves the invocation, raw output and available observations, associates the unambiguous final result with its exact session and registers it once without another command
- **AND** Builder and Observer returns retain their own formats, and a Verifier must supply a single valid JSON verdict for the current pinned commit, agreement and required evidence
- **AND** recording a Builder return alone does not integrate it and recording a Verifier verdict alone does not complete delivery

#### Scenario: Protect against stale and ambiguous returns

- **WHEN** a launch fails, output is ambiguous or malformed, the worker has a known settings mismatch, or the active run, assignment, attempt or applicable verification context changed during dispatch
- **THEN** the failure or stale outcome and original evidence remain inspectable without granting approval or attaching the return to another run
- **AND** the Coordinator can safely recover a completed capture after interruption using its identity without guessing the latest worker, duplicating the return or accepting inconsistent report bytes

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
