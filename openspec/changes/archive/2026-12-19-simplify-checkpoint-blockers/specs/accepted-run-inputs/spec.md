## MODIFIED Requirements

### Requirement: Require all configured checks for completion

The Factory SHALL require every configured check at start and on
reconciliation. It SHALL reject `--required` on both `start` and
`checkpoint` and reject `start --reason`. The Factory SHALL retain its
generated start history and accept optional `checkpoint --reason` for human context.

#### Scenario: Run only one check during development

- **WHEN** the Coordinator captures a passing check and another configured check is missing, failed or ineligible
- **THEN** completion is refused even with a passing Verifier report
- **AND** completion requires fresh eligible passing evidence for the full set and a matching Verifier report

#### Scenario: Reconcile a changed configuration

- **WHEN** a project changes its checks and the Coordinator explicitly reconciles the change with a reason
- **THEN** the run requires every check in the reconciled configuration and invalidates earlier evidence and approval
- **AND** the checkpoint records the reason

#### Scenario: Reject removed flags

- **WHEN** a caller provides either removed start option or uses the removed checkpoint option even with reconciliation
- **THEN** the command is rejected without creating or updating a run

## ADDED Requirements

### Requirement: Describe checkpoint activity automatically

The Factory SHALL accept every otherwise valid checkpoint without a reason.
It SHALL generate an accurate history description from the operation and
preserve additional human context when supplied. Check invalidations and
superseded agreements SHALL retain meaningful explanations even when no
reason is supplied.

#### Scenario: Routine and combined operations

- **WHEN** a Coordinator records progress, combines a session and report with other changes, or reconciles a candidate without `--reason`
- **THEN** the history describes what was actually recorded, including the cause of evidence invalidation where applicable
- **AND** the handoff remains useful without claiming a gate passed based on report import alone

#### Scenario: Explain a decision

- **WHEN** a Coordinator adds a reason to a checkpoint, including a revised accepted agreement
- **THEN** the explanation is retained in history and applicable agreement or invalidation records
- **AND** free text is not used to decide eligibility or added to metadata tracing

### Requirement: Keep the active phase while blocked

For active runs the Factory SHALL derive blocked status from the presence of
outstanding blockers. `blocked` SHALL NOT be a phase. A repeated `--blocker`
SHALL set the current list of nonempty blockers. `--clear-blockers` SHALL
clear that list. The two operations SHALL be mutually exclusive. Reporting a
blocker or clearing blockers alone SHALL preserve the current phase and
attempt. Terminal runs SHALL remain terminal.

#### Scenario: Block and resume current work

- **WHEN** the Coordinator records one or more blockers during building or verifying
- **THEN** the phase is retained, the run stays active, and handoff, resume, tracing and derived next action consistently reflect the outstanding blockers
- **AND** clearing the blockers restores ordinary progress in that same phase without consuming a repair or invalidating evidence solely for the pause
- **AND** clearing blockers does not bypass repair limits, mismatches, unfinished check safeguards or verification

#### Scenario: Refuse contradictory inputs

- **WHEN** a caller supplies `--phase blocked` or combines `--blocker` with `--clear-blockers` in either order
- **THEN** the checkpoint is refused before mutation

#### Scenario: Preserve blocked safeguards

- **WHEN** blockers are present even with a passing Verifier and all required checks
- **THEN** completion refuses without clearing or replacing the outstanding blockers
- **AND** existing restrictions on default dispatch and ordinary checks while blocked still apply, with explicit investigation, recovery and cancellation available

#### Scenario: Automated failures

- **WHEN** the completion gate rejects evidence or a repair hits its limit
- **THEN** the Factory records the blocker and failure history without introducing a separate phase or losing the interrupted phase
- **AND** recovery instructions and the limits on repairs continue to apply
