## ADDED Requirements

### Requirement: Require all configured checks for completion

The Factory SHALL require every configured check at start and on
reconciliation. It SHALL reject `--required` on both `start` and
`checkpoint` and reject `start --reason`. The Factory SHALL retain its
generated start history and preserve `checkpoint --reason`.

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
