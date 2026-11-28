## ADDED Requirements

### Requirement: Bounded parallel comparison across cases

The evaluation runner SHALL compare the same solvers across selected cases.
Calibration and attempts SHALL share a configurable limit that defaults to
parallel execution. A positive `--jobs` value SHALL override that limit for
one invocation. The batch report SHALL record the effective limit and whether
it came from configuration or an override.

#### Scenario: The operator tunes the default for a different workload

- **GIVEN** the operator updates the configured default for a changed set of cases
- **WHEN** a batch starts without a jobs override
- **THEN** it uses the new configured limit

#### Scenario: Ready attempts overlap across cases and solvers by default

- **GIVEN** two calibrated cases, two selected solvers and a configured default of three jobs
- **WHEN** the operator selects both cases without a jobs override and the first three attempts remain active
- **THEN** both solvers can run on the first case while a solver runs on the second case
- **AND** the fourth waits until a slot is free, even if another attempt on its case is still active
- **AND** each attempt has its own checkout, writable resources and evidence
- **AND** waiting and independent grading do not count against an attempt's solve budget

#### Scenario: The operator selects sequential execution

- **GIVEN** the host has capacity for parallel evaluation
- **WHEN** the operator supplies `--jobs 1`
- **THEN** at most one calibration or attempt is active at a time
- **AND** the report records that the effective limit of one came from the override

#### Scenario: A case fails calibration

- **GIVEN** two selected cases and one case whose grader fails calibration
- **WHEN** the runner compares the selected solvers
- **THEN** no solver starts on the affected case and its ungraded outcome is reported
- **AND** each eligible case passes its own exclusion and calibration gates before its solvers start
- **AND** the other case can finish its comparison

#### Scenario: The operator interrupts a batch

- **WHEN** the operator interrupts a batch with queued, active and completed attempts
- **THEN** queued attempts do not launch and the runner stops its active processes and containers
- **AND** completed attempt evidence is preserved and unfinished attempts cannot qualify as successful

### Requirement: Independent case registration and batch evidence

A case SHALL supply versioned target pins, public checks and private grading
and calibration inputs. Adding a case for another project SHALL require no
changes to the shared runner, driver or grader. The common grader SHALL apply
the same scoring and evidence rules to every case. The batch summary SHALL
link to independent per-case evidence in selection order.

#### Scenario: A new case targets a different project

- **GIVEN** two registered cases from different projects with different target pins, check commands and required outcomes
- **WHEN** the operator selects both for one comparison
- **THEN** each runs against its own target and public checks and is graded using its own private grading recipe
- **AND** the same shared grading rules map the evidence to each case's results
- **AND** private grading inputs and sibling attempts' files are inaccessible to the solvers
- **AND** each batch summary entry points to the evidence for the corresponding case and solver

#### Scenario: A saved submission is regraded after dispatch changes

- **GIVEN** a saved submission and its original grading inputs
- **WHEN** the operator regrades it after a change to batch dispatch
- **THEN** the submission is eligible for regrading against its recorded grading identity without a model call
- **AND** grading rejects mismatched inputs or submission bytes
