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
default of five jobs. A positive `--jobs` value SHALL override that limit for
one invocation. The batch report SHALL record the effective limit and whether
it came from configuration or an override.

#### Scenario: The operator tunes the default for a different workload

- **GIVEN** the operator updates the configured default for a changed set of cases
- **WHEN** a batch starts without a jobs override
- **THEN** it uses the new configured limit

#### Scenario: Ready attempts overlap across cases and solvers by default

- **GIVEN** three calibrated cases, two selected solvers and the shipped five-job default
- **WHEN** one of five active attempts finishes
- **THEN** the sixth attempt can take the free slot while the other four continue
- **AND** at most five attempts are active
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

### Requirement: Admit and freeze the scored pilot before paid dispatch

The scored delivery pilot SHALL use six admitted public cases pinned by task
revision, target repository base, image digest and platform, and upstream grader
version. It SHALL preserve the upstream brief, reference patch, test assets and
grading semantics. The runner SHALL record reference and empty-patch admission
on the intended runtime and SHALL freeze the entire suite before any paid
scored attempt. The Django slugify fixture SHALL be an unscored smoke check.

#### Scenario: The six cases are ready
- **WHEN** each pristine reference replay resolves and each pristine empty-patch replay reproduces the expected failure
- **THEN** admission evidence identifies every expected named test that executed and its result, plus the setup and grading durations for both replays
- **AND** the six-case freeze identifies the exact admitted assets and is required before the scored comparison can launch

#### Scenario: One case would require benchmark repair
- **WHEN** the named checks are missing, or the reference or baseline fails unexpectedly because the published brief, tests, reference or environment would need repair
- **THEN** the case is rejected and an unchanged, independently admitted replacement is required before freezing
- **AND** no paid scored attempt starts on an incomplete or stale suite

### Requirement: Run a model-matched paired pilot

The scored pilot SHALL compare a standalone single-agent session and the normal
Factory workflow on each frozen case. Both SHALL use the same affordable model
and effort, including all Factory workers, through supported runtime configuration. Both
SHALL have equivalent isolated repository access, tools and resources, a single
30-minute solve window, and no human rescue.

#### Scenario: Solvers prepare the same public case
- **WHEN** both solvers receive the frozen case
- **THEN** both receive the same brief, shallow target revision and public checks
- **AND** neither can access reference solutions or held-out tests

#### Scenario: The maintainer checkout contains private fixtures
- **WHEN** the runner prepares a scored pilot whose case registry is in the Factory repository
- **THEN** the Factory solver receives only the allowlisted runtime export at the pinned revision
- **AND** preflight blocks paid dispatch if a solver, Factory worker or public check can read private grading files or retrieve their Git blobs

#### Scenario: A Factory repair consumes the remaining budget
- **WHEN** the Coordinator and its workers reach the shared deadline while repairing a candidate
- **THEN** the runner records the timeout and observed usage across all roles, including the repair
- **AND** the attempt cannot be recorded as a successful delivery

### Requirement: Verify model and effort for every solver session

The driver SHALL freeze the runtime version, concrete model ID and effort
and demonstrate runtime evidence coverage before scored dispatch. Discover
solver sessions from driver-private runtime records. A pair counts as
matched only when each session has linked runtime evidence that matches the
frozen settings. An incomplete inventory is unverified. Preserve available
patches, grades and diagnostics for excluded pairs.

#### Scenario: The runtime cannot establish effort during preflight
- **WHEN** the actual launch paths cannot show applied model and effort for every solver session in preflight
- **THEN** the driver blocks scored dispatch

#### Scenario: Runtime records include a worker missing from the Coordinator's record
- **WHEN** an attempt's runtime records identify a worker absent from the Coordinator's record
- **THEN** the driver includes that worker when checking whether the attempt matched

#### Scenario: All sessions use the frozen settings
- **WHEN** runtime evidence for the standalone, Coordinator and all worker sessions, including a repair, matches the frozen settings
- **THEN** the driver records the pair as matched

#### Scenario: A worker differs or lacks evidence
- **WHEN** a worker has a different model or effort from the frozen settings, or the driver cannot establish a session's applied settings
- **THEN** the driver records the attempt as mismatched or unverified, respectively, and excludes the pair from the model-matched comparison
- **AND** any available patch, grade and diagnostics remain inspectable

