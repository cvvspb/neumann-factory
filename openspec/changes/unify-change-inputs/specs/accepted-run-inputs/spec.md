## MODIFIED Requirements

### Requirement: Revision-bound multi-file handoff

The Coordinator SHALL supply one or more distinct project-relative files
in a single `start --change PATH [PATH ...]`. The first is the primary change
and the rest are binding inputs. The Factory SHALL require `--accepted-revision`
for multiple files, allow it for a single file and check every selected file
against any supplied revision before run creation. It SHALL reject
`--binding-file`. Existing single-file invocations and run records SHALL
remain usable.

#### Scenario: Only unrelated files have changed

- **WHEN** the accepted proposal, behavioural delta and binding design file supplied together under `--change` still match the handed-over revision but an unrelated commit has advanced HEAD
- **THEN** the Coordinator can start the run and the helper snapshots all three accepted files without changing shared project configuration
- **AND** the proposal remains the primary reference and both additional inputs stay available to workers and verification

#### Scenario: A behavioural delta changed before dispatch

- **WHEN** any selected file differs from the accepted revision, is missing at that revision or is absent from the working tree
- **THEN** the helper identifies the affected input and refuses to start the run or authorise Builder dispatch against a different agreement

#### Scenario: A single accepted file

- **WHEN** the Coordinator passes a single file with or without an accepted revision
- **THEN** the helper continues to use that file as the primary change and checks it against the revision when supplied

#### Scenario: Invalid selection

- **WHEN** the caller omits the paths, repeats a path, supplies several paths without a revision or uses the removed option
- **THEN** start refuses before creating a run
