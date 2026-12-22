## MODIFIED Requirements

### Requirement: Pin the feature candidate only at integration

The Factory SHALL retain the starting commit for history. It SHALL have no
pinned candidate while building. Only a successful `integrate` SHALL pin
a clean reviewed feature commit and its verification inputs. A shared target
branch moving independently SHALL have no effect on that pin.

#### Scenario: Work freely during building

- **WHEN** the Coordinator edits ordinary files, creates commits, incorporates parallel work or updates ordinary configured guides during building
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
- **AND** the reviewed work may have been produced directly by the Coordinator
- **AND** the result identifies the candidate and check outcomes without committing files or automatically dispatching a Verifier
- **AND** a registered Builder report is optional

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

## ADDED Requirements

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
