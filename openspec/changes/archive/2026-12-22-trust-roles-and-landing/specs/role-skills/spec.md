## MODIFIED Requirements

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
