# Accepted run inputs

## Purpose

Define how the Factory protects the accepted agreement during building, pins a clean candidate at integration and verifies it against the saved inputs.

## Requirements

### Requirement: Verification follows the accepted inputs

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

#### Scenario: Obsolete agreement options

- **WHEN** the caller supplies `--change`, `--accepted-revision` or `--assignment` to start
- **THEN** the helper refuses before creating a run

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
- **AND** the CLI rejects `--version`, `--framework` and `start --change-id`

### Requirement: Validate Factory records by their contents

The Factory SHALL use project configurations, run records and Verifier
reports without requiring, emitting or interpreting a `format_version` field.
It SHALL retain the other input, checkout, revision and evidence checks.

#### Scenario: Deliver without format markers

- **WHEN** a valid project configuration and a valid passing Verifier report omit the field
- **THEN** attachment, start, resume, worker report registration and completion work with the required eligible checks
- **AND** the new run record has no format marker

#### Scenario: Reject invalid records

- **WHEN** a configuration lacks required inputs, a run belongs to another checkout or a Verifier omits required evidence fields
- **THEN** the corresponding operation still refuses the invalid record

### Requirement: Attach a project in place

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

#### Scenario: Refuse obsolete import options

- **WHEN** the caller supplies `init --config` or `init --ref`
- **THEN** the CLI rejects the invocation without changing project files

### Requirement: Configure a project with documents and checks

The Factory SHALL require only a nonempty flat `documents` list of canonical
project-relative files and a nonempty `checks` list of named argument arrays
for attachment. It SHALL retain document and configuration integrity checks
and optional role overrides. Project configuration SHALL no longer define
`execution_scope` or the per-assignment `repair_limit` option.

#### Scenario: Snapshot the supplied files

- **WHEN** a run starts with repeated document paths and a root `AGENTS.md`
- **THEN** the Factory captures each configured document and the root instructions once, without guessing additional document paths
- **AND** changing a captured document invalidates the previous verification

#### Scenario: Default and override check settings

- **WHEN** a check supplies only a unique `id` and nonempty `argv`
- **THEN** it runs in the project root with a timeout of 300 seconds
- **AND** valid explicit `cwd` and `timeout_seconds` values take precedence, the captured evidence records the effective settings and the project file omits any implicit defaults

#### Scenario: Reject incomplete or unsafe input

- **WHEN** documents are grouped, empty, missing or outside the project, or checks are empty, duplicated, malformed or use invalid overrides
- **THEN** the Factory refuses the configuration before creating an attachment or accepting a run

#### Scenario: Remove a per-assignment setting

- **WHEN** the project supplies the obsolete `repair_limit` setting for a new attachment or run
- **THEN** the helper tells the caller to remove the setting before proceeding and never interprets it as a run-wide limit

### Requirement: Generate run identity and the first action

The Factory SHALL generate and return a unique ID on every successful
`start`, save the required assignment and enter `building` directly.
The handoff SHALL direct the Coordinator to dispatch the Builder without
an initial checkpoint. The Factory SHALL remove the `ready` phase and
continue to reject `start --run` and `start --next`.

#### Scenario: Dispatch immediately

- **WHEN** the Coordinator starts a run with valid inputs and a nonempty assignment
- **THEN** the first assignment is on its first attempt with no repairs used and the Coordinator can dispatch the selected Builder immediately
- **AND** start itself neither launches a Builder nor records a Builder session

#### Scenario: Resume before the first dispatch

- **WHEN** the Coordinator starts a run and resumes it using the returned ID before dispatch
- **THEN** the handoff identifies the same run in building, includes the saved assignment and explains how to dispatch the Builder
- **AND** no Builder has been launched and the handoff needs no caller-supplied next action

#### Scenario: An interruption before dispatch

- **WHEN** the Coordinator returns after an interruption and the checkout or saved inputs have changed
- **THEN** the Coordinator checks the resume result and resolves any mismatches before dispatch
- **AND** an altered accepted agreement still prevents dispatch against the altered files

#### Scenario: Start again for the same change

- **WHEN** the Coordinator ends a run and starts another for the same change
- **THEN** the new run receives a different ID and both runs remain separately addressable

