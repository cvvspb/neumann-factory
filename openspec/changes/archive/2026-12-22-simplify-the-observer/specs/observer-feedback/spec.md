## MODIFIED Requirements

### Requirement: Check whether a Factory change helped

The Factory SHALL retain the expected effect and observed delivery outcome
with the project-local proposal. A later review SHALL assess comparable
evidence from the originating project using a Factory version that includes
the change. It SHALL distinguish an observed improvement, recurrence and
insufficient evidence.

#### Scenario: The project still uses the old version

- **WHEN** the change lands on Factory main but the next walkthrough uses an earlier pinned revision
- **THEN** its outcome cannot establish success or failure of the improvement
- **AND** a later walkthrough using the fix can be checked for a working entry-point link and a repeated request for directions without automatically changing policy or starting another delivery

#### Scenario: The Coordinator reports a landing

- **WHEN** the Coordinator that owns a handoff reports its landing with a commit
- **THEN** the Factory saves the commit and whether local `main` contains it, without judging checks, patches or run phase
- **AND** the suggestion counts as landed only if `main` contains the commit, and the Coordinator can report again later
