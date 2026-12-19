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
- **AND** it captures the session identity and outcome without holding the Coordinator write lock or modifying run state
- **AND** the Coordinator can import the finished invocation with `checkpoint --session-capture` for the current assignment and attempt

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
- **THEN** the difference alone does not prevent checkpoints, checks or completion with otherwise valid evidence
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

- **WHEN** a fresh Coordinator resumes a run and launches a Builder repair after the project or user defaults have changed and any required reconciliation has completed
- **THEN** both launches use their respective saved run selections
- **AND** a subsequent new run resolves its choices using the current defaults

### Requirement: Make launch failures and observations visible

The Factory SHALL record requested and observed settings separately. Missing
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

- **WHEN** the runtime reports the saved model and effort for a fresh role session
- **THEN** the run records those observations separately from the launch request

#### Scenario: The runtime reports a different model or effort

- **WHEN** the Verifier is launched with `claude-opus-5-5` at `high` and runtime evidence identifies a different model or effort
- **THEN** the session record shows the requested and observed values and the Verifier result is blocked

#### Scenario: The runtime omits the effective effort

- **WHEN** the runtime reports a model identity but no effort for a session with explicit settings
- **THEN** the session record includes the selected runtime, requested model and effort, reported model and unknown observed effort

### Requirement: Resolve Explorer independently of a delivery run

The Factory SHALL support `role-settings --role explorer` before opening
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
- **AND** a request to resolve Explorer from a saved run is refused with guidance to open it directly

### Requirement: Select a Factory revision for fresh sessions

For fresh role resolution and new runs, the Factory SHALL honour an installation-local `neumannFactory.versionPolicy=latest` by selecting the full commit of its local `refs/heads/main`. Without this setting, the Factory SHALL retain the existing attached project pin and unattached lookup behaviour. Selection SHALL leave project files unchanged and require no network access.

#### Scenario: Use a new role without repinning

- **GIVEN** a project pinned to A and a Factory installation with the latest policy and local main at B
- **WHEN** the operator resolves Explorer, Designer or Coordinator for a fresh session
- **THEN** the selected framework revision is B and the project's stored pin remains A
- **AND** a new run started with that Coordinator selection records and snapshots B

#### Scenario: Return to the default

- **WHEN** the operator removes the local setting
- **THEN** fresh lookups use the project pin for attached projects and committed Factory HEAD for unattached projects

#### Scenario: Local main advances during launch

- **WHEN** a Coordinator was selected at B and the effective Factory revision becomes C before start
- **THEN** start refuses the stale selection before creating a run and directs the caller to resolve again

#### Scenario: The requested revision cannot be used

- **WHEN** the policy is invalid or ambiguous, local main is unavailable under latest, or the executing helper differs from the selected commit
- **THEN** the helper explains the failure without silently substituting a different revision

### Requirement: Preserve the Factory revision throughout delivery

A saved run SHALL keep its recorded Factory revision for subsequent role lookups, resume, reconciliation, verification and completion. Existing checks on helper identity and changes to project inputs SHALL remain effective.

#### Scenario: Update the installation with a run in progress

- **GIVEN** a run started at Factory revision B
- **WHEN** local main advances to C or the operator changes the installation policy
- **THEN** the run continues against B using a matching helper and its saved settings
- **AND** reconciling a project change does not switch the run to C or back to an older project pin
- **AND** existing runs created before the policy was introduced retain their recorded revision

### Requirement: Resolve Architect independently of delivery

The Factory SHALL support `role-settings --role architect` with its own
settings, existing precedence, validation, revision selection and launch
arguments. Only an explicit direct lookup SHALL select Architect. Delivery
preflight, snapshots, worker dispatch, checkpoints, resume and evaluation
SHALL retain their existing role sets.

#### Scenario: Review an unattached project

- **WHEN** a caller resolves Architect without a project attachment
- **THEN** only Architect's settings, sources and arguments are returned alongside the selected revision
- **AND** the lookup leaves the project untouched

#### Scenario: Override Architect alone

- **WHEN** a caller overrides Architect's effort
- **THEN** the applicable model and runtime are retained and Explorer and delivery selections are unchanged

#### Scenario: Refuse a run-based review

- **WHEN** a caller requests Architect with `--run`
- **THEN** the helper refuses with direct launch guidance and leaves any saved run unchanged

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

### Requirement: Pass one resolved selection to start

The Factory SHALL accept one optional `start --role-settings FILE` containing
the output of `role-settings --role coordinator`. It SHALL recover and validate
caller overrides from caller-sourced fields, apply current defaults and
reject malformed or stale selections before run creation. It SHALL reject
the former `start --role-overrides` and `start --coordinator-selection`.

#### Scenario: Launch with a one-run override