#### Scenario: Obsolete start options

- **WHEN** a caller supplies either `--run` or `--next` to `start`
- **THEN** the CLI refuses before creating a run

### Requirement: Require all configured checks for completion

The Factory SHALL run every configured check on successful entry into
verification. It SHALL persist the pin before launching commands, retain
each attempt's evidence and return failed or incomplete results clearly.
Each captured execution SHALL have its own `checks/check-<execution-id>/`
directory within the run. Worker reports SHALL remain separate artifacts.
Only a fresh passing Verifier verdict citing the current full set and
the pinned candidate and inputs SHALL permit completion.

#### Scenario: Run only one check during development

- **WHEN** the Builder or Coordinator runs tests directly during development
- **THEN** those diagnostics do not satisfy the Factory's verification requirements
- **AND** integration captures all configured checks independently, including any checks previously run by hand

#### Scenario: Reconcile a changed configuration

- **WHEN** a project adds, removes or redefines a required check during delivery
- **THEN** the saved definitions remain binding and the Coordinator must restore them or start another run for the revised configuration

#### Scenario: Reject removed flags

- **WHEN** a caller tries the removed check or checkpoint commands or obsolete manual check selection
- **THEN** the Factory refuses before mutation or command execution

#### Scenario: Retry only failed and missing evidence

- **WHEN** a configured check fails on a valid pin
- **THEN** integration remains in verifying and reports the failure, continuing other configured checks while safe
- **AND** another explicit integrate on the same clean pin, agreement and attempt runs only failed and missing checks, including unfinished executions once accounted for
- **AND** valid earlier passes stay eligible, running another check clears any superseded review, and a repeat with every check passing neither reruns checks nor duplicates reports
- **AND** altered evidence, stale results, changed inputs or a moved candidate cannot be treated as an eligible pass or authorize a silent repin

### Requirement: Select the active run in the checkout

The Factory SHALL use the checkout's sole active run for `dispatch`,
`integrate`, `repair`, `cancel`, `complete` and `resume`. The CLI SHALL reject
`--run ID` without aliases. The Factory SHALL retain generated run IDs,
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
- **AND** `resume --run ID` is rejected before refreshing a handoff or modifying any run, even when an active run exists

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

#### Scenario: Retry a saved trace

- **WHEN** the caller tries to use a saved Claude session ID for a manual publication or nesting retry
- **THEN** dispatch refuses the removed operation even if the original run has ended and a different run is active
- **AND** automatic integration work remains tied to the original capture independently of active-run selection

### Requirement: Derive the next action from current progress

The Factory SHALL reject `checkpoint --next` before mutation and derive
next-action guidance from the current run and evidence. The command
result, generated handoff and `resume` SHALL agree for the same state and
observations. Guidance SHALL neither execute a step nor change eligibility,
control flow or approval. Inspection with resume SHALL preserve the authoritative run record.

#### Scenario: Follow verification to completion

- **WHEN** the Coordinator integrates reviewed work and moves to verifying without supplying a next action
- **THEN** guidance points to explicit integration retries for failed or missing checks and then fresh verification when all latest required results qualify
- **AND** after a matching eligible passing review the guidance points to completion, never another Builder dispatch
- **AND** a failed, inconclusive, superseded or invalid review does not suggest that approval is complete

#### Scenario: Recover and finish

- **WHEN** a run has unfinished checks, unexpected input changes or drift from a pinned verification candidate, blockers or an exhausted repair budget
- **THEN** guidance surfaces the applicable inspection or recovery step before ordinary delivery and respects existing recovery safeguards
- **AND** a repair or new assignment gives guidance for the current attempt and ignores superseded evidence
- **AND** completed and cancelled runs give terminal guidance without directing further delivery

#### Scenario: Inspect an unsettled Builder

- **WHEN** a Builder is still running or the active attempt has an unregistered capture or an unresolved interrupted invocation
- **THEN** resume and the handoff identify the outstanding invocation, the observable outcome and whether to wait, recover or account for the stopped worker
- **AND** a settled failed handoff stays visible alongside the guidance for reviewed work

#### Scenario: Inspect a pending Verifier review

