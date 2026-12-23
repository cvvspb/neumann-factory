# Accepted run inputs

## Purpose

Define how the Factory protects the accepted agreement during building, pins a clean candidate at integration and verifies it against the saved inputs.

## Requirements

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

### Requirement: Pin the feature candidate only at integration

The Factory SHALL retain the starting commit for history. It SHALL have no
pinned candidate while building. Only a successful `integrate` SHALL pin
a clean reviewed feature commit and its verification inputs. A shared target
branch moving independently SHALL have no effect on that pin.

#### Scenario: Work freely during building

- **WHEN** the Builder edits ordinary files or configured guides, or the Coordinator commits its work or incorporates parallel work, during building
- **THEN** normal progress, Builder reporting, resume and external development diagnostics work without adopting the checkout, even with uncommitted work
- **AND** handoff and resume distinguish the observed checkout from a pinned candidate and do not treat ordinary development as a mismatch
- **AND** the helper still protects the saved agreement, project identity, role selections and evidence integrity

#### Scenario: Integrate the reviewed checkout

- **WHEN** the Coordinator successfully integrates a clean committed checkout
- **THEN** the Factory pins that commit and snapshots the committed guides and project configuration for verification
- **AND** only Factory checks captured during verification with matching clean before and after states, inputs, required checks, output integrity and attempt can qualify
- **AND** dirty checks, superseded evidence and stale reviews cannot count, and a failed integration leaves no pin

#### Scenario: Protect the reviewed result

- **WHEN** the feature checkout changes while verifying
- **THEN** the helper reports the difference and refuses to credit checks or complete against the changed state
- **AND** the Coordinator can restore the pinned state or explicitly return to building under the existing repair or new assignment rules, even if the checkout already changed
- **AND** returning to building releases the pin and invalidates previous verification without erasing history, and requires another integration

#### Scenario: Acknowledge an interrupted check

- **WHEN** a previous integration left a check without a final outcome
- **THEN** ordinary `resume` reports it, its process group and whether it still runs, without changing run state or replaying anything
- **AND** while it runs, integration, repair, amendment, dispatch, cancellation and completion refuse and name its process group
- **AND** once it has stopped, the next of these commands records it as interrupted without a confirmation from the Coordinator
- **AND** a retry preserves valid passes and respects the checkout lock and the existing pin
- **AND** an interrupted check never counts and two verifications never overlap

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
Checks and verification SHALL be fresh after a repair.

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

### Requirement: Attach a project with documents and checks

The Factory SHALL require only a nonempty flat `documents` list of canonical
project-relative files and a nonempty `checks` list of named argument arrays
for attachment. It SHALL retain document and configuration integrity checks
and optional role overrides.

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

### Requirement: Verify against the saved agreement

The Factory SHALL save the readable, nonempty original assignment from
`start FILE [--overrides FILE]`. The agreement SHALL be that original, which
never changes, and any amendment the user approves. It SHALL stay available
through all attempts, and checks and verification SHALL be bound to it.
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
- **THEN** it cannot be accepted as a new agreement or reused to qualify evidence, and the same holds for an amendment
- **AND** ordinary delivery refuses to proceed and resume identifies the discrepancy

#### Scenario: A selected acceptance example changes during a run

- **WHEN** a project file referenced by the original agreement changes during delivery
- **THEN** agents resolve the discrepancy against the saved agreement and never treat the edit as accepted
- **AND** the Coordinator restores the agreed requirement or adds an amendment that the user approved

#### Scenario: A delivery checkbox changes

- **WHEN** a Builder checks off an ordinary delivery task outside the agreement
- **THEN** the task update does not alter the original agreement and ordinary clean-candidate rules apply

#### Scenario: Revise requirements independently of implementation

- **WHEN** the user approves a changed agreement
- **THEN** the Coordinator amends it in the same run, and no earlier check or approval counts for it
- **AND** the original agreement and earlier evidence remain inspectable and the repair limit still applies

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

