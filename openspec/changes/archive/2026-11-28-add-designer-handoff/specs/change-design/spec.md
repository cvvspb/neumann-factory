## ADDED Requirements

### Requirement: Code-informed design before implementation
The factory SHALL provide a Designer role as the default entry for a vague idea. The Designer SHALL investigate facts available in the project, treat the proposed solution as a hypothesis and ask the user about consequential choices. Once the problem and one concrete success example are clear, it SHALL draft the smallest useful change in the project's normal requirements location and refine it with the user.

#### Scenario: An idea for an OpenSpec project
- **WHEN** a user proposes a dashboard and the checkout already offers run diagnostics
- **THEN** the Designer inspects those diagnostics and asks what the user still cannot determine
- **AND** once the user supplies a concrete failure case, the Designer drafts or refines the relevant OpenSpec change and uses the draft for the next design discussion

#### Scenario: A project with no spec convention
- **WHEN** a user agrees a problem and success example in a plain Git project
- **THEN** the Designer records the outcome, acceptance examples, scope boundaries and consequential decisions in a project Markdown document outside `.agent/`
- **AND** the project can proceed through implementation and verification with OpenSpec absent

### Requirement: Independent Coordinator entry
The factory SHALL support starting execution from a self-contained, accepted change in a fresh Coordinator chat. Design discussion history SHALL be optional.

#### Scenario: The user asks the Designer to start implementation in a new chat
- **WHEN** the user accepts a change and requests implementation in a new Coordinator chat
- **THEN** on a host supporting peer-chat creation, the Designer opens that chat for the target project with the bounded outcome and revision-bound file references
- **AND** the user follows execution directly with the Coordinator, which owns the run even after the Designer chat closes

#### Scenario: The user already has a spec
- **WHEN** a user brings an actionable, accepted change directly to a fresh Coordinator
- **THEN** the Coordinator can begin the bounded run without a Designer session or interview transcript

#### Scenario: An alternative appears during delivery
- **WHEN** the accepted change explicitly requires a dashboard and the Coordinator discovers a cheaper CLI alternative while the dashboard remains feasible at modest cost
- **THEN** the Coordinator delivers the dashboard and raises the CLI alternative at handoff
- **AND** if the user delegated the choice of interface, the Coordinator may select the CLI within the accepted criteria

### Requirement: Factory development uses OpenSpec
The factory repository SHALL use a project-local OpenSpec installation for its own substantive changes starting with this change. Consumer projects SHALL be able to choose their own specification process.

#### Scenario: A contributor picks up this change
- **WHEN** the Coordinator sets up the factory's documented development tooling
- **THEN** the local OpenSpec CLI recognises this change and validates it in strict mode, and the historical v0.2 plan remains available