- **WHEN** a newer Verifier invocation is awaiting a return or reconciliation for the current integrated candidate
- **THEN** resume and the handoff identify the invocation and its available recovery step and withhold completion guidance based on the earlier review
- **AND** this guidance persists after a Coordinator takeover until the newer invocation is reconciled

#### Scenario: Reject the removed option

- **WHEN** the caller supplies `--next` to checkpoint, including alongside another valid change
- **THEN** the CLI refuses before changing run state or the handoff and does not expose a replacement override

### Requirement: Use explicit commands for lifecycle decisions

The Coordinator SHALL use separate `integrate`, `repair` and `cancel` commands.
Each SHALL enforce checkout locking and Coordinator identity, automatically
record meaningful history, derive guidance and retain tracing and evidence
safeguards. Before initial integration, any Builder capable of changing the
candidate SHALL stop and its invocation SHALL settle. Only `cancel` SHALL
accept a positional explanation and only `repair` an assignment file.
Obsolete flags and commands SHALL be rejected.

#### Scenario: Reject obsolete explanations before changing a run

- **WHEN** the Coordinator supplies `--report` or `--session-id` to `integrate`, `--reason` to `integrate`, `repair` or `cancel`, a positional explanation to `integrate`, or obsolete `--assignment` to `repair`
- **THEN** the CLI reports a usage error without changing the run or executing checks

#### Scenario: Integrate and verify the current implementation

- **WHEN** the Coordinator runs `integrate` on reviewed, committed work with no unresolved Builder invocation
- **THEN** Factory pins the clean candidate, enters verifying and executes the required checks
- **AND** the reviewed work may have been produced directly by the Coordinator
- **AND** the result identifies the candidate, check outcomes and next action without committing files or automatically dispatching a Verifier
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

- **WHEN** the Coordinator runs `repair` after verification or an eligible constrained result
- **THEN** the next attempt consumes the existing repair budget and returns to building with the existing execution instructions, releasing the pin and invalidating previous verification
- **AND** exhausted limits and other safeguards stay in force

#### Scenario: Materially revise a Builder assignment

- **WHEN** the Coordinator supplies `repair FILE` for a materially revised brief
- **THEN** the Factory starts the new assignment in building, preserves earlier records, releases the pin and consumes the existing run-wide allowance once
- **AND** identical briefs, renaming and repeating a previous assignment cannot reset the budget and the revised brief supplements the original agreement

#### Scenario: Cancel active work

- **WHEN** the Coordinator runs `cancel [REASON]` on an active run including during recovery
- **THEN** the run ends as cancelled without requiring a passing result, replaying a command or adopting current files
- **AND** local history records the supplied explanation or a generated cancellation message when omitted
- **AND** the explanation does not affect acceptance or enter tracing payloads
- **AND** the Coordinator is responsible for accounting for any surviving workers first

#### Scenario: Continue checkpointing progress

- **WHEN** a Coordinator performs a meaningful delivery action
- **THEN** the Factory saves history, applicable tracing and handoff guidance without a public checkpoint, manual blocker, or standalone note operation
- **AND** only successful complete grants completion

### Requirement: Pin the feature candidate only at integration

The Factory SHALL retain the starting commit for history. It SHALL have no
pinned candidate while building. Only a successful `integrate` SHALL pin
a clean reviewed feature commit and its verification inputs. A shared target
branch moving independently SHALL have no effect on that pin.

#### Scenario: Work freely during building

- **WHEN** the Coordinator edits ordinary files, creates commits, incorporates parallel work or updates ordinary configured guides during building
- **THEN** normal progress, Builder reporting, resume and external development diagnostics work without adopting the checkout, even with uncommitted work
- **AND** handoff and resume distinguish the observed checkout from a pinned candidate and do not treat ordinary development as a mismatch
- **AND** the helper still protects selected requirements, project identity, saved assignment, Factory revision, role selections and evidence integrity

#### Scenario: Integrate the reviewed checkout

- **WHEN** the Coordinator successfully integrates a clean committed checkout
- **THEN** the Factory pins that commit and snapshots ordinary committed document changes for verification
- **AND** only Factory checks captured during verification with matching clean before and after states, inputs, required checks, output integrity and attempt can qualify
- **AND** dirty checks, superseded evidence and stale reviews cannot count, and a failed integration leaves no pin

