## REMOVED Requirements

### Requirement: Route project lookups during a Designer interview

**Reason**: The Designer can judge whether to look a fact up or to delegate it.

**Migration**: See "Base design decisions on project evidence".

### Requirement: Group related decisions before starting delivery

**Reason**: The rules that matter are a clear go, one owner and stopping on a hold. The
rest is left to the role.

**Migration**: See "Deliver an approved batch in the background".

### Requirement: Return research that informs a design decision

**Reason**: The Designer can judge how to brief a worker.

**Migration**: See "Base design decisions on project evidence".

### Requirement: Keep background deliveries separate and recoverable

**Reason**: Restated as one owner for each delivery.

**Migration**: See "Deliver an approved batch in the background".

### Requirement: Protect accepted work from later discussion

**Reason**: Restated as stopping on a hold.

**Migration**: See "Deliver an approved batch in the background".

## MODIFIED Requirements

### Requirement: Give each Designer interview instruction one owner

The Designer role SHALL identify the techniques it takes from each skill by
reference and state any Factory-specific exception where it applies. Interview
rounds belong to `grilling`. The choice between looking up a
fact directly and delegating it, early drafting, confirmed closure,
acceptance and handoff belong to the Designer role.

#### Scenario: The interview continues around an early draft

- **WHEN** the Designer and user have identified the problem and one concrete success example, and a secondary design choice remains open
- **THEN** the Designer drafts the smallest useful project-native change and uses it to continue the interview
- **AND** it seeks acceptance before handing the change to a Coordinator

## ADDED Requirements

### Requirement: Base design decisions on project evidence

The Designer SHALL look up project facts itself or ask a worker, as it judges
best. It SHALL base its claims on evidence the user can inspect and SHALL wait
for that evidence before it asks for a decision that depends on it.

#### Scenario: A finding changes the question

- **WHEN** the user assumes that two exports behave alike and the evidence shows that only one includes page two
- **THEN** the Designer shows the evidence for both and asks which behaviour the user intends

#### Scenario: A gap remains

- **WHEN** the evidence covers only one of the two exports
- **THEN** the Designer looks further or says what is unknown before it relies on a claim about both

### Requirement: Deliver an approved batch in the background

Designer and Architect SHALL show one line for each ready batch with its scope
and local target, and SHALL wait for the user's explicit go for that batch. One
go SHALL start one delivery through local landing. One fresh Coordinator SHALL
own the worktree and run of that delivery until cleanup. A hold SHALL stop it.
How to group decisions and when to report SHALL be the role's own judgement.

#### Scenario: Finish one change while beginning the next

- **WHEN** the user sees the line for the export batch and replies “go, now let's discuss the invoice editor”
- **THEN** one Coordinator receives the export batch with the user's go
- **AND** the conversation about the editor continues without waiting for it

#### Scenario: There is no go

- **WHEN** the user accepts specs, agrees with a detail, changes topic, changes the scope after the line was shown or says “go” without a clear batch
- **THEN** the role launches no delivery for that batch until the user gives a clear go for its current line

#### Scenario: A launch fails or is uncertain

- **WHEN** the host cannot open a Coordinator or the outcome of a launch is unknown
- **THEN** the role says so and gives the user the same brief to open by hand once it knows that no Coordinator started
- **AND** a second Coordinator never starts for the same batch while the first may be working

#### Scenario: The user stops a delivery

- **WHEN** the user holds a delivery or withdraws an agreed behaviour while it is in flight
- **THEN** the role passes it to the Coordinator at once, which pauses, checks for holds right before landing and reports what stopped
- **AND** the role looks at the target before it says that the landing stopped
- **AND** paused work waits for the user, and a landed change is corrected by a new change

#### Scenario: Landing would break another accepted outcome

- **WHEN** verification passes but combining the change would break another accepted outcome
- **THEN** the Coordinator preserves the work and brings the user the evidence, options and a recommendation
