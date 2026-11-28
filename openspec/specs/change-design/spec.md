# Change design

## Purpose

Define how the Designer uses interview skills, gathers project evidence and drafts a change for user acceptance.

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
