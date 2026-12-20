## REMOVED Requirements

### Requirement: Revision-bound multi-file handoff

**Reason**: Selecting a canonical change file and revision is a project and agent responsibility.
**Migration**: Pass one positional assignment. Include the accepted requirements directly or identify the authoritative project sources and revision in that assignment.

## MODIFIED Requirements

### Requirement: Verification follows the accepted inputs

The Factory SHALL save the original assignment from `start FILE [--overrides FILE]`
as the immutable accepted agreement. The helper SHALL require a readable,
nonempty assignment and reject `--change`, `--accepted-revision` and
`--assignment` before creating a run. The assignment MAY state the requirements
or identify authoritative project files and their revision. The reusable helper
SHALL require neither separate specification files nor a prior specification commit
and SHALL leave interpretation and reconciliation of references to the agents.
The Verifier SHALL be able to cite the saved original or the authoritative
project requirements identified by the agreement. The Factory SHALL keep the
original agreement available after repairs, restart, takeover and focused briefs,
and bind checks and verification to that saved agreement while retaining
configuration, guide, checkout and candidate safeguards.

#### Scenario: Self-contained agreement without a project spec

- **WHEN** a Coordinator supplies a self-contained assignment in an attached project with only ordinary guides and configured checks
- **THEN** start saves the assignment and can proceed through integration, independent verification citing the original and completion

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

### Requirement: Use explicit commands for lifecycle decisions

The Coordinator SHALL be able to integrate, repair and cancel with separate
commands. Each SHALL operate under the existing checkout lock and Coordinator
identity rules, record meaningful history automatically, derive
current guidance and retain the applicable tracing and evidence safeguards.
Only `cancel` SHALL accept an optional positional explanation. `repair` SHALL
accept an optional assignment file. The CLI SHALL
reject obsolete flags and commands without aliases.

#### Scenario: Reject obsolete explanations before changing a run

- **WHEN** the Coordinator supplies `--reason` to `integrate`, `repair` or `cancel`, a positional explanation to `integrate`, or obsolete `--assignment` to `repair`
- **THEN** the CLI reports a usage error without changing the run or executing checks

#### Scenario: Integrate and verify the current implementation

- **WHEN** the Coordinator runs `integrate [--report FILE] [--session-id ID]` on reviewed, committed work
- **THEN** integration optionally records a native Builder return, pins the clean candidate, enters verifying and executes the required checks
- **AND** the result identifies the candidate, check outcomes and next action without committing files or automatically dispatching a Verifier

#### Scenario: Verify a previously integrated candidate

- **WHEN** a clean candidate already exists or the Builder report is already recorded
- **THEN** no new commit or duplicate report is needed to integrate
- **AND** recording a Builder return alone never declares readiness

#### Scenario: Integration cannot proceed

- **WHEN** the candidate is dirty, the saved agreement is altered, a required safeguard fails or supplied Builder evidence is invalid
- **THEN** initial integration cannot partially adopt a candidate or grant acceptance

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