#### Scenario: The runtime version changes after preflight
- **WHEN** an attempt would launch on a different runtime version from the smoke-tested version
- **THEN** the driver requires fresh preflight before scored dispatch on that version
- **AND** an attempt already recorded outside its smoke-tested version is unverified

#### Scenario: A session opens outside Factory dispatch
- **WHEN** an attempt's runtime records contain a worker session without a matching Factory invocation, or show that a session spawned its own agent
- **THEN** the driver treats the inventory as incomplete and records the attempt as unverified, even when a session's settings also differ

### Requirement: Require named upstream passes for scored submissions

The deterministic runner SHALL grade each scored patch independently using
the pinned upstream grader in a pristine environment. A pass SHALL require
upstream full resolution and observed passes for all named fail-to-pass and
pass-to-pass checks.

#### Scenario: A positive shell exit conceals a missing test
- **WHEN** the grader command exits zero but an expected test did not produce an executed passing result
- **THEN** independent grading withholds a pass and records the named test and supporting evidence

### Requirement: Retain and report paired pilot evidence

The pilot SHALL retain one paired attempt per case in its initial round and
preserve every result, including failure and timeout. It SHALL distinguish
infrastructure errors from agent failures, report total elapsed time and
whole-attempt token and cost accounting with unavailable values identified,
and report completeness, component coupling and file count separately. It
SHALL allow a new paired round against the same frozen suite without replacing
earlier evidence.

#### Scenario: A prepared grading environment fails after freeze
- **WHEN** one of the 12 attempts cannot be graded because its pinned environment fails
- **THEN** the report preserves the attempt with its timings and available usage and identifies the pair as incomplete
- **AND** case selection and earlier attempt evidence remain available for a subsequent paired round

### Requirement: Attribute the Coordinator's runtime probe to its session

The Factory runtime preflight prompt SHALL direct the Coordinator to run the
exact probe command as its first tool call in a dedicated shell invocation.
The prompt SHALL require the raw terminal result before worker dispatch and
direct any needed process polls to their own supported calls.

#### Scenario: A runtime probe returns a process session ID

- **WHEN** the Coordinator's probe yields a process session ID
- **THEN** the Coordinator polls that ID using separate supported calls until the terminal shell result is available
- **AND** only then does the Coordinator request the four worker probe invocations through Factory dispatch, separately from the probe and its polls

#### Scenario: The preflight qualifies the Factory launch path

- **WHEN** the runtime supplies matching model and effort and whole-attempt usage for the Coordinator and all four worker probe invocations
- **THEN** qualification requires five distinct attributable public relay receipts, one for the Coordinator's probe and one for each worker invocation
- **AND** each worker receipt is linked to that invocation and its runtime session, even when a follow-up reuses the session

#### Scenario: Qualify shared CLI dispatch in the evaluator

- **WHEN** the evaluator qualifies a Factory revision
- **THEN** the Builder, Verifier and advisory Observer use the installed worker CLI through Factory dispatch and the probe accounts for a Builder follow-up
- **AND** driver-private evidence associates every worker turn with its invocation, checks the expected isolation and establishes observed model and effort
- **AND** child CLI launches, their public relay requests, descendants, deadline and usage remain within the existing attempt controls

### Requirement: Evaluate Factory revisions that dispatch workers

The evaluator SHALL accept Factory revisions whose pinned tree declares the
run record sections that the evaluator reads, and SHALL refuse any other
revision before any driver starts. It SHALL export the helper, the run
definitions and every package module found in the pinned Git tree, and use that
same list for isolation probes and private reference checks.

#### Scenario: A module is added to the package

- **WHEN** a pinned revision adds, renames or removes a Python module in the Factory package, under any file name
- **THEN** the exported installation contains exactly the package modules of that revision
- **AND** files outside the helper, definitions and package stay out of the installation

#### Scenario: A revision predates the current run records

- **WHEN** the operator selects a Factory revision that has no `dispatch`, dispatches only Claude Code workers or saves earlier run records, or a later commit that restores such a tree
- **THEN** the evaluation reports that it cannot evaluate the revision and starts no driver, bundled or custom