- **WHEN** a project commits an added, removed or redefined check or another configuration change before integration
- **THEN** integration adopts the committed configuration as it adopts guides and runs every check it defines
- **AND** the run status, handoff, Verifier opening and completion show each changed setting with its earlier and new value
- **AND** a change of project identity is refused, and a change after integration needs `repair` before it can be adopted
- **AND** the roles saved at the start of the run stay as they are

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
checkout ownership checks and evidence identity. Resume SHALL return the
saved `framework_revision` and `role_settings` as top-level fields.

#### Scenario: Recover the saved launch choices

- **WHEN** a caller uses `resume` after the installation's local main or the role defaults change
- **THEN** the response includes the run's recorded Factory revision and role settings with their sources, even when the running Factory cannot be used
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

#### Scenario: Another file sits beside the runs

- **WHEN** `.agent/runs/` holds a file that is no run, such as `.DS_Store`
- **THEN** every command works as it does without that file and leaves it in place

#### Scenario: A Coordinator returns after replacement

- **WHEN** a delayed command targets the active run from a known different Coordinator thread or independently identifiable session
- **THEN** the Factory prevents unintended dispatch or mutation and explains how to inspect the handoff and explicitly record a takeover
- **AND** a returning Coordinator can inspect with resume and take over the active run via `resume --takeover` before continuing
- **AND** missing runtime identity alone does not prevent delivery

### Requirement: Change a run through separate commands

The Coordinator SHALL use separate `integrate`, `repair`, `amend` and `cancel`
commands. Each SHALL enforce checkout locking and Coordinator identity,
record history and retain tracing and evidence safeguards. Any Builder capable
of changing the candidate SHALL stop before initial integration. Only `cancel`
SHALL accept a positional explanation.

#### Scenario: Integrate and verify the current implementation

- **WHEN** the Coordinator runs `integrate` on reviewed, committed work with no running Builder
- **THEN** Factory pins the clean candidate, enters verifying and executes the required checks
- **AND** the result identifies the candidate and check outcomes without committing files or automatically dispatching a Verifier
- **AND** a missing Builder report is shown and does not stop integration

#### Scenario: Integrate after a failed Builder handoff

- **GIVEN** the Builder has stopped without a usable report
- **WHEN** the Coordinator reviews and commits the candidate and runs `integrate`
- **THEN** the failed or missing Builder report does not prevent initial integration
- **AND** the integration and handoff preserve the failure and its invocation reference
- **AND** required checks and a fresh qualified Verifier report still govern completion

#### Scenario: Verify a previously integrated candidate

- **WHEN** the Coordinator retries integration on the current clean verification pin
- **THEN** Factory retries only outstanding required checks without requiring a new Builder invocation, commit or report

#### Scenario: Integration cannot proceed

- **WHEN** a Builder is still running, the candidate is dirty, the saved agreement is altered or another required safeguard fails
- **THEN** initial integration leaves the candidate unpinned, executes no required checks and identifies the blocker

#### Scenario: Repair the same assignment

- **WHEN** the Coordinator runs `repair` in an active run with no running check
- **THEN** the next attempt uses one repair and returns to building with the existing execution instructions, releasing the pin and invalidating previous verification
- **AND** no earlier verification or failure is needed

#### Scenario: Repair despite drift

- **WHEN** the candidate moved, a guide or check directory is missing or check output was altered, and the Coordinator runs `repair` or dispatches a Builder
- **THEN** the command goes ahead and shows each problem, and the Builder's opening lists the ones that remain
- **AND** an altered agreement, a changed project identity or uncommitted Factory files still stop it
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
- **AND** a running check still stops the command, and the Coordinator is responsible for any surviving worker

#### Scenario: Continue checkpointing progress

- **WHEN** a Coordinator performs a meaningful delivery action
- **THEN** the Factory saves history, applicable tracing and the handoff without a public checkpoint, manual blocker, or standalone note operation
- **AND** only successful complete grants completion

### Requirement: Give each part of the run record one owner

The Factory SHALL save a run as one `run.json` with the sections `run`,
`evidence` and `sessions`. Only the owning module SHALL read or write the
contents of its section. Each save SHALL replace all three sections together.
A worker report SHALL be saved once, in `sessions`, with the invocation that
wrote it.

