## MODIFIED Requirements

### Requirement: Automate repository-local delivery to main

For Neumann Factory deliveries, a repository-local script SHALL automate
preparation, checked local landing, evidence archival and cleanup. The
Coordinator SHALL retain responsibility for checking the exact combined
result, scope decisions and resolving conflicts. The reusable Factory CLI,
run lifecycle and consumer project configuration SHALL remain independent
of this script.

#### Scenario: Prepare an isolated candidate for a completed delivery

- **WHEN** the Coordinator chooses to land a fully verified change
- **THEN** the script checks the completed run, clean source worktree, dedicated feature branch, verified commit and history against the intended local target. It finds the base commit and every other run in the feature checkout itself
- **AND** it prepares the linear candidate on the recorded main tip in a detached worktree without moving the feature branch, automates OpenSpec sync and archival for each delivered change and shows the commits on main that the Verifier did not see
- **AND** a completed intermediate run by itself never triggers landing or cleanup

#### Scenario: Identify the active Factory change from a completed delivery

- **WHEN** a completed run is ready to land
- **THEN** the script archives each active OpenSpec change whose proposal the agreement cites, after confirming that it matches the verified feature
- **AND** a delivery that cites no active change lands without an archive step, and the script says so

#### Scenario: Review interactions before the update

- **WHEN** the Coordinator reviews a prepared candidate, including a clean rebase
- **THEN** the Coordinator instructions require comparing the verified change, intervening target changes and combined diff, checking interactions and lost behaviour against both accepted scopes, and exercising plausible failures with focused tests where useful
- **AND** the Coordinator may resolve in-scope problems and stops for a user decision if the accepted behaviours conflict
- **AND** a moved target alone does not trigger an extra Verifier session, while a resolution that changes the verified feature result still requires fresh feature checks and a fresh verdict under the existing delivery rules

#### Scenario: Advance only to the reviewed and checked result

- **WHEN** the Coordinator names the full ID of the prepared candidate to `land`
- **THEN** the script runs every required project check outside the shared branch lock and preserves the commands, outputs, results, clean checkout observations and exact identities for each attempt
- **AND** it advances a clean local main only by fast-forward to that exact passing commit after checking the expected tip, ancestry and absence of incoming merge commits under the shared lock
- **AND** source drift, changed candidates, unresolved conflicts, incomplete or failed checks, or unsafe prerequisites prevent the update and preserve the evidence and work for inspection

#### Scenario: Another delivery wins the race

- **WHEN** the shared target has advanced since preparation
- **THEN** the script leaves main untouched, releases any lock it owns and supports preparing against the updated tip, naming the new candidate and running all required checks
- **AND** it never applies stale approval or check results to a different candidate

#### Scenario: Preserve evidence and clean up after landing

- **WHEN** the target contains the recorded landing
- **THEN** the script records the correspondence between verified source and landing, preserves the records of every run in the feature checkout and original commits absent from the landed history, and confirms the external archive before removing the feature worktree
- **AND** it removes only clean owned worktrees and deletes only the unused dedicated local feature branch still at the verified tip, without forced removal or changes to other work
- **AND** a failed archive or cleanup reports the successful landing separately, preserves remaining work and allows safe recovery without repeating the update

#### Scenario: Keep the reusable workflow independent

- **WHEN** a consumer project delivers using its own conventions or a Designer lands only accepted specs
- **THEN** no new Factory CLI command, configuration, extra verification stage or consumer-specific Git policy is required
- **AND** the spec-only and manual update paths retain the same shared lock and checked linear landing protections, with no delivery cleanup on a spec-only landing

#### Scenario: Name another commit

- **WHEN** the Coordinator names a commit other than the prepared candidate
- **THEN** the script refuses before running any check
- **AND** it asks for no written review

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

#### Scenario: Main moves to newer Factory sources

- **WHEN** the landing itself or another delivery changes the Factory sources on main
- **THEN** cleanup of the prepared delivery can still finish using the recorded hashes

#### Scenario: Account for linked runs

- **WHEN** the feature checkout holds other runs
- **THEN** each must be finished, with no running check or live worker, and may come from another Factory revision
- **AND** a run that appears or disappears after preparation blocks landing until the Coordinator prepares again
