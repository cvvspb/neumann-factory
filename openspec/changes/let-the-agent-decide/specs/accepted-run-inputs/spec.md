## REMOVED Requirements

### Requirement: Verification follows the accepted inputs

**Reason**: Restated without scenarios for removed options or rules.

**Migration**: See "Verify against the saved agreement".

### Requirement: Attach a project in place

**Reason**: Restated without scenarios for removed options or rules.

**Migration**: See "Attach the selected project in place".

### Requirement: Generate run identity and the first action

**Reason**: Restated without scenarios for removed options or rules.

**Migration**: See "Generate the run identity at start".

### Requirement: Require all configured checks for completion

**Reason**: Restated without scenarios for removed options or rules.

**Migration**: See "Complete only with every configured check".

### Requirement: Select the active run in the checkout

**Reason**: Restated without scenarios for removed options or rules.

**Migration**: See "Use the checkout's sole active run".

### Requirement: Derive the next action from current progress

**Reason**: The agent decides what to do. The Factory suggested a step that could
be wrong and that the Coordinator had to weigh anyway.

**Migration**: Read the phase, mismatches, constraints, unresolved invocations and
outstanding checks that every command returns.

### Requirement: Use explicit commands for lifecycle decisions

**Reason**: Restated without scenarios for removed options or rules.

**Migration**: See "Change a run through separate commands".

### Requirement: Keep each part of the run record with one owner

**Reason**: Restated without scenarios for removed options or rules.

**Migration**: See "Give each part of the run record one owner".

## MODIFIED Requirements

### Requirement: Select the project and Factory checkouts

The CLI SHALL default to the Git worktree containing the invoking directory.
An explicit `--project` SHALL select a Git checkout root. The executable's own
installation SHALL supply Factory sources, subject to existing revision checks.

#### Scenario: Run from a subdirectory

- **WHEN** the caller omits the project inside a linked worktree
- **THEN** the helper uses that worktree's root for project paths and run records
- **AND** an explicit project root takes precedence over the current worktree

#### Scenario: No valid checkout

- **WHEN** the caller omits the project outside a Git worktree or explicitly names a subdirectory as the project
- **THEN** the helper refuses before creating project files or run state

#### Scenario: Identify a run's inputs

- **WHEN** a caller starts a run with a positional assignment
- **THEN** the run records its saved agreement, starting commit and selected Factory revision without a separate change identifier

### Requirement: Validate Factory records by their contents

The Factory SHALL use project configurations, run records and Verifier
reports without requiring, emitting or interpreting a `format_version` field.
It SHALL retain the other input, checkout, revision and evidence checks.

#### Scenario: Deliver without format markers

- **WHEN** a valid project configuration and a valid passing Verifier report omit the field
- **THEN** attachment, start, resume, worker report registration and completion work with the required eligible checks
- **AND** the new run record has no format marker

#### Scenario: Reject invalid records

- **WHEN** a configuration lacks required inputs, a run belongs to another checkout or a Verifier report lacks a verdict or its omissions
- **THEN** the corresponding operation still refuses the invalid record

### Requirement: Derive delivery constraints from evidence

The Factory SHALL determine outstanding constraints from observable state,
validation, evidence and repair limits. It SHALL expose their causes without
a mutable manual blocker list.

#### Scenario: Failure and recovery

- **WHEN** required evidence fails, a limit is exhausted or checkout integrity is in doubt
- **THEN** the affected operations remain protected and inspection, permitted recovery and cancellation remain possible
- **AND** resolving a condition needs no separate unblock operation, changes no unrelated condition and never bypasses fresh verification

#### Scenario: Explicit takeover

- **WHEN** a replacement Coordinator requests `resume --takeover` on the active run
- **THEN** the Factory records the new available identity, keeps existing selections, history and evidence, and protects against known displaced Coordinators
- **AND** a worker that is still running keeps its invocation, and its report can still count
- **AND** ordinary resume cannot transfer ownership or trigger retries

