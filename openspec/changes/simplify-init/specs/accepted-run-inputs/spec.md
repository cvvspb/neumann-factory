## ADDED Requirements

### Requirement: Attach a project in place

The Factory SHALL accept `init` without subcommand parameters and read the
target project's `.agent/project.json` in place. It SHALL preserve supplied
project choices, pin a missing Factory revision and ensure only the intended
run storage is ignored by its added rule.

#### Scenario: First attachment and repeat use

- **WHEN** a Coordinator prepares a valid project configuration without a Factory pin and runs `init`
- **THEN** the helper records the selected Factory commit and ensures the exact `/.agent/runs/` ignore rule
- **AND** repeating initialization preserves the files and the existing pin even after a Factory update

#### Scenario: Missing or invalid project inputs

- **WHEN** the project configuration is missing or invalid, or run storage is already tracked
- **THEN** the helper explains the problem without overwriting the configuration or weakening the storage safeguards

#### Scenario: Refuse obsolete import options

- **WHEN** the caller supplies `init --config` or `init --ref`
- **THEN** the CLI rejects the invocation without changing project files
