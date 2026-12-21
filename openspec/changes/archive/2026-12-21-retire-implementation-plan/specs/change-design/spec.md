## MODIFIED Requirements

### Requirement: Factory development uses OpenSpec
The factory repository SHALL use a project-local OpenSpec installation for its own substantive changes. Consumer projects SHALL be able to choose their own specification process.

#### Scenario: A contributor picks up this change
- **WHEN** the Coordinator sets up the factory's documented development tooling
- **THEN** the local OpenSpec CLI recognises the active change and validates it in strict mode
