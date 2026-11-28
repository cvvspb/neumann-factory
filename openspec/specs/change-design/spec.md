# Change design

## Purpose

Define how the Designer uses interview skills, gathers project evidence and drafts a project-native change for user acceptance. Cover entry to a fresh Coordinator chat and OpenSpec use for substantive Factory changes.

## Requirements

### Requirement: Give each Designer interview instruction one owner

The Designer role SHALL identify the techniques it takes from each skill by
reference and state any Factory-specific exception where it applies. Interview
rounds belong to `grilling`. Lookup routing, early drafting, confirmed closure,
acceptance and handoff belong to the Designer role.

#### Scenario: The interview continues around an early draft

- **WHEN** the Designer and user have identified the problem and one concrete success example, and a secondary design choice remains open
- **THEN** the Designer drafts the smallest useful project-native change and uses it to continue the interview
- **AND** it seeks acceptance before handing the change to a Coordinator

### Requirement: Route project lookups during a Designer interview

The Designer SHALL inspect a source directly when it can identify the source
and the observation that would settle the question. A quick search to locate
that source is sufficient. When the answer requires discovering which paths
govern the behaviour, tracing across them or reconciling conflicting evidence,
the Designer SHALL delegate the investigation if the host supports it. The
Designer MAY switch approaches as it learns more.

#### Scenario: A known handoff settles the question

- **WHEN** the user wants to identify a failed check and the run's handoff names it
- **THEN** the Designer reads the handoff directly and shows the user the failed check
- **AND** closes the interview when the user confirms that this answers the question

#### Scenario: The first read reveals a second export path

- **WHEN** the Designer reads the table export and discovers that a background export handles pagination separately
- **THEN** it can switch to delegated research to establish how both paths handle page two
- **AND** it continues with any independent interview questions while that research runs and waits for the evidence before asking the user to decide the pagination behaviour

#### Scenario: The host has no research worker

- **WHEN** a question calls for delegation and the host cannot start a worker
- **THEN** the Designer investigates directly and identifies any gap that still affects the decision

### Requirement: Return research that informs a design decision

The Designer SHALL brief the worker on the factual question, the design
decision it informs and the interview context needed to investigate it. It
SHALL ask for findings with inspectable references, evidence that challenges
the premise, and gaps or ambiguities that could change the decision. The
Designer owns follow-up and the conversation with the user.

#### Scenario: A research finding changes the question

- **WHEN** the user assumes both exports behave alike and the worker finds that only one includes page two
- **THEN** the worker identifies the evidence for each path and flags the discrepancy
- **AND** the Designer uses it to ask which behaviour the user intends for the two exports

#### Scenario: The first answer covers only one path

- **WHEN** the worker reports evidence for the table export and flags the background export as unexamined
- **THEN** the Designer follows up with the same worker where available, commissions a further lookup or inspects the decisive source directly before relying on a claim about both paths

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
