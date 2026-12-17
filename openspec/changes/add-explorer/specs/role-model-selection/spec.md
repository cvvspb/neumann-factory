## ADDED Requirements

### Requirement: Resolve Explorer independently of a delivery run

The Factory SHALL support `role-settings --role explorer` before opening
an Explorer chat, using the existing runtime, model and effort precedence,
validation, pin and launch rules. Explorer SHALL have its own configurable
entry. It SHALL remain outside the roles stored or dispatched by delivery.

#### Scenario: Explore an unattached checkout

- **WHEN** the caller resolves Explorer for a Git project without Factory configuration or overrides
- **THEN** the result includes the shipped Explorer runtime, concrete model, effort, sources and launch arguments
- **AND** no attachment or run is created

#### Scenario: Override only Explorer's effort

- **WHEN** a caller overrides only Explorer's effort in a project with an Explorer default
- **THEN** the selection retains the applicable runtime and model and uses the requested effort for this launch
- **AND** neither the saved defaults nor the Designer's launch changes

#### Scenario: Keep delivery independent of exploration

- **WHEN** a Coordinator starts or resumes a run after Explorer becomes available
- **THEN** the delivery role set, snapshots, preflight and resume behaviour remain compatible with existing runs
- **AND** a request to resolve Explorer from a saved run is refused with guidance to open it directly
