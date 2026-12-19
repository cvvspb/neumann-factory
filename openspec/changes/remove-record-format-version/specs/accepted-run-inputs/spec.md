## ADDED Requirements

### Requirement: Validate Factory records by their contents

The Factory SHALL use project configurations, run records and Verifier
reports without requiring, emitting or interpreting a `format_version` field.
It SHALL retain the other input, checkout, revision and evidence checks.

#### Scenario: Deliver without format markers

- **WHEN** a valid project configuration and a valid passing Verifier report omit the field
- **THEN** attachment, start, resume, report import and completion work with the required eligible checks
- **AND** the new run record has no format marker

#### Scenario: Reject invalid records

- **WHEN** a configuration lacks required inputs, a run belongs to another checkout or a Verifier omits required evidence fields
- **THEN** the corresponding operation still refuses the invalid record
