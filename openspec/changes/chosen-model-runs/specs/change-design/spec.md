## ADDED Requirements

### Requirement: Run the chosen model without a separate consent

The role settings SHALL decide which runtime and model a role uses. The Coordinator SHALL
dispatch that worker without asking the user to approve the model, its provider or the material
it gets. This SHALL hold for every supported runtime, for every source of the setting, for
rechecks and repairs, and with or without a background delivery. The Coordinator SHALL still
respect the host's permissions.

#### Scenario: A default chooses Claude Code

- **WHEN** a run's saved settings give the Verifier to Claude Code by default and the checks have finished
- **THEN** the Coordinator dispatches the review without a question, as it would with Codex

#### Scenario: A background batch uses Claude Code

- **WHEN** Designer or Architect shows the line for a batch that Claude Code will build or review
- **THEN** the line has the same content as for any other model
- **AND** the user's go starts the delivery, and no later step asks about the model

#### Scenario: The host blocks a dispatch

- **WHEN** the host refuses or asks for approval of a dispatch
- **THEN** the Coordinator applies the host's decision, and reports and honours a denial

## REMOVED Requirements

### Requirement: Disclose Claude verification before delivery approval

**Reason**: The user wants a chosen model to run without a separate consent.

**Migration**: None. The role settings show and decide which model runs.
