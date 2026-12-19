# Role model selection

## Purpose

Resolve and apply a runtime, concrete model ID and reasoning effort for each Factory role. Preserve the resolved settings across a bounded run and record runtime observations separately from requested settings.

## Requirements

### Requirement: Resolve launch settings independently for each Factory role

The Factory SHALL resolve a runtime, concrete model ID and effort per role
in this order.

1. Caller override at run start
2. Project default in `.agent/project.json`
3. Installation default
4. Shipped Factory default

Project and installation entries SHALL name a runtime. Inherit fields only
from entries for the selected runtime. The caller MAY override model or effort
independently. To switch runtime, the caller SHALL name a concrete model and
supply any unresolved effort.

#### Scenario: Override the Builder model for one run

- **WHEN** a project supplies distinct Builder and Verifier defaults and the user overrides only the Builder model for a new run
- **THEN** the Builder launch uses the override and the Builder's resolved effort
- **AND** the Verifier launch uses its own project defaults

#### Scenario: A project selects a different runtime from the installation

- **WHEN** the Builder project entry selects Codex and `gpt-6-luna`, the installation entry selects Claude Code at `xhigh`, and the shipped Codex effort is `high`
- **THEN** the Builder resolves to Codex with `gpt-6-luna` at `high`

#### Scenario: A caller overrides only effort

- **WHEN** a caller selects Builder effort medium for a Builder already resolved to Codex and gpt-6-luna
- **THEN** the launch uses the same runtime and model with medium effort

#### Scenario: A saved role entry omits its runtime

- **WHEN** a project or installation role entry sets a model or effort without naming a runtime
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

- **WHEN** the caller overrides the Builder model, the project sets the Verifier model, the installation sets the Coordinator effort and the Designer has no higher-precedence settings
- **THEN** those fields come from their respective layers and the Designer uses the shipped Factory entry

#### Scenario: Resume a run created before role settings existed

- **WHEN** the user resumes an earlier run record without saved role settings
- **THEN** its sessions keep their existing launch behaviour

### Requirement: Read installation defaults from the Factory checkout

The Factory SHALL ship a complete runtime, model and effort entry per role.
It SHALL load installation overrides from the absolute JSON path in
`neumannFactory.roleDefaultsFile` in the Factory checkout's local Git config.
An unset key SHALL leave the shipped defaults available.

#### Scenario: A new attachment uses the shipped settings

- **WHEN** a newly attached project resolves role settings without caller, project or installation overrides
- **THEN** the Designer, Coordinator, Builder and advisory Observer each resolve to Codex with `gpt-6.2-sol` at `high` effort
- **AND** the Verifier resolves to Claude Code with `claude-opus-5-5` at `high` effort

#### Scenario: An installation customises one role

- **WHEN** the installation JSON supplies only a Builder entry and the caller and project provide no overrides
- **THEN** the Builder uses the installation entry and the remaining roles use the shipped defaults
- **AND** removing the Git setting restores the shipped Builder entry for new runs

#### Scenario: An installation file cannot be loaded

- **WHEN** the configured installation JSON cannot be read or validated
- **THEN** resolution identifies the configuration error before launch

### Requirement: Apply settings before a fresh session starts

The Factory SHALL open fresh sessions in the selected runtime with the
requested model and effort. The settings SHALL be available before opening
a Designer or Coordinator chat. For manual launch, identify the role and
settings in the opening instructions. An automated Coordinator launch SHALL
apply the caller's settings and carry the caller's overrides into the run.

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

- **WHEN** the Coordinator invokes `neumann-factory --project PROJECT launch --run RUN --role verifier`
- **THEN** the Factory launches the pinned Claude Code Verifier with the saved model and effort without requiring either flag
- **AND** it captures the session identity and outcome without holding the Coordinator write lock or modifying run state
- **AND** the Coordinator can import the finished invocation with `checkpoint --session-capture` for the current assignment and attempt

#### Scenario: Reject a launch that contradicts the saved role

- **WHEN** the selected role belongs to Codex or an explicit model or effort conflicts with its saved Claude Code settings
- **THEN** `launch` refuses before starting Claude or creating a capture
- **AND** the run remains unchanged

### Requirement: Check the settings of an already-open Coordinator chat

Before starting a new interactive run from an open chat, the Factory SHALL
surface settings that differ or are unknown. The user may confirm and adopt
the chat's runtime, model ID and effort for the Coordinator alone. If the
user cannot confirm the settings, launch a fresh Coordinator. Record user
confirmation separately from runtime observations. On resume, use the
saved selection.

#### Scenario: An open chat uses a different Coordinator model

- **WHEN** the user assigns the Coordinator role to an open chat whose model differs from the resolved default
- **THEN** the Coordinator shows the difference before starting the run
- **AND** explicit adoption records the chat's settings as the caller override for the Coordinator, with the workers using their own settings

#### Scenario: The Coordinator chat cannot observe its effort

- **WHEN** an already-open chat cannot observe its effort and the user confirms the complete settings shown by the app
- **THEN** those settings become the Coordinator's caller override for the new run
- **AND** worker settings still resolve independently and the unavailable effort observation is marked unknown

#### Scenario: The user cannot confirm the open Coordinator's settings

- **WHEN** an already-open chat has an unknown setting the user cannot confirm
- **THEN** the Coordinator starts in a fresh chat with the intended settings

#### Scenario: An open chat cannot honour a saved Coordinator selection

- **WHEN** the user resumes a run from a chat that cannot establish or use the saved Coordinator settings
- **THEN** the run still requires the saved selection and the user is directed to open a suitable fresh Coordinator

### Requirement: Preserve selections across a bounded run

The Coordinator SHALL save the resolved run settings and their sources.
Fresh sessions for the same run SHALL use the saved runtime, model ID and
effort. Changing one of these selections SHALL require a new run.

#### Scenario: Defaults change before a repair

- **WHEN** a fresh Coordinator resumes a run and launches a Builder repair after the project or installation defaults have changed and any required reconciliation has completed
- **THEN** both launches use their respective saved run selections
- **AND** a subsequent new run resolves its choices using the current defaults

### Requirement: Make launch failures and observations visible

The Factory SHALL record requested and observed settings separately. Missing
observations stay unknown. A runtime-reported mismatch SHALL block the
role's result. If a launch cannot apply a setting, report the role, setting
and failure. Before a Designer chat opens, include its requested settings
in the launch instructions and use host evidence for observations.

#### Scenario: The runtime rejects an explicit Builder choice

- **WHEN** the runtime refuses the Builder model or reasoning effort requested for a dispatch
- **THEN** the launch record identifies the rejected selection and no substitute session starts automatically

#### Scenario: A saved model becomes unavailable before a repair

- **WHEN** the runtime refuses a saved Builder model on a repair attempt and the operator chooses a different model
- **THEN** the Coordinator accounts for any surviving workers and cancels the old run, preserving its settings and evidence
- **AND** the new run uses the replacement model and records the old run ID and reason for replacement in its start reason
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

- **WHEN** a caller requests Architect with `--run` or `--coordinator-open`
- **THEN** the helper refuses with direct launch guidance and leaves any saved run unchanged
