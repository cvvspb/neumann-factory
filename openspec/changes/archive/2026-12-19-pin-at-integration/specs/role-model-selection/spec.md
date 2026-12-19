## MODIFIED Requirements

### Requirement: Preserve selections across a bounded run

The Coordinator SHALL save the resolved run settings and their sources.
Fresh launches for the same run SHALL use the saved runtime, model ID and
effort. Observations from an existing interactive Coordinator chat do not
change the saved launch choices. Changing one of these selections SHALL require a new run.

#### Scenario: Defaults change before a repair

- **WHEN** a fresh Coordinator resumes a run and launches a Builder repair after the project or user defaults have changed
- **THEN** both launches use their respective saved run selections
- **AND** a subsequent new run resolves its choices using the current defaults

### Requirement: Preserve the Factory revision throughout delivery

A saved run SHALL keep its recorded Factory revision for subsequent role lookups, resume, integration, verification and completion. Existing checks on helper identity and changes to project inputs SHALL remain effective.

#### Scenario: Update the installation with a run in progress

- **GIVEN** a run started at Factory revision B
- **WHEN** local main advances to C or the operator changes the installation policy
- **THEN** the run continues against B using a matching helper and its saved settings
- **AND** integrating a project change does not switch the run to C or back to an older project pin
- **AND** existing runs created before the policy was introduced retain their recorded revision