### Requirement: Count repairs across the entire run

The Factory SHALL stop a run after ten repairs across all assignments. Only
the user SHALL allow more in the same run. `repair --approval TEXT` SHALL
quote their words and allow ten more repairs.
Each successful repair SHALL consume exactly one repair. A revised assignment
SHALL retain the run total and receive a distinct assignment identity. A run
SHALL keep its counter through integration, inspection and Coordinator takeover.
Existing verification safeguards and the need for fresh evidence after repair
SHALL continue to apply.

#### Scenario: Continue the same assignment

- **WHEN** the Coordinator starts a run and later makes three repairs to the same assignment
- **THEN** the fourth attempt is available and the handoff shows three of ten repairs used
- **AND** the Coordinator needs no replacement brief to continue

#### Scenario: Revise the brief within the same agreement

- **WHEN** a run has used three repairs and the Coordinator supplies a revised assignment with `repair FILE`
- **THEN** the new assignment starts at attempt one with four of ten repairs used across the run
- **AND** superseded evidence remains inspectable and cannot satisfy the new attempt

#### Scenario: Preserve the count during recovery

- **WHEN** the Coordinator retries checks on the same candidate, inspects the run, takes over or submits a rejected repair request
- **THEN** the repair count stays unchanged

#### Scenario: Finish the final attempt or stop for a scope decision

- **WHEN** the Coordinator has used ten repairs without the user allowing more
- **THEN** either form of another repair is refused without starting a new attempt
- **AND** the current attempt can still be integrated, verified and completed if eligible
- **AND** inspection and cancellation remain available

#### Scenario: The user allows more repairs

- **WHEN** a run has used all its repairs, the user allows more and the Coordinator runs `repair --approval` with the user's words
- **THEN** the repair starts in the same run with its records intact, and the run stops again after ten more repairs unless the user approves again
- **AND** the run's history and handoff show the quoted words beside the repairs used and allowed
- **AND** an empty quote, or an approval while the run still has repairs left, is refused without using a repair

## ADDED Requirements

### Requirement: Verify against the saved agreement

The Factory SHALL save the readable, nonempty original assignment from
`start FILE [--overrides FILE]` as the immutable agreement. It SHALL keep
the original available through all attempts, bind checks and verification
to it and preserve configuration, guide, checkout and candidate safeguards.
The agreement MAY state requirements or reference project sources and their
revision. Agents SHALL interpret and reconcile those references. The Verifier
SHALL be able to cite either form.

#### Scenario: Self-contained agreement without a project spec

- **WHEN** a Coordinator supplies a self-contained assignment in an attached project with only ordinary guides and configured checks
- **THEN** start saves the assignment and can proceed through integration, independent verification citing the original and completion
- **AND** startup requires neither separate specification files nor a prior specification commit

#### Scenario: Agreement points to a project's requirements

- **WHEN** an accepted assignment names the project's spec paths and revision
- **THEN** the Builder, Coordinator and Verifier read those agreed requirements and reconcile any discrepancies without requiring duplicated CLI parameters or configuration

#### Scenario: A focused brief follows a repair

- **WHEN** the Coordinator resumes or takes over and requests a focused dispatch after supplying new execution instructions
- **THEN** the original agreement remains available to the workers and mandatory review, even if its starting file was moved or deleted
- **AND** the focused or revised instructions cannot replace the accepted outcome or checks

#### Scenario: The saved agreement changes after repair

- **WHEN** the saved original assignment is altered or missing after a repair
- **THEN** it cannot be accepted as a new agreement or reused to qualify evidence
- **AND** ordinary delivery refuses to proceed and resume identifies the discrepancy

#### Scenario: A selected acceptance example changes during a run

- **WHEN** a project file referenced by the original agreement changes during delivery
- **THEN** agents resolve the discrepancy against the saved agreement and never treat the edit as accepted
- **AND** the Coordinator restores the agreed requirement or starts a linked run after the revised agreement is approved

#### Scenario: A delivery checkbox changes

