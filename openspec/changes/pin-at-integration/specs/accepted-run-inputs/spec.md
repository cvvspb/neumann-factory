## MODIFIED Requirements

### Requirement: Verification follows the accepted inputs
The helper SHALL bind checks and verification to the accepted inputs throughout the run. The Verifier SHALL be able to cite any of the selected canonical files. An agreed revision during execution SHALL require an explicit `checkpoint --accepted-revision COMMIT`, preserved earlier evidence and fresh eligible verification.

#### Scenario: A selected acceptance example changes during a run
- **WHEN** the Coordinator resumes or attempts completion after a selected behavioural scenario was edited
- **THEN** the helper reports the changed agreement and prevents the earlier checks and verdict from completing the revised change
- **AND** after the revised inputs are explicitly accepted and the implementation integrated, fresh checks and a passing Verifier report can complete the run

#### Scenario: A delivery checkbox changes
- **WHEN** a Builder checks off a task outside the selected binding inputs
- **THEN** the accepted requirements fingerprint stays the same, and the usual clean-candidate rules still apply to the final checks and verdict

#### Scenario: Revise requirements independently of implementation

- **WHEN** the Coordinator records an approved revision of the selected files
- **THEN** the helper checks their bytes against that commit, preserves the previous agreement and evidence, and invalidates superseded checks and review
- **AND** this action cannot silently adopt another implementation commit, change the checks, grant approval or reset repair limits
- **AND** ordinary edits to selected inputs, even a single initially unpinned file, cannot silently revise the saved agreement

### Requirement: Require all configured checks for completion

The Factory SHALL require the full check definitions selected at start throughout the run. It SHALL reject `--required` on both `start` and
`checkpoint` and reject `start --reason`. The Factory SHALL retain its
generated start history and accept optional `checkpoint --reason` for human context.

#### Scenario: Run only one check during development

- **WHEN** the Coordinator captures a passing check and another configured check is missing, failed or ineligible
- **THEN** completion is refused even with a passing Verifier report
- **AND** completion requires fresh eligible passing evidence for the full set and a matching Verifier report

#### Scenario: Reconcile a changed configuration

- **WHEN** a project adds, removes or redefines a required check during delivery
- **THEN** the helper prevents silently switching the check definitions or completing against changed requirements
- **AND** the Coordinator can restore the original configuration or use a new run for the new requirements

#### Scenario: Reject removed flags

- **WHEN** the caller provides a removed start option, `checkpoint --required` or `checkpoint --reconcile`, even alongside valid options
- **THEN** the command is rejected without creating or updating a run or handoff

### Requirement: Derive the next action from current progress

The Factory SHALL reject `checkpoint --next` before mutation and derive
next-action guidance from the current run and evidence. The checkpoint
result, generated handoff and `resume` SHALL agree for the same state and
observations. Guidance SHALL neither execute a step nor change eligibility,
control flow or approval. Resume SHALL preserve the authoritative run record.

#### Scenario: Follow verification to completion

- **WHEN** the Coordinator integrates a Builder return and moves to verifying without supplying a next action
- **THEN** guidance points to the outstanding or failed required checks and then fresh verification when all latest required results qualify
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

### Requirement: Describe checkpoint activity automatically

The Factory SHALL accept every otherwise valid checkpoint without a reason.
It SHALL generate an accurate history description from the operation and
preserve additional human context when supplied. Check invalidations and
superseded agreements SHALL retain meaningful explanations even when no
reason is supplied.

#### Scenario: Routine and combined operations

- **WHEN** a Coordinator records progress, combines a session and report with other changes, or acknowledges an interrupted check without `--reason`
- **THEN** the history describes what was actually recorded, including the cause of evidence invalidation where applicable
- **AND** the handoff remains useful without claiming a gate passed based on report import alone

#### Scenario: Explain a decision

- **WHEN** a Coordinator adds a reason to a checkpoint, including a revised accepted agreement
- **THEN** the explanation is retained in history and applicable agreement or invalidation records
- **AND** free text is not used to decide eligibility or added to metadata tracing

### Requirement: Use explicit commands for lifecycle decisions

The Coordinator SHALL be able to integrate, repair and cancel with separate
commands. Each SHALL operate under the existing checkout lock and Coordinator
identity rules, record meaningful history with optional `--reason`, derive
current guidance and retain the applicable tracing and evidence safeguards.
The Factory SHALL reject `checkpoint --phase` and `checkpoint --repair`
before mutation and SHALL offer no compatibility aliases.