#### Scenario: Protect the reviewed result

- **WHEN** the feature checkout changes while verifying
- **THEN** the helper reports the difference and refuses to credit checks or complete against the changed state
- **AND** the Coordinator can restore the pinned state or explicitly return to building under the existing repair or new assignment rules, even if the checkout already changed
- **AND** returning to building releases the pin and invalidates previous verification without erasing history, and requires another integration

#### Scenario: Acknowledge an interrupted check

- **WHEN** a previous integration left a running check without a final outcome
- **THEN** ordinary resume reports unfinished work and available process details without mutating run state or replaying anything
- **AND** the Coordinator investigates side effects and ensures surviving workers and descendants have stopped before deliberately retrying integrate or cancelling
- **AND** that action accounts for interrupted executions without an acknowledgement flag, preserves valid passes, and respects the checkout lock and existing pin
- **AND** no other operation can silently credit an unfinished execution or start overlapping verification

### Requirement: Derive delivery constraints from evidence

The Factory SHALL determine outstanding constraints from observable state,
validation, evidence and repair limits. It SHALL expose their causes and
available recovery steps without a mutable manual blocker list.

#### Scenario: Failure and recovery

- **WHEN** required evidence fails, a limit is exhausted or checkout integrity is in doubt
- **THEN** the affected operations remain protected and inspection, permitted recovery and cancellation remain possible
- **AND** resolving a condition needs no separate unblock operation, changes no unrelated condition and never bypasses fresh verification

#### Scenario: Explicit takeover

- **WHEN** a replacement Coordinator requests `resume --takeover` on the active run
- **THEN** the Factory records the new available identity, keeps existing selections, history and evidence, and protects against known displaced Coordinators
- **AND** ordinary resume cannot transfer ownership or trigger retries

### Requirement: Count repairs across the entire run

The Factory SHALL allow up to ten repairs per run across all assignments.
Each successful repair SHALL consume exactly one repair. A revised assignment
SHALL retain the run total and receive a distinct assignment identity. A run
SHALL keep its counter through integration, inspection and Coordinator takeover.
Existing verification safeguards and the need for fresh evidence after repair
SHALL continue to apply.

#### Scenario: Continue the same assignment

- **WHEN** the Coordinator starts a run and later makes three eligible repairs to the same assignment
- **THEN** the fourth attempt is available and the handoff shows three of ten repairs used
- **AND** the Coordinator needs no replacement brief to continue

#### Scenario: Revise the brief within the same agreement

- **WHEN** a run has used three repairs and the Coordinator supplies a materially revised assignment with `repair FILE`
- **THEN** the new assignment starts at attempt one with four of ten repairs used across the run
- **AND** superseded evidence remains inspectable and cannot satisfy the new attempt

#### Scenario: Preserve the count during recovery

- **WHEN** the Coordinator retries checks on the same candidate, inspects the run, takes over or submits a rejected repair request
- **THEN** the repair count stays unchanged

#### Scenario: Finish the final attempt or stop for a scope decision

- **WHEN** the Coordinator has used ten repairs
- **THEN** either form of another repair is refused without starting a new attempt
- **AND** the current attempt can still be integrated, verified and completed if eligible
- **AND** inspection and cancellation remain available and the Coordinator needs a human scope decision before replacement work

### Requirement: Derive independent verification scenarios

The first Verifier SHALL derive a few scenarios from the accepted outcomes and
pre-change behavior before reading implementation material. The Coordinator
SHALL open the review with the agreement and necessary evidence references,
without priming the Verifier with the Builder's implementation or conclusions.
The Verifier SHALL summarize its scenarios and their support in existing findings.
The Verifier SHALL own each diagnostic through a result or a concrete blocker.

#### Scenario: Establish expectations before reading implementation material

- **WHEN** the Verifier starts the initial review of an integrated candidate
- **THEN** the Coordinator supplies the pinned role instructions, accepted agreement, authoritative requirements and necessary review and evidence references, omitting Builder conclusions, solution summaries, inline implementation diffs and implementation tests
- **AND** before reading the implementation diff, Builder report or implementation tests, the Verifier reads the agreement and authoritative requirements and identifies each scenario's concrete inputs, expected observable result, its basis in the accepted requirements or relevant pre-change behavior, and what would falsify success
- **AND** it considers representative cases, boundaries, failures, interactions and regression risks as appropriate to scope, then examines the implementation and captured evidence against its expectations
- **AND** it exercises representative scenarios through the interface consumers use where practical and considers relevant behavior before and after the changed code, including failure paths that bypass it

