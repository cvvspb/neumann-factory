## MODIFIED Requirements

### Requirement: Configure a project with documents and checks

The Factory SHALL require only a nonempty flat `documents` list of canonical
project-relative files and a nonempty `checks` list of named argument arrays
for attachment. It SHALL retain document and configuration integrity checks
and optional role overrides. Project configuration SHALL no longer define
`execution_scope` or the per-assignment `repair_limit` option.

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

#### Scenario: Remove a per-assignment setting

- **WHEN** the project supplies the obsolete `repair_limit` setting for a new attachment or run
- **THEN** the helper tells the caller to remove the setting before proceeding and never interprets it as a run-wide limit

## ADDED Requirements

### Requirement: Count repairs across the entire run

The Factory SHALL allow up to ten repairs per run across all assignments.
Each successful repair SHALL consume exactly one repair. A revised assignment
SHALL retain the run total and receive a distinct assignment identity. A run
SHALL keep its counter through integration, inspection and Coordinator takeover.
Existing verification safeguards and the need for fresh evidence after repair
SHALL continue to apply.

#### Scenario: Continue the same assignment

- **WHEN** the Coordinator starts a run and later makes three eligible repairs to the same assignment
- **THEN** the fourth attempt is available and the handoff shows three of ten repairs used
- **AND** the Coordinator needs no replacement brief to continue

#### Scenario: Revise the brief within the same agreement

- **WHEN** a run has used three repairs and the Coordinator supplies a materially revised assignment with `repair --assignment FILE`
- **THEN** the new assignment starts at attempt one with four of ten repairs used across the run
- **AND** superseded evidence remains inspectable and cannot satisfy the new attempt

#### Scenario: Preserve the count during recovery

- **WHEN** the Coordinator retries checks on the same candidate, inspects the run, takes over or submits a rejected repair request
- **THEN** the repair count stays unchanged

#### Scenario: Finish the final attempt or stop for a scope decision

- **WHEN** the Coordinator has used ten repairs
- **THEN** either form of another repair is refused without starting a new attempt
- **AND** the current attempt can still be integrated, verified and completed if eligible
- **AND** inspection and cancellation remain available and the Coordinator needs a human scope decision before replacement work