#### Scenario: Integrate and verify the current implementation

- **WHEN** the Coordinator reviews and commits work in building and runs `integrate --report builder.md`
- **THEN** the Factory validates the candidate against the accepted inputs, adopts the clean committed checkout and records the supplied report as a Builder claim without requiring a role or phase
- **AND** the Coordinator can include the relevant native session observations or finished Builder capture while preserving producer and attempt validation
- **AND** the run enters verifying with superseded checks and approval invalidated and guidance to collect required evidence, all in one operation

#### Scenario: Verify a previously integrated candidate

- **WHEN** the reviewed clean candidate already exists at HEAD or the Builder's report was recorded separately
- **THEN** `integrate` can start verification without a new commit or duplicate report
- **AND** merely recording a Builder return, changing HEAD or recording progress never declares an implementation ready

#### Scenario: Integration cannot proceed

- **WHEN** the candidate is dirty, the accepted revision no longer matches, a required safeguard fails or supplied Builder evidence is invalid
- **THEN** integration cannot advance to verifying or silently replace the agreement, skip blockers or grant acceptance
- **AND** an invalid return cannot partially adopt a new candidate while failed sessions retain the existing accountability guarantees

#### Scenario: Repair the same assignment

- **WHEN** the Coordinator runs `repair` after verification or an eligible blocked result
- **THEN** the Factory returns to building, advances the current attempt once, consumes the existing repair budget and invalidates preceding evidence
- **AND** ineligible attempts are refused and exhausted limits retain the existing blocker and recovery guidance

#### Scenario: Cancel active work

- **WHEN** the Coordinator runs `cancel` during an active run, including while blocked
- **THEN** the run ends as cancelled without requiring successful verification or adopting unrelated changes and preserves its records for inspection
- **AND** unfinished checks still require explicit `cancel --ack-stopped` after confirming their processes and descendants have stopped

#### Scenario: Continue checkpointing progress

- **WHEN** the Coordinator checkpoints progress, changes blockers, updates the agreement or records a session or report
- **THEN** the existing operations and validation remain available without any generic phase setter
- **AND** only successful `complete` can grant completion after all required evidence passes

## ADDED Requirements

### Requirement: Pin the feature candidate only at integration

The Factory SHALL retain the starting commit for history. It SHALL have no
pinned candidate while building. Only a successful `integrate` SHALL pin
a clean reviewed feature commit and its verification inputs. A shared target
branch moving independently SHALL have no effect on that pin.

#### Scenario: Work freely during building

- **WHEN** the Coordinator edits ordinary files, creates commits, incorporates parallel work or updates ordinary configured guides during building
- **THEN** normal progress, Builder reporting, resume and development checks work without adopting the checkout, even with uncommitted work
- **AND** handoff and resume distinguish the observed checkout from a pinned candidate and do not treat ordinary development as a mismatch
- **AND** the helper still protects selected requirements, project identity, saved assignment, Factory revision, role selections and evidence integrity

#### Scenario: Integrate the reviewed checkout

- **WHEN** the Coordinator successfully integrates a clean committed checkout
- **THEN** the Factory pins that commit and snapshots ordinary committed document changes for verification
- **AND** a development check can count only if its clean before and after states, inputs, required checks, integrity and current attempt match the integrated result
- **AND** dirty checks, superseded evidence and stale reviews cannot count, and a failed integration leaves no pin

#### Scenario: Protect the reviewed result

- **WHEN** the feature checkout changes while verifying
- **THEN** the helper reports the difference and refuses to credit checks or complete against the changed state
- **AND** the Coordinator can restore the pinned state or explicitly return to building under the existing repair or new assignment rules, even if the checkout already changed
- **AND** returning to building releases the pin and invalidates previous verification without erasing history, and requires another integration

#### Scenario: Acknowledge an interrupted check

- **WHEN** the Coordinator confirms the worker and descendants have stopped and runs `checkpoint --ack-stopped` for unfinished checks
- **THEN** those checks are recorded as interrupted without replay, adopting changed files or changing the candidate
- **AND** recovery remains available even with checkout drift, unfinished checks still prevent overlapping work, and cancellation retains its explicit acknowledgement safeguard
