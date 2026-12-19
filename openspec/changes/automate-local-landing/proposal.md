## Why

Coordinators currently translate the same multi-step landing instructions into
ad hoc commands for each delivery. The repository needs one tested way to
prepare a combined commit, check and land it, preserve evidence and clean up.
A clean rebase can still combine incompatible changes. Reviewing that interaction
requires the Coordinator's judgment.

## What Changes

- Automate preparation, local landing, evidence archival and cleanup in a
  repository-local Python script for Neumann Factory deliveries to local main.
  Keep this outside the reusable Factory CLI and project configuration.
- Keep an explicit opportunity for the Coordinator to inspect the combined
  result before advancing main. Review concurrent changes against both scopes,
  test plausible interactions and resolve issues within the agreement.
- Retain the shared branch lock, exact checked fast-forward, verification
  rules for substantive changes, recovery and preservation safeguards.
  Advancing main alone never requires an additional Verifier session.
- Preserve the spec-only and manual landing paths and their shared safeguards.
  Consumer projects keep their own delivery conventions.

## Capabilities

### Modified Capabilities

- `parallel-factory-runs` gains an automated local delivery procedure and
  Coordinator integration review.

## Impact

Repository tooling, temporary Git fixture tests, Coordinator instructions,
workflow, contributor guidance and the operating guide. No new Factory
command, approval role, background worker, external publication or deployment.
