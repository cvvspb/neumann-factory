## ADDED Requirements

### Requirement: Judge a delivery with the run's own completion rules

The repository-local landing script SHALL use the Factory's evidence module to
decide whether the delivery run is complete. It SHALL refuse a delivery run
recorded by Factory sources that differ from the ones it loaded.

#### Scenario: Prepare a completed run

- **WHEN** the delivery run's checks, report and captures still qualify
- **THEN** preparation proceeds and records the hashes of the run records and the files the decision relied on

#### Scenario: The sources differ

- **WHEN** the script's Factory sources differ from those recorded by the delivery run
- **THEN** preparation refuses before creating a candidate and explains how to use a matching Factory checkout

#### Scenario: Evidence changes after preparation

- **WHEN** a run record or a file the decision relied on changes before landing or cleanup
- **THEN** the script refuses that step and leaves the source worktree in place

#### Scenario: Main moves to newer Factory sources

- **WHEN** the landing itself or another delivery changes the Factory sources on main
- **THEN** cleanup of the prepared delivery can still finish using the recorded hashes

#### Scenario: Account for linked runs

- **WHEN** an earlier run in the feature checkout is supplied as a linked run
- **THEN** it must be finished, with no running check or live worker, and may come from another Factory revision
