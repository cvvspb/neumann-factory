## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: Evaluate Factory revisions that dispatch workers

The evaluator SHALL accept a named first Factory revision and the revisions
built on it, all of which launch Codex workers with `dispatch` and save run
records the evaluator can read. It SHALL refuse any other revision before any
driver starts. It
SHALL export the helper, the run definitions and every package module found in
the pinned Git tree, and use that same list for isolation probes and private
reference checks.

#### Scenario: A module is added to the package

- **WHEN** a pinned revision adds, renames or removes a Python module in the Factory package, under any file name
- **THEN** the exported installation contains exactly the package modules of that revision
- **AND** files outside the helper, definitions and package stay out of the installation

#### Scenario: A revision predates the supported history

- **WHEN** the operator selects a Factory revision that has no `dispatch`, dispatches only Claude Code workers or saves earlier run records
- **THEN** the evaluation reports that it cannot evaluate the revision and starts no driver, bundled or custom

## REMOVED Requirements

### Requirement: Evaluate the shared dispatch cutover

**Reason**: The comparison was a one-time check of replacing native Codex
workers with shared dispatch. It was never run, and only the current Factory is
measured now.

**Migration**: Compare current revisions with `--factory-only` on individual
cases, or run the scored suite against standalone Codex.
