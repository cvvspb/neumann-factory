# Accepted run inputs

## Purpose

Define how revision-bound project files are checked and carried from Coordinator handoff through verification and explicit reconciliation.

## Requirements

### Requirement: Revision-bound multi-file handoff
The Coordinator SHALL be able to start a run with one primary change, additional project-relative binding files and the accepted project Git revision. The helper SHALL check each named file against that revision before starting the run. Existing single-file invocations and run records SHALL remain usable.

#### Scenario: Only unrelated files have changed
- **WHEN** the accepted proposal, behavioural delta and binding design file still match the handed-over revision but an unrelated commit has advanced HEAD
- **THEN** the Coordinator can start the run and the helper snapshots all three accepted files without changing shared project configuration

#### Scenario: A behavioural delta changed before dispatch
- **WHEN** any selected file differs from the accepted revision, is missing at that revision or is absent from the working tree
- **THEN** the helper identifies the affected input and refuses to start the run or authorise Builder dispatch against a different agreement

### Requirement: Verification follows the accepted inputs
The helper SHALL bind checks and verification to the accepted inputs throughout the run. The Verifier SHALL be able to cite any of the selected canonical files. An agreed revision during execution SHALL require explicit reconciliation, preserved earlier evidence and fresh eligible verification.

#### Scenario: A selected acceptance example changes during a run
- **WHEN** the Coordinator resumes or attempts completion after a selected behavioural scenario was edited
- **THEN** the helper reports the changed agreement and prevents the earlier checks and verdict from completing the revised change
- **AND** after the revised inputs are accepted and reconciled, fresh checks and a passing Verifier report can complete the run

#### Scenario: A delivery checkbox changes
- **WHEN** a Builder checks off a task outside the selected binding inputs
- **THEN** the accepted requirements fingerprint stays the same, and the usual clean-candidate rules still apply to the final checks and verdict

### Requirement: Select the project and Factory checkouts

The CLI SHALL default to the Git worktree containing the invoking directory.
An explicit `--project` SHALL select a Git checkout root. The executable's own
installation SHALL supply Factory sources, subject to existing revision checks.

#### Scenario: Run from a subdirectory

- **WHEN** the caller omits the project inside a linked worktree
- **THEN** the helper uses that worktree's root for project paths and run records
- **AND** an explicit project root takes precedence over the current worktree

#### Scenario: No valid checkout

- **WHEN** the caller omits the project outside a Git worktree or explicitly names a subdirectory as the project
- **THEN** the helper refuses before creating project files or run state

#### Scenario: Identify a run's inputs

- **WHEN** a caller starts a run with a primary change path
- **THEN** the run records that path and the selected Factory revision without a second change identifier
- **AND** the CLI rejects `--version`, `--framework` and `start --change-id`

### Requirement: Validate Factory records by their contents

The Factory SHALL use project configurations, run records and Verifier
reports without requiring, emitting or interpreting a `format_version` field.
It SHALL retain the other input, checkout, revision and evidence checks.

#### Scenario: Deliver without format markers

- **WHEN** a valid project configuration and a valid passing Verifier report omit the field
- **THEN** attachment, start, resume, report import and completion work with the required eligible checks
- **AND** the new run record has no format marker

#### Scenario: Reject invalid records

- **WHEN** a configuration lacks required inputs, a run belongs to another checkout or a Verifier omits required evidence fields
- **THEN** the corresponding operation still refuses the invalid record
