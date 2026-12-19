## ADDED Requirements

### Requirement: Pass one resolved selection to start

The Factory SHALL accept one optional `start --role-settings FILE` containing
the output of `role-settings --role coordinator`. It SHALL recover and validate
caller overrides from caller-sourced fields, apply current defaults and
reject malformed or stale selections before run creation. It SHALL reject
the former `start --role-overrides` and `start --coordinator-selection`.

#### Scenario: Launch with a one-run override

- **WHEN** the caller uses `role-settings --role coordinator --overrides FILE` to change only Builder effort and then removes the original override file
- **THEN** the Coordinator can start with just the generated selection as role input and save the same effective choices and sources for all delivery roles
- **AND** the evaluation driver passes only the selection as role input to start and retains the selected settings for launch

#### Scenario: Detect a stale or malformed selection

- **WHEN** the Factory revision, effective role settings or Coordinator launch arguments differ from the supplied selection, or its role or per-field source data is invalid
- **THEN** start refuses before creating a run
- **AND** a raw overrides document cannot be used as a resolved selection

#### Scenario: Use an existing chat

- **WHEN** the Coordinator starts without a role selection
- **THEN** the Factory resolves the current defaults without requiring a file
- **AND** an existing chat can also supply a resolved selection for a one-run override without enforcing the chat's observed settings
