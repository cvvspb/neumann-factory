## MODIFIED Requirements

### Requirement: Verification follows the accepted inputs
The helper SHALL bind checks and verification to the accepted inputs throughout the run. The Verifier SHALL be able to cite any of the selected canonical files. The agreement SHALL be immutable within a run, including when a single selected file lacks an explicit revision. Only `start` SHALL accept `--accepted-revision`.

#### Scenario: A selected acceptance example changes during a run

- **WHEN** a selected file changes during delivery
- **THEN** the Factory reports the discrepancy and prevents silently adopting the edited agreement or completing against it
- **AND** the Coordinator may restore the agreed files or end this run and start a linked run with the revised agreement

#### Scenario: A delivery checkbox changes

- **WHEN** a Builder checks off a task outside the selected binding inputs
- **THEN** the agreement remains unchanged and the ordinary clean-candidate rules apply

#### Scenario: Revise requirements independently of implementation

- **WHEN** revised requirements are approved
- **THEN** the new run selects its agreed files and revision explicitly and does not inherit eligible checks or approval from the old run
- **AND** the previous agreement and evidence remain inspectable and existing scope decisions at repair limits remain required

### Requirement: Require all configured checks for completion

The Factory SHALL run every configured check on successful entry into
verification. It SHALL persist the pin before launching commands, retain
each attempt's evidence and return failed or incomplete results clearly.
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

The Factory SHALL use the checkout's sole active run for `dispatch`, `report`,
`integrate`, `repair`, `cancel`, `complete` and `resume`. The CLI SHALL reject
`--run ID` without aliases. The Factory SHALL retain generated run IDs,
checkout ownership checks and evidence identity. Resume SHALL return the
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

- **WHEN** the Coordinator integrates a Builder return and moves to verifying without supplying a next action
- **THEN** guidance points to explicit integration retries for failed or missing checks and then fresh verification when all latest required results qualify
- **AND** after a matching eligible passing review the guidance points to completion, never another Builder dispatch
- **AND** a failed, inconclusive, superseded or invalid review does not suggest that approval is complete

#### Scenario: Recover and finish

- **WHEN** a run has unfinished checks, unexpected input changes or drift from a pinned verification candidate, blockers or an exhausted repair budget
- **THEN** guidance surfaces the applicable inspection or recovery step before ordinary delivery and respects existing recovery safeguards
- **AND** a repair or new assignment gives guidance for the current attempt and ignores superseded evidence
- **AND** completed and cancelled runs give terminal guidance without directing further delivery

#### Scenario: Reject the removed option

- **WHEN** the caller supplies `--next` to checkpoint, including alongside another valid change
- **THEN** the CLI refuses before changing run state or the handoff and does not expose a replacement override

### Requirement: Use explicit commands for lifecycle decisions

The Coordinator SHALL be able to integrate, repair and cancel with separate
commands. Each SHALL operate under the existing checkout lock and Coordinator
identity rules, record meaningful history automatically, derive
current guidance and retain the applicable tracing and evidence safeguards.
Only `cancel` SHALL accept an optional positional explanation. The CLI SHALL
reject obsolete flags and commands without aliases.

#### Scenario: Reject obsolete explanations before changing a run

- **WHEN** the Coordinator supplies `--reason` to `integrate`, `repair` or `cancel`, or a positional explanation to `integrate` or `repair`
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

- **WHEN** the candidate is dirty, agreed files changed, a required safeguard fails or supplied Builder evidence is invalid
- **THEN** initial integration cannot partially adopt a candidate or grant acceptance

#### Scenario: Repair the same assignment

- **WHEN** the Coordinator runs `repair` after verification or an eligible constrained result
- **THEN** the next attempt consumes the existing repair budget and returns to building, releasing the pin and invalidating previous verification
- **AND** exhausted limits and other safeguards stay in force

#### Scenario: Materially revise a Builder assignment

- **WHEN** the Coordinator supplies `repair --assignment FILE` for a materially revised brief
- **THEN** the Factory starts the new assignment in building, preserves earlier records, releases the pin and consumes the existing run-wide allowance once
- **AND** identical briefs, renaming and repeating a previous assignment cannot reset the budget and a revised brief cannot change the agreement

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

## ADDED Requirements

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

## REMOVED Requirements

### Requirement: Describe checkpoint activity automatically

**Reason**: Meaningful operations now record their own history.
**Migration**: Use report, integrate, repair, cancel or explicit takeover as applicable.

### Requirement: Keep the active phase while blocked

**Reason**: Manual blocker management is removed. Operational safeguards still apply without a blocked phase.
**Migration**: Resolve the underlying constraint and use the appropriate delivery or recovery operation.
