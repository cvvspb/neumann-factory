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

### Requirement: Bounded parallel comparison across cases

The evaluation runner SHALL compare the same solvers across selected cases.
Calibration and attempts SHALL share one configurable limit with a shipped
default of two jobs. A positive `--jobs` value SHALL override that limit for
one invocation. The batch report SHALL record the effective limit and whether
it came from configuration or an override.

#### Scenario: The operator tunes the default for a different workload

- **GIVEN** the operator updates the configured default for a changed set of cases
- **WHEN** a batch starts without a jobs override
- **THEN** it uses the new configured limit

#### Scenario: Ready attempts overlap across cases and solvers by default

- **GIVEN** two calibrated cases, two selected solvers and the shipped two-job default
- **WHEN** one of two attempts on the first case finishes while the other is still active
- **THEN** an attempt from the second case can take the free slot
- **AND** at most two attempts are active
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

### Requirement: Batch-owned temporary resources

The runner SHALL keep each batch's temporary host files in a batch-specific
scratch directory and identify the Docker containers it creates for that
batch. It SHALL clean up those resources on exit while preserving saved
evidence. A stopped batch SHALL support repeatable recovery of resources left
after an interrupted cleanup.

#### Scenario: A batch exits after grading or failure

- **WHEN** the batch finishes or exits after an error, timeout or catchable interruption
- **THEN** the runner stops remaining workers and removes its containers and scratch
- **AND** the batch report, captured evidence, pinned images and prepared sources are retained

#### Scenario: A stopped batch has leftovers after a forced kill

- **GIVEN** a stopped batch with leftover scratch or containers and a separate active batch
- **WHEN** the operator requests cleanup of the stopped batch
- **THEN** cleanup targets only resources owned by that batch and preserves both batches' evidence
- **AND** if resource removal cannot be confirmed, cleanup reports what remains for a later retry

#### Scenario: Recovery is requested for an active batch

- **WHEN** an operator requests recovery for a batch with an active runner
- **THEN** the operation leaves the batch's workers, containers and scratch intact

### Requirement: Self-contained offline case execution

Each case SHALL pin a Docker image and platform and supply the inputs required
to run without separate services. The runner SHALL use that environment with
container networking disabled for setup, public solver checks, calibration and
grading.

#### Scenario: Cases use different prepared offline environments

- **GIVEN** cases with different pinned images and locally prepared sources and dependencies
- **WHEN** a batch prepares and evaluates those cases
- **THEN** each case uses its pinned image and platform for setup, public solver checks, calibration and grading
- **AND** those phases complete with container networking disabled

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
