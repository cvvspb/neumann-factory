## ADDED Requirements

### Requirement: Attach a project with documents and checks

The Factory SHALL require only a nonempty flat `documents` list of canonical
project-relative files and a nonempty `checks` list of named argument arrays
for attachment. It SHALL retain document and configuration integrity checks
and optional role overrides.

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

## REMOVED Requirements

### Requirement: Configure a project with documents and checks

**Reason**: Replaced by "Attach a project with documents and checks", which keeps every rule except the refusal of the `repair_limit` setting.

**Migration**: None. The Factory ignores `repair_limit` like any other unknown setting.