- **WHEN** the caller uses `role-settings --role coordinator --overrides FILE` to change only Builder effort and then removes the original override file
- **THEN** the Coordinator can start with just the generated selection as role input and save the same effective choices and sources for all delivery roles
- **AND** the evaluation driver passes only the selection as role input to start and retains the selected settings for launch

#### Scenario: Detect a stale or malformed selection

- **WHEN** the Factory revision, effective role settings or Coordinator launch arguments differ from the supplied selection, or its role or per-field source data is invalid
- **THEN** start refuses before creating a run
- **AND** a raw overrides document cannot be used as a resolved selection

#### Scenario: Use an existing chat

- **WHEN** the Coordinator starts without a role selection
- **THEN** the Factory resolves the current defaults without requiring a file
- **AND** an existing chat can also supply a resolved selection for a one-run override without enforcing the chat's observed settings

### Requirement: Capture initial Coordinator identity automatically

At `start` the Factory SHALL record the available Coordinator runtime, session
and thread IDs from unambiguous runtime environment data. Missing or ambiguous
observations SHALL stay unknown without blocking delivery. The Factory SHALL
preserve requested settings separately and reject `--session-id`, `--runtime`,
`--model` and `--effort` on `start` only.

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
- **AND** checkpoint session recording, worker enforcement and controlled evaluation continue to operate

### Requirement: Launch only named Factory roles

A fresh `dispatch` SHALL select a named delivery role and use its saved model
and effort when configured. It SHALL obtain available Coordinator context
automatically at dispatch, preserve worker identity and enforce observed
settings. It SHALL reject `--role worker`, `--model`, `--effort` and
`--coordinator-chat-id`.

#### Scenario: Select a default or explicit role

- **WHEN** the Coordinator omits the role during building or verifying
- **THEN** the Factory selects Builder or Verifier respectively and applies the saved runtime checks
- **AND** the Coordinator can explicitly select a named Factory role such as Observer

#### Scenario: No default role applies

- **WHEN** the Coordinator requests a fresh dispatch while blocked without a role
- **THEN** the helper asks for a named Factory role and refuses before creating a capture or starting Claude

#### Scenario: Remove redundant inputs

- **WHEN** a caller requests a generic worker or supplies a removed dispatch flag even with a matching value
- **THEN** the helper rejects the invocation without dispatch or capture

#### Scenario: Use the current dispatch context

- **WHEN** a different Coordinator thread dispatches a worker after resumption
- **THEN** the dispatch uses the current unambiguous thread and available turn for correlation
- **AND** a missing thread does not block a valid launch or cause an earlier thread to be attributed to it

### Requirement: Choose access from the resolved role

The Factory SHALL use built-in role defaults when preparing a fresh dispatch.
The CLI SHALL reject the former `launch` command and the Factory options
`--tools` and `--allowed-tools`. It SHALL provide no new permission settings
or caller overrides. It SHALL use the runtime's permission controls and
respect tighter host restrictions. Role instructions SHALL distinguish
permitted duties from restrictions the runtime can enforce.

#### Scenario: Verify or observe without manual permissions

- **WHEN** the Coordinator invokes `neumann-factory dispatch` in verifying with the shipped Verifier or explicitly dispatches a Claude Code Observer
- **THEN** the selected role can read and search the project, inspect relevant changes, accepted inputs, pinned instructions and captured evidence
- **AND** the Factory grants read-only access with no general-purpose writable shell, edits to the candidate or run state, or automatic grants to unrelated files
- **AND** additional authoritative checks remain the Coordinator's responsibility

#### Scenario: Implement and diagnose in the workspace

- **WHEN** a Claude Code Builder is selected by phase or explicit role
- **THEN** the Builder receives workspace development access to read, search, edit, create files and run local builds, tests and diagnostics within runtime restrictions
- **AND** diagnostic results remain worker claims and the Coordinator owns integration and recorded checks

#### Scenario: Support design and coordination

- **WHEN** the Factory dispatches a Designer or Coordinator in Claude Code
- **THEN** Designer receives workspace access for specifications, validation and the agreed local Git workflow
- **AND** Coordinator receives access for the Factory lifecycle, delegated work, checks and authorised local integration
- **AND** no role gets blanket approval to bypass host restrictions, publish to a remote or deploy

#### Scenario: Use native sessions

- **WHEN** a role is opened through the native host
- **THEN** guidance describes equivalent access for that role and keeps Explorer and Architect read-only by default and outside run dispatch
- **AND** the Factory does not claim to enforce permissions for a session it does not control

#### Scenario: Reject obsolete interfaces and preserve tracing

- **WHEN** a caller uses the former subcommand or either removed tool option
- **THEN** the helper refuses before starting a worker, creating a capture or publishing a trace
- **AND** valid `dispatch` trace retries use the existing saved capture without creating a worker or applying fresh permissions
