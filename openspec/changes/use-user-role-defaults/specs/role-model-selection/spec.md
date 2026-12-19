## MODIFIED Requirements

### Requirement: Resolve launch settings independently for each Factory role

The Factory SHALL resolve a runtime, concrete model ID and effort per role
in this order.

1. Caller override at run start
2. Project default in `.agent/project.json`
3. User default in `~/.config/neumann-factory/role-defaults.json`
4. Shipped Factory default

Project and user entries SHALL name a runtime. Inherit fields only
from entries for the selected runtime. The caller MAY override model or effort
independently. To switch runtime, the caller SHALL name a concrete model and
supply any unresolved effort.

#### Scenario: Override the Builder model for one run

- **WHEN** a project supplies distinct Builder and Verifier defaults and the user overrides only the Builder model for a new run
- **THEN** the Builder launch uses the override and the Builder's resolved effort
- **AND** the Verifier launch uses its own project defaults

#### Scenario: A project selects a different runtime from the installation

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

## REMOVED Requirements

### Requirement: Read installation defaults from the Factory checkout

**Reason**: Personal role preferences should follow the user across Factory clones.
**Migration**: Place the JSON file at `~/.config/neumann-factory/role-defaults.json`. The Factory ignores the former Git setting.

## ADDED Requirements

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
