## ADDED Requirements

### Requirement: Repeat a sign-in check that timed out

If a check of the Claude Code sign-in times out before a worker turn or an
Observer review, the Factory SHALL repeat that check once.

#### Scenario: A sign-in check does not answer in time

- **WHEN** a check of the sign-in times out before a worker turn or an Observer review
- **THEN** the Factory repeats that check once with its own time limit and goes on with the answer
- **AND** if the second check times out too, no session starts and the problem is recorded
- **AND** any other answer or failure of a check is not repeated
