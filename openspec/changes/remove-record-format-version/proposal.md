## Why

Project authors and Verifiers supply a constant that has remained the same
across different record layouts. The Factory can validate the inputs it uses
directly and retain Git revision checks.

## What Changes

- **BREAKING** Remove `format_version` from the project configuration, run record and Verifier report contracts.
- Update the template, the Factory's own attachment, role guidance, writers, readers and fixtures together.
- Preserve all other validation, evidence and revision checks. Leave historical records and independent protocol versions alone.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` — accept the three records without a format marker.

## Impact

Changes affect local attachment, run creation and loading, and Verifier
report import and completion. Use a matching helper for earlier runs.
