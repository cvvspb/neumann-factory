## ADDED Requirements

### Requirement: Attach a project in place

The Factory SHALL accept `init` without subcommand parameters, read the
selected project's `.agent/project.json` in place and preserve the supplied
project choices. It SHALL generate a missing project ID, pin a missing
Factory revision and ensure only run storage is ignored by its added rule.

#### Scenario: First attachment from a linked worktree

- **WHEN** a Coordinator supplies only valid documents and checks and runs `init` from a linked worktree
- **THEN** the helper records a valid project ID derived from the repository name shared by its worktrees, even when the name contains unsupported characters
- **AND** it records the full selected Factory commit and ensures the exact `/.agent/runs/` ignore rule while keeping the configuration trackable

#### Scenario: Preserve project choices

- **WHEN** a valid ID or pin is supplied explicitly or a Coordinator repeats initialization after a Factory update
- **THEN** the helper preserves each supplied value, fills only missing identity fields and leaves an already attached project unchanged

#### Scenario: Missing or invalid project inputs

- **WHEN** the project configuration is missing or invalid, or run storage is already tracked
- **THEN** the helper explains the problem without overwriting the configuration or weakening the storage safeguards

#### Scenario: Refuse obsolete import options

- **WHEN** the caller supplies `init --config` or `init --ref`
- **THEN** the CLI rejects the invocation without changing project files

### Requirement: Configure a project with documents and checks

The Factory SHALL require only a nonempty flat `documents` list of canonical
project-relative files and a nonempty `checks` list of named argument arrays
for attachment. It SHALL retain document and configuration integrity checks,
optional role overrides and the optional repair limit, which defaults to two.
Project configuration SHALL no longer require or define `execution_scope`.

#### Scenario: Snapshot the supplied files

- **WHEN** a run starts with repeated document paths and a root `AGENTS.md`
- **THEN** the Factory captures each configured document and the root instructions once, without guessing additional document paths
- **AND** changing a captured document invalidates the previous verification

#### Scenario: Default and override check settings

- **WHEN** a check supplies only a unique `id` and nonempty `argv`
- **THEN** it runs in the project root with a timeout of 300 seconds
- **AND** valid explicit `cwd` and `timeout_seconds` values take precedence, the captured evidence records the effective settings and the project file omits any implicit defaults

#### Scenario: Reject incomplete or unsafe input

- **WHEN** documents are grouped, empty, missing or outside the project, or checks are empty, duplicated, malformed or use invalid overrides
- **THEN** the Factory refuses the configuration before creating an attachment or accepting a run
