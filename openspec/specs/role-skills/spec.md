# Role skills

## Purpose

Define which skills each Factory role reads at startup or for a particular assignment, and how it handles an unavailable procedure.

## Requirements

### Requirement: Each fresh agent loads its own base skills
Each role SHALL identify its base skills and the triggers for conditional skills. On direct entry, dispatch or fresh-session resume, the agent SHALL load its base skills before starting work without needing a skill list from a caller. Multiple roles SHALL be able to reference one installed copy of a Factory skill.

#### Scenario: A user opens a Designer in a consumer checkout
- **WHEN** the user names the Designer role and describes a problem using established project terms
- **THEN** the Designer reads `grilling` at startup and can consult the project glossary directly
- **AND** it reads `domain-modeling` when the discussion requires shaping terminology, clarifying a domain relationship or recording an architectural decision

#### Scenario: A fresh agent receives only its role and task
- **WHEN** an agent whose role declares a base skill starts from a worker brief or resumes in a fresh session with its role instructions and task
- **THEN** the agent reads that skill before beginning work even if the brief or handoff contains no skill references

### Requirement: Load only skills relevant to delivery

The current delivery roles SHALL start with empty base skill sets. An agent in
any role MAY read any other skill that helps its current task. A Coordinator MAY
point out a skill for one assignment with a reason.

#### Scenario: Routine delivery from an accepted change
- **WHEN** the user takes an accepted change directly to the Coordinator and delivery needs no design skills
- **THEN** the supplied prompts and observed file reads for the Coordinator, Builder and Verifier contain no Designer skill bodies
- **AND** a runtime listing skill names is acceptable

#### Scenario: A Builder investigates a performance regression
- **WHEN** the Coordinator references the project's trace-analysis skill to help the Builder interpret a regression
- **THEN** the Builder reads it for that assignment and subsequent assignments retain their role defaults

#### Scenario: A worker finds a helpful skill itself

- **WHEN** a Verifier's task calls for a skill that neither its role nor its assignment names
- **THEN** it can read that skill and its report counts as usual

### Requirement: Handle a missing skill according to the affected procedure
An agent SHALL disclose an unavailable skill and continue unless its role or assignment explicitly makes the procedure mandatory. In that case it SHALL block the dependent step.

#### Scenario: The Designer's interview skill is missing
- **WHEN** the Designer cannot read `grilling` at startup
- **THEN** it reports the missing skill and proceeds with the interview using its role instructions

#### Scenario: A required release procedure is missing
- **WHEN** an assignment explicitly requires a release-checking procedure and the Verifier cannot read it
- **THEN** the Verifier reports the blocker and withholds a pass for that step
