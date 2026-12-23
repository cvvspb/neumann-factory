## ADDED Requirements

### Requirement: Run a worker turn in three steps

`dispatch` SHALL reserve a turn, run the worker and settle its return. Reserving and
settling SHALL hold the checkout lock and compare the checkout and the worker's inputs.
Running SHALL use only the turn's own folder, its settings and the worker locks. It
SHALL neither read nor change the run, and other commands SHALL be able to take the
checkout lock while the worker runs.

#### Scenario: Reserve a turn

- **WHEN** the Coordinator dispatches a worker and the checkout and inputs qualify for its role
- **THEN** the Factory writes the complete opening into the turn's folder and saves the reservation before the worker starts
- **AND** if the opening cannot be written, no turn is reserved and no worker starts

#### Scenario: The checkout changes during a review

- **WHEN** the checkout or the Verifier's inputs differ from the reservation when its return is settled
- **THEN** the report does not count, whether they changed before the worker started or while it ran
- **AND** the report and the captured output stay available

#### Scenario: The run ends before the return is settled

- **WHEN** the run is cancelled or replaced after a worker was reserved
- **THEN** no return of that worker is accepted by any run

#### Scenario: A later command settles the return

- **WHEN** a launcher could not settle a finished turn and the next delivery command does
- **THEN** that command applies the same comparisons and rules as the launcher