#### Scenario: Investigate and report a coverage gap

- **WHEN** captured checks leave a scenario uncovered
- **THEN** the Verifier chooses, prepares and runs a focused diagnostic where practical, preserving the pinned candidate and shared evidence
- **AND** it uses a substitute when useful to isolate a dependency or reproduce a condition while still exercising the behavior under review
- **AND** if the first route cannot run and a practical alternative is available within its authority and review constraints, it pursues that alternative
- **AND** existing findings identify which scenarios are supported by executed evidence or inspection, what the diagnostics establish and what remains unresolved

#### Scenario: Escalate a diagnostic blocker

- **WHEN** a diagnostic cannot make further meaningful progress within the available permissions, environment and review constraints
- **THEN** the Verifier records the attempted diagnostic, the observed blocker, the affected expectation and the prerequisite that would allow it to proceed
- **AND** if resolving the blocker requires authorization, environment access or a project decision, the Coordinator handles that prerequisite within the existing workflow
- **AND** when the prerequisite is available, the Verifier resumes or rechecks the diagnostic and owns the verdict for the current review

#### Scenario: Follow up after a change to the candidate

- **WHEN** the Verifier reviews a repair or other follow-up
- **THEN** it reuses the scenarios and preserves their expectations from the earlier review, supplementing them with applicable repair and regression cases
- **AND** it explains any material revisions to those expectations in existing findings and identifies the independent evidence justifying them
- **AND** existing requirements for the current candidate, current evidence and a new verdict still apply

### Requirement: Ground the verdict in evidence for core requirements

The Verifier SHALL require evidence for every core requirement before passing.
A requirement is core when leaving it unconfirmed prevents establishing the
accepted outcome, including behavior the agreement requires preserving. An
unresolved core requirement SHALL warrant an inconclusive verdict unless
evidence establishes an acceptance failure. Missing mandatory captured
evidence SHALL also warrant an inconclusive verdict in the absence of an
established acceptance failure.

#### Scenario: Required checks pass but leave a core outcome unresolved

- **GIVEN** every configured check has eligible passing evidence
- **WHEN** practical diagnostics and source inspection leave a core requirement unresolved
- **THEN** the Verifier returns `inconclusive` and records a blocking omission identifying the requirement, the evidence gap and what would resolve it
- **AND** completion remains unavailable until the current evidence supports an eligible passing review

#### Scenario: Source inspection establishes the expected behavior

- **GIVEN** direct execution of a core scenario is impractical
- **WHEN** inspection establishes the observable result by tracing the current candidate from the relevant inputs and state through the behavior in question
- **THEN** the Verifier may rely on that inspection and explains the path, the relevant assumptions and why it establishes the result
- **AND** the inspection carries no credit for a missing mandatory captured check

#### Scenario: Evidence contradicts the accepted outcome

- **WHEN** evidence establishes an unmet accepted requirement or an acceptance-blocking regression
- **THEN** the Verifier returns `fail`, cites the contradictory evidence and reports any other unresolved omissions

#### Scenario: Optional coverage remains unavailable

- **GIVEN** the evidence supports the core requirements and all mandatory captured checks qualify
- **WHEN** remaining uncertainty concerns optional coverage or a hypothetical concern with no bearing on the accepted outcome
- **THEN** the Verifier may pass and records the limitation as non-blocking

### Requirement: Keep each part of the run record with one owner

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

#### Scenario: Refuse the earlier format

- **WHEN** a command selects, starts beside or names an unfinished run recorded without the three sections
- **THEN** it refuses before writing, and identifies the record and its Factory revision when available
- **AND** the record stays unchanged for use with its matching helper

#### Scenario: Pass over a finished earlier record

- **WHEN** the checkout holds a completed or cancelled run recorded without the three sections
- **THEN** it does not block starting or selecting another run, and stays unchanged
