## ADDED Requirements

### Requirement: Keep each part of the run record with one owner

The Factory SHALL save a run as one `run.json` with the sections `run`,
`evidence` and `sessions`. Only the owning module SHALL read or write the
contents of its section. Each save SHALL replace all three sections together.
A registered report SHALL identify its producer by invocation ID.

#### Scenario: Save a worker return

- **WHEN** a Verifier return is registered
- **THEN** one save records the report, the review state and the settled invocation
- **AND** the report names the invocation that produced it, independently of the order in which sessions were recorded

#### Scenario: Refuse a worker return

- **WHEN** a Verifier return is invalid, stale or cannot be attributed
- **THEN** no approval remains for the run and the problem is recorded with that invocation
- **AND** the review can be repeated with a new invocation

#### Scenario: Read a run from outside delivery

- **WHEN** landing or Observer feedback needs the state of a run
- **THEN** it uses the summaries and completion answer of the owning modules
- **AND** it holds no separate copy of the completion rules

#### Scenario: Refuse the earlier format

- **WHEN** a command selects, starts beside or names an unfinished run recorded without the three sections
- **THEN** it refuses before writing, and identifies the record and its Factory revision when available
- **AND** the record stays unchanged for use with its matching helper

#### Scenario: Pass over a finished earlier record

- **WHEN** the checkout holds a completed or cancelled run recorded without the three sections
- **THEN** it does not block starting or selecting another run, and stays unchanged