#### Scenario: Save a worker return

- **WHEN** a Verifier return is registered
- **THEN** one save records the report with its settled invocation, and no other section repeats it
- **AND** later readers find it through that invocation

#### Scenario: Refuse a worker return

- **WHEN** a Verifier return is invalid, stale or cannot be attributed
- **THEN** no approval remains for the run and the problem is recorded with that invocation
- **AND** the review can be repeated with a new invocation

#### Scenario: Read a run from outside delivery

- **WHEN** landing or Observer feedback needs the state of a run
- **THEN** it uses the summaries and completion answer of the owning modules
- **AND** it holds no separate copy of the completion rules

#### Scenario: Pass over a finished earlier record

- **WHEN** the checkout holds a run whose record says that it completed or was cancelled, in this or an earlier format, even if the rest of the record is damaged
- **THEN** it does not block starting or selecting another run, and stays unchanged
- **AND** a run folder whose phase cannot be read is refused by name, because it could be the active run
- **AND** the active run is still validated in full

#### Scenario: Open an unfinished run in an earlier format

- **WHEN** a command selects an unfinished run whose record has no integration number
- **THEN** the Factory refuses before any change and names the Factory revision that created it
- **AND** it does not convert the record

### Requirement: Report the state of a run as facts

The Factory SHALL report the phase, observed checkout, pinned candidate,
amendments, configuration changes, Factory versions, mismatches, constraints,
unresolved invocations, outstanding checks and repairs used and allowed. It
SHALL NOT suggest a next step. The command result, the handoff and `resume`
SHALL agree for the same state. `resume` SHALL leave the run record unchanged.

#### Scenario: Read the state after a failed check

- **WHEN** a configured check fails and the Coordinator reads the integration result, the handoff or `resume`
- **THEN** each names the outstanding check and the constraint it causes
- **AND** the Coordinator decides whether to retry, repair, request a review or cancel

#### Scenario: Read the state with a worker outstanding

- **WHEN** a Builder or Verifier invocation is running or its outcome is not yet recorded, including after a takeover
- **THEN** `resume` and the handoff identify the invocation and its observed outcome
- **AND** completion does not rely on an earlier review while a newer one is pending

#### Scenario: Read a finished run

- **WHEN** a run completes or is cancelled
- **THEN** its handoff shows the final phase and the preserved evidence

#### Scenario: Read the state from any delivery command

- **WHEN** the Coordinator runs `start`, `dispatch`, `integrate`, `repair` or `amend`
- **THEN** the result includes the state of the run, which `dispatch` returns under `run`
- **AND** it names a required check that has no current result as missing, without showing an earlier attempt's pass

#### Scenario: Read a refusal

- **WHEN** a command is refused and there is a way to resolve the refusal
- **THEN** its error message MAY name it
- **AND** saved state, the handoff and worker openings hold the problem alone

#### Scenario: Another Coordinator inspects the run

- **WHEN** a known different Coordinator runs `resume`
- **THEN** the response alone adds that the run belongs to another Coordinator, and the shared handoff does not

#### Scenario: Read the state while another command works

- **WHEN** the Coordinator runs `resume` while another command holds the checkout, such as `integrate` running its checks
- **THEN** it returns the last saved state with the present observations and says that another command is running
- **AND** it does not describe a check of that command as interrupted
- **AND** it changes no file, including the handoff
- **AND** every other delivery command, including `resume --takeover`, still refuses

#### Scenario: Observe an untracked Git repository

- **WHEN** the project contains an untracked Git repository
- **THEN** the observed checkout lists it as an untracked path and is not clean
- **AND** starting, resuming, repairing and dispatching a Builder work as with any untracked file, and integration refuses

### Requirement: Amend the agreement within a run

The Coordinator SHALL add an amendment with `amend FILE --approval TEXT`,
quoting the user's approval. The Factory SHALL leave the original unchanged,
protect the amendment by its hash and return the run to building. Earlier
checks and reviews SHALL stop counting. An amendment SHALL use no repair.
A worker SHALL have no command that changes the agreement and SHALL say in its
report if it finds the agreement wrong.

