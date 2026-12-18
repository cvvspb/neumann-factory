## ADDED Requirements

### Requirement: Resolve Architect independently of delivery

The Factory SHALL support `role-settings --role architect` with its own
settings, existing precedence, validation, revision selection and launch
arguments. Only an explicit direct lookup SHALL select Architect. Delivery
preflight, snapshots, worker dispatch, checkpoints, resume and evaluation
SHALL retain their existing role sets.

#### Scenario: Review an unattached project

- **WHEN** a caller resolves Architect without a project attachment
- **THEN** only Architect's settings, sources and arguments are returned alongside the selected revision
- **AND** the lookup leaves the project untouched

#### Scenario: Override Architect alone

- **WHEN** a caller overrides Architect's effort
- **THEN** the applicable model and runtime are retained and Explorer and delivery selections are unchanged

#### Scenario: Refuse a run-based review

- **WHEN** a caller requests Architect with `--run` or `--coordinator-open`
- **THEN** the helper refuses with direct launch guidance and leaves any saved run unchanged
