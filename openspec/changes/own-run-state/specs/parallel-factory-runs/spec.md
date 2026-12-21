## ADDED Requirements

### Requirement: Judge a delivery with the run's own completion rules

The repository-local landing script SHALL use the Factory's evidence module to
decide whether the delivery run is complete. It SHALL accept a run pinned to a
Factory revision that differs from the script's checkout, provided its record
can be read and its saved evidence qualifies. It SHALL keep its own checkout,
target, history and archive safeguards.

#### Scenario: Prepare a completed run

- **WHEN** the delivery run's checks, report and captures still qualify
- **THEN** preparation proceeds and records the hashes of the run records and the files the decision relied on

#### Scenario: The run is pinned to another Factory revision

- **WHEN** the script's Factory sources differ from those recorded by a completed delivery run
- **THEN** preparation judges the saved evidence and proceeds if it qualifies

#### Scenario: The run no longer qualifies

- **WHEN** the review is pending or missing, or a report, capture or check output changed
- **THEN** preparation refuses before creating a candidate and names the problem

#### Scenario: Evidence changes after preparation

- **WHEN** a run record or a file the decision relied on changes before landing or cleanup
- **THEN** the script refuses that step and leaves the source worktree in place

#### Scenario: Archived evidence changes before a cleanup retry

- **WHEN** the worktree has been removed and an archived file the decision relied on differs from its recorded hash
- **THEN** cleanup names the file and keeps the feature branch

#### Scenario: Main moves to newer Factory sources

- **WHEN** the landing itself or another delivery changes the Factory sources on main
- **THEN** cleanup of the prepared delivery can still finish using the recorded hashes

#### Scenario: Account for linked runs

- **WHEN** an earlier run in the feature checkout is supplied as a linked run
- **THEN** it must be finished, with no running check or live worker, and may come from another Factory revision