- **WHEN** a Builder checks off an ordinary delivery task outside the agreement
- **THEN** the task update does not alter the original agreement and ordinary clean-candidate rules apply

#### Scenario: Revise requirements independently of implementation

- **WHEN** a changed agreement is approved
- **THEN** the Coordinator starts a linked new run with a new original assignment and does not inherit eligible checks or approval
- **AND** the previous agreement and evidence remain inspectable and the existing scope decisions at repair limits remain required

### Requirement: Attach the selected project in place

The Factory SHALL accept `init` without subcommand parameters, read the
selected project's `.agent/project.json` in place and preserve the supplied
project choices. It SHALL generate a missing project ID, pin a missing
Factory revision and ensure only run storage is ignored by its added rule.

#### Scenario: First attachment from a linked worktree

- **WHEN** a Coordinator supplies only valid documents and checks and runs `init` from a linked worktree
- **THEN** the helper records a valid project ID derived from the repository name shared by its worktrees, even when the name contains unsupported characters
- **AND** it records the full selected Factory commit and ensures the exact `/.agent/runs/` ignore rule while keeping the configuration trackable

#### Scenario: Preserve project choices

- **WHEN** a valid ID or pin is supplied explicitly or a Coordinator repeats initialization after a Factory update
- **THEN** the helper preserves each supplied value, fills only missing identity fields and leaves an already attached project unchanged

#### Scenario: Missing or invalid project inputs

- **WHEN** the project configuration is missing or invalid, or run storage is already tracked
- **THEN** the helper explains the problem without overwriting the configuration or weakening the storage safeguards

### Requirement: Generate the run identity at start

The Factory SHALL generate and return a unique ID on every successful
`start`, save the required assignment and enter `building` directly.
The Coordinator SHALL need no further step before dispatching the Builder.

#### Scenario: Dispatch immediately

- **WHEN** the Coordinator starts a run with valid inputs and a nonempty assignment
- **THEN** the first assignment is on its first attempt with no repairs used and the Coordinator can dispatch the selected Builder immediately
- **AND** start itself neither launches a Builder nor records a Builder session

#### Scenario: Resume before the first dispatch

- **WHEN** the Coordinator starts a run and resumes it using the returned ID before dispatch
- **THEN** the handoff identifies the same run in building, and includes the saved assignment
- **AND** no Builder has been launched

#### Scenario: An interruption before dispatch

- **WHEN** the Coordinator returns after an interruption and the checkout or saved inputs have changed
- **THEN** the Coordinator checks the resume result and resolves any mismatches before dispatch
- **AND** an altered accepted agreement still prevents dispatch against the altered files

#### Scenario: Start again for the same change

- **WHEN** the Coordinator ends a run and starts another for the same change
- **THEN** the new run receives a different ID and both runs remain separately addressable

### Requirement: Complete only with every configured check

The Factory SHALL run every configured check on entry into verification. It
SHALL persist the pin first, keep each execution in its own
`checks/check-<execution-id>/` directory apart from worker reports, and return
failed or incomplete results clearly. Only a fresh passing Verifier verdict on
the pinned candidate, its inputs and the current full set SHALL permit
completion.

#### Scenario: Run only one check during development

- **WHEN** the Builder or Coordinator runs tests directly during development
- **THEN** those diagnostics do not satisfy the Factory's verification requirements
- **AND** integration captures all configured checks independently, including any checks previously run by hand

#### Scenario: Reconcile a changed configuration

- **WHEN** a project adds, removes or redefines a required check during delivery
- **THEN** the saved definitions remain binding and the Coordinator must restore them or start another run for the revised configuration

#### Scenario: Retry only failed and missing evidence

- **WHEN** a configured check fails on a valid pin
- **THEN** integration remains in verifying and reports the failure, continuing other configured checks while safe
- **AND** another explicit integrate on the same clean pin, agreement and attempt runs only failed and missing checks, including unfinished executions once accounted for
- **AND** valid earlier passes stay eligible, running another check clears any superseded review, and a repeat with every check passing neither reruns checks nor duplicates reports
- **AND** altered evidence, stale results, changed inputs or a moved candidate cannot be treated as an eligible pass or authorize a silent repin

