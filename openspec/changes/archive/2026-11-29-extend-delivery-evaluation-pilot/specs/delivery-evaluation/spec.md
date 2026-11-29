## ADDED Requirements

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
- **AND** preflight blocks paid dispatch if a solver, native worker or public check can read private grading files or retrieve their Git blobs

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
