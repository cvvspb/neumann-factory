## ADDED Requirements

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
