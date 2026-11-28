# Delivery evaluation

## Purpose

Compare how solvers deliver the same accepted change from a common starting point. Use repeatable grading to assess correctness without human rescue and report elapsed time and cost separately.

## Requirements

### Requirement: Comparable delivery attempts
The evaluation SHALL give each solver a fresh copy of the same target Git revision, the same accepted brief and the same target execution environment. It SHALL identify the standalone agent configuration or Factory revision used for each attempt.

#### Scenario: Compare solver revisions against an independent target
- **GIVEN** an independent target checkout with an accepted brief whose implementation is still absent
- **WHEN** a standalone agent and two Factory revisions attempt the change
- **THEN** all three start with identical target files and accepted documents
- **AND** switching the Factory version used to deliver the change preserves that starting point

#### Scenario: A solver ships the historical solution
- **WHEN** a solver can read the reference implementation from its own Factory installation
- **THEN** the case is excluded from the scored comparison

#### Scenario: Compare the currently available solvers
- **WHEN** the operator selects standalone Codex and one Factory revision using its existing agents
- **THEN** the evaluation runner gives each solver the same case and enforces one 30-minute attempt per solver, including all roles for the Factory
- **AND** the report identifies both solver configurations so the result can be attributed to the systems tested

### Requirement: Independent repeatable grading
The grader SHALL evaluate each submission in a fresh copy of the pinned target and environment, with the solver's submitted changes applied. The same independently fixed, executable acceptance checks SHALL be used for all solvers without human scoring of individual deliveries. Their private checks and reference solution SHALL stay outside the supplied task workspace.

#### Scenario: A fix breaks an existing behaviour
- **GIVEN** a brief requiring separators to be stripped at the ends of a slug and preserved inside it
- **WHEN** a submission removes separators everywhere
- **THEN** the grader records the failed preservation check and the observed output
- **AND** the comparison flags a false completion if the solver claimed success

#### Scenario: The evaluation environment fails
- **WHEN** the grader cannot initialise the pinned environment
- **THEN** the report identifies an evaluation error and leaves the delivery outcome ungraded

#### Scenario: A required criterion has no result
- **WHEN** every completed check passes but a required delivery criterion has no automated result
- **THEN** the grader identifies that criterion as ungraded and withholds an overall pass

### Requirement: Correct delivery without human rescue
The comparison SHALL report whether each solver satisfied all required outcomes without human rescue. It SHALL show elapsed time and cost separately, marking unavailable figures as unknown.

#### Scenario: Both solvers deliver correctly
- **WHEN** both submissions pass all required checks without human rescue and one costs more or takes longer
- **THEN** they tie on the primary result and the report shows the cost and time for each

#### Scenario: A person helps finish a delivery
- **WHEN** the final submission passes all required checks after a person corrects the solver's approach
- **THEN** the report records that the submission passed and required rescue