#### Scenario: Rerun a check whose output was altered

- **WHEN** the saved output of a current check, passed or failed, was altered or removed and the Coordinator runs `integrate` on the same clean pin
- **THEN** the altered result stops counting, any review of it is withdrawn and integration runs that check again
- **AND** the altered files, the original record and the other passing results stay as they are

### Requirement: Use the checkout's sole active run

The Factory SHALL use the checkout's sole active run for `dispatch`,
`integrate`, `repair`, `cancel`, `complete` and `resume`. The Factory SHALL retain generated run IDs,
checkout ownership checks and evidence identity. Recovery and abandonment
SHALL identify an invocation in the selected active run. Resume SHALL return the
saved `framework_revision` and `role_settings` as top-level fields.

#### Scenario: Recover the saved launch choices

- **WHEN** a caller uses `resume` after the installation's local main or the role defaults change
- **THEN** the response includes the run's recorded Factory revision and role settings with their sources, even when reporting a helper mismatch
- **AND** inspection leaves the saved run unchanged

#### Scenario: Work in a linked worktree

- **WHEN** two worktrees each have an active run and older completed or cancelled runs
- **THEN** a delivery command targets only the active run in the selected worktree, including when it is blocked
- **AND** resume leaves completed and cancelled runs and their handoffs untouched

#### Scenario: Inspect a finished run

- **WHEN** someone investigates a completed or cancelled run
- **THEN** the instructions direct them to the saved or archived `handoff.md`, `run.json` and captured artifacts

#### Scenario: No safe selection

- **WHEN** an active run is required but no active run exists, the choice is ambiguous or an unsafe or incomplete record prevents reliable selection
- **THEN** the helper refuses with a diagnostic before dispatch or mutation and never guesses from recency
- **AND** the diagnostic distinguishes no active run from multiple active runs, identifying conflicting run IDs or a problematic record when applicable
- **AND** a fresh dispatch uses the selected snapshot without holding the Coordinator write lock for the worker's lifetime

#### Scenario: A Coordinator returns after replacement

- **WHEN** a delayed command targets the active run from a known different Coordinator thread or independently identifiable session
- **THEN** the Factory prevents unintended dispatch or mutation and explains how to inspect the handoff and explicitly record a takeover
- **AND** a returning Coordinator can inspect with resume and take over the active run via `resume --takeover` before continuing
- **AND** missing runtime identity alone does not prevent delivery

### Requirement: Change a run through separate commands

The Coordinator SHALL use separate `integrate`, `repair` and `cancel` commands.
Each SHALL enforce checkout locking and Coordinator identity, automatically
record meaningful history and retain tracing and evidence safeguards. Before initial integration, any Builder capable of changing the
candidate SHALL stop and its invocation SHALL settle. Only `cancel` SHALL
accept a positional explanation and only `repair` an assignment file.

#### Scenario: Integrate and verify the current implementation

- **WHEN** the Coordinator runs `integrate` on reviewed, committed work with no unresolved Builder invocation
- **THEN** Factory pins the clean candidate, enters verifying and executes the required checks
- **AND** the reviewed work may have been produced directly by the Coordinator
- **AND** the result identifies the candidate and check outcomes without committing files or automatically dispatching a Verifier
- **AND** a registered Builder report is optional

#### Scenario: Integrate after a failed Builder handoff

- **GIVEN** the Builder has stopped and its terminal failure or abandonment is recorded
- **WHEN** the Coordinator reviews and commits the candidate and runs `integrate`
- **THEN** the failed or missing Builder report does not prevent initial integration
- **AND** the integration and handoff preserve the failure and its invocation reference
- **AND** required checks and a fresh qualified Verifier report still govern completion

