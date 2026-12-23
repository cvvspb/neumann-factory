## ADDED Requirements

### Requirement: Count only results of the pinned integration

`integrate` SHALL number each integration when it pins a candidate. Each check
and each worker invocation SHALL carry the number in force when it started. The
Factory SHALL work out whether a result counts from that number, the order of
results and the saved files. It SHALL NOT save that answer. The checkout and the
inputs SHALL still be compared with the pin before a check, a Verifier review and
completion.

#### Scenario: A check counts

- **WHEN** a passed check belongs to the pinned integration, is the latest execution of that check and its capture was sound
- **THEN** it counts as long as its output files are intact
- **AND** an execution of an earlier integration never counts, even for the same commit

#### Scenario: A review counts

- **WHEN** the run's latest Verifier invocation belongs to the pinned integration, covers the check executions that are latest now and registered an intact passing report without a blocking omission
- **THEN** the run can complete once every required check counts
- **AND** a newer Verifier invocation that is pending, failed or lost leaves no earlier review to count
- **AND** running any check again requires a new review

#### Scenario: Return to building

- **WHEN** a repair or an amendment releases the pin
- **THEN** no earlier check or review counts, during building or after the next integration
- **AND** their records and files stay as they were saved

#### Scenario: Retry on the same pin

- **WHEN** the Coordinator repeats `integrate` on the same clean pin
- **THEN** the number stays and only required checks that do not count run again, including one whose output was altered

## MODIFIED Requirements

### Requirement: Give each part of the run record one owner

The Factory SHALL save a run as one `run.json` with the sections `run`,
`evidence` and `sessions`. Only the owning module SHALL read or write the
contents of its section. Each save SHALL replace all three sections together.
A worker report SHALL be saved once, in `sessions`, with the invocation that
wrote it.

#### Scenario: Save a worker return

- **WHEN** a Verifier return is registered
- **THEN** one save records the report with its settled invocation, and no other section repeats it
- **AND** later readers find it through that invocation

#### Scenario: Refuse a worker return

- **WHEN** a Verifier return is invalid, stale or cannot be attributed
- **THEN** no approval remains for the run and the problem is recorded with that invocation
- **AND** the review can be repeated with a new invocation

#### Scenario: Read a run from outside delivery

- **WHEN** landing or Observer feedback needs the state of a run
- **THEN** it uses the summaries and completion answer of the owning modules
- **AND** it holds no separate copy of the completion rules

#### Scenario: Pass over a finished earlier record

- **WHEN** the checkout holds a run whose record says that it completed or was cancelled, in this or an earlier format, even if the rest of the record is damaged
- **THEN** it does not block starting or selecting another run, and stays unchanged
- **AND** a run folder whose phase cannot be read is refused by name, because it could be the active run
- **AND** the active run is still validated in full

#### Scenario: Open an unfinished run in an earlier format

- **WHEN** a command selects an unfinished run whose record has no integration number
- **THEN** the Factory refuses before any change and names the Factory revision that created it
- **AND** it does not convert the record