#### Scenario: Amend in the user's words

- **WHEN** the user approves a change to the agreement and the Coordinator runs `amend` with their words
- **THEN** the run continues in building without a pin, with its original, amendments and earlier evidence intact
- **AND** later workers read the original with every amendment, and the Verifier judges the candidate against both
- **AND** the run status, handoff and completion show each amendment beside the quoted words

#### Scenario: Refuse an amendment without the user's words

- **WHEN** the amendment is empty, the approval is missing or blank, or a known different Coordinator runs the command
- **THEN** the Factory refuses it and the run stays as it was

#### Scenario: An amendment changes on disk

- **WHEN** a saved amendment is altered or missing
- **THEN** delivery refuses to proceed and `resume` identifies it

#### Scenario: Amend while a worker runs

- **WHEN** a worker returns a report for the agreement as it stood before an amendment
- **THEN** the report stays inspectable and does not count

### Requirement: Leave project changes to the Builder

The Coordinator SHALL NOT edit the project's files during a run. The Builder
SHALL make every change to code, tests, guides and configuration, including
repairs. The Coordinator SHALL write assignments, briefs, amendments and
delivery checklists, review the Builder's work and commit it. The Factory SHALL
report changes that no Builder report covers and SHALL NOT refuse them.

#### Scenario: One runtime for every role

- **WHEN** the user asks for the same runtime or model in every role, or asks one agent to run the whole process
- **THEN** the Coordinator still dispatches a separate Builder and a separate Verifier with those settings

#### Scenario: Review finds a problem

- **WHEN** the Coordinator's review, a check or the Verifier finds a problem in the project's files
- **THEN** the Coordinator gives the findings to the Builder in a brief, after `repair` if the candidate is pinned
- **AND** the Coordinator makes no fix itself, however small

#### Scenario: No Builder can run

- **WHEN** the selected Builder runtime cannot start or finish the work
- **THEN** the Coordinator tells the user what failed and what it recommends, and does not write the change itself

#### Scenario: Integrate changes without a Builder report

- **WHEN** `integrate` pins a commit that differs from the previously integrated commit, or from the starting commit at the first integration, and no Builder report was registered since then
- **THEN** integration goes ahead and records that no Builder report covers the changes between the two commits
- **AND** the results of `integrate`, `resume` and `complete` list it under `unreported_changes`, and the handoff shows it
- **AND** the entry stays for the rest of the run, including after a repair, an amendment and a later Builder report

#### Scenario: Integrate changes with a Builder report

- **WHEN** a Builder report was registered since the previous integration, or since the start at the first integration
- **THEN** integration adds no entry
- **AND** integrating the same commit again or retrying checks on the pin adds none either

### Requirement: Count only results of the pinned integration

`integrate` SHALL number each integration when it pins a candidate. Each check
and each worker invocation SHALL carry the number in force when it started. The
Factory SHALL work out whether a result counts from that number, the order of
results and the saved files. It SHALL NOT save that answer. The checkout and the
inputs SHALL still be compared with the pin before a check, a Verifier review and
completion.

#### Scenario: A check counts

- **WHEN** a passed check belongs to the pinned integration, is the latest execution of that check and its capture was sound
- **THEN** it counts as long as its output files are intact
- **AND** an execution of an earlier integration never counts, even for the same commit

#### Scenario: A review counts

- **WHEN** the run's latest Verifier invocation belongs to the pinned integration, covers the check executions that are latest now and registered an intact passing report without a blocking omission
- **THEN** the run can complete once every required check counts
- **AND** a newer Verifier invocation that is pending, failed or lost leaves no earlier review to count
- **AND** running any check again requires a new review

#### Scenario: Return to building

- **WHEN** a repair or an amendment releases the pin
- **THEN** no earlier check or review counts, during building or after the next integration
- **AND** their records and files stay as they were saved

#### Scenario: Retry on the same pin

- **WHEN** the Coordinator repeats `integrate` on the same clean pin
- **THEN** the number stays and only required checks that do not count run again, including one whose output was altered