#### Scenario: Verify a previously integrated candidate

- **WHEN** the Coordinator retries integration on the current clean verification pin
- **THEN** Factory retries only outstanding required checks without requiring a new Builder invocation, commit or report

#### Scenario: Integration cannot proceed

- **WHEN** a Builder can still affect the candidate, its invocation needs recovery or abandonment, the candidate is dirty, the saved agreement is altered or another required safeguard fails
- **THEN** initial integration leaves the candidate unpinned, executes no required checks and identifies the blocker

#### Scenario: Repair the same assignment

- **WHEN** the Coordinator runs `repair` in an active run with no unfinished checks
- **THEN** the next attempt uses one repair and returns to building with the existing execution instructions, releasing the pin and invalidating previous verification
- **AND** no earlier verification or failure is needed

#### Scenario: Repair despite drift

- **WHEN** the candidate moved, a guide or check directory is missing or check output was altered, and the Coordinator runs `repair` or dispatches a Builder
- **THEN** the command goes ahead and shows each problem, and the Builder's opening lists the ones that remain
- **AND** an altered agreement, changed project configuration or changed Factory files still stop it
- **AND** integration, a Verifier review and completion still need the drift resolved

#### Scenario: Revise a Builder assignment

- **WHEN** the Coordinator supplies `repair FILE`
- **THEN** the Factory starts the new assignment in building, preserves earlier records, releases the pin and uses one repair of the run
- **AND** the brief supplements the original agreement, may repeat an earlier brief and cannot reset the count

#### Scenario: Cancel active work

- **WHEN** the Coordinator runs `cancel [REASON]` on an active run including during recovery
- **THEN** the run ends as cancelled without requiring a passing result, replaying a command or adopting current files
- **AND** local history records the supplied explanation or a generated cancellation message when omitted
- **AND** the explanation does not affect acceptance or enter tracing payloads
- **AND** the Coordinator is responsible for accounting for any surviving workers first

#### Scenario: Continue checkpointing progress

- **WHEN** a Coordinator performs a meaningful delivery action
- **THEN** the Factory saves history, applicable tracing and the handoff without a public checkpoint, manual blocker, or standalone note operation
- **AND** only successful complete grants completion

### Requirement: Give each part of the run record one owner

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

#### Scenario: Pass over a finished earlier record

- **WHEN** the checkout holds a completed or cancelled run recorded without the three sections
- **THEN** it does not block starting or selecting another run, and stays unchanged

### Requirement: Report the state of a run as facts

The Factory SHALL report the phase, observed checkout, pinned candidate,
mismatches, constraints, unresolved invocations, outstanding checks and
repairs used and allowed. It SHALL NOT suggest a next step. The command
result, the handoff and `resume` SHALL agree for the same state and
observations. A refused command MAY say how to resolve the refusal.
Inspection with `resume` SHALL leave the run record unchanged.

#### Scenario: Read the state after a failed check

- **WHEN** a configured check fails and the Coordinator reads the integration result, the handoff or `resume`
- **THEN** each names the outstanding check and the constraint it causes
- **AND** the Coordinator decides whether to retry, repair, request a review or cancel

#### Scenario: Read the state from a command that starts work

- **WHEN** the Coordinator starts a run or dispatches a worker
- **THEN** the response includes the same state that `resume` would report
- **AND** a dispatch keeps the worker's own settings differences apart from the mismatches of the run

#### Scenario: Inspect a run that another Coordinator owns

- **WHEN** a Coordinator that does not own the run uses `resume`
- **THEN** the response says so and the shared handoff does not

#### Scenario: Read the state with a worker outstanding

- **WHEN** a Builder or Verifier invocation is running or awaits reconciliation, including after a takeover
- **THEN** `resume` and the handoff identify the invocation and its observed outcome
- **AND** completion does not rely on an earlier review while a newer one is pending

#### Scenario: Read a finished run

- **WHEN** a run completes or is cancelled
- **THEN** its handoff shows the final phase and the preserved evidence
