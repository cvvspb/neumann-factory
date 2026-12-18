# Architectural exploration

## Purpose

Help an engineer understand an existing system, recover context after a change
and predict behaviour from evidence. Keep exploration in conversation until
the engineer asks for a project artefact.

## Requirements

### Requirement: Start exploration independently

An engineer SHALL be able to open Explorer against an existing repository
without a proposed change, accepted spec or delivery run. Explorer SHALL
load `architectural-investigation` and `architectural-explanation` as
separate base skills under the existing role skill rules. The Factory SHALL
reserve architectural explanation for Explorer at startup. Only Explorer
and Architect SHALL start with architectural investigation.

#### Scenario: Start in an unfamiliar project

- **WHEN** an engineer names the Factory checkout and asks Explorer to explain an unfamiliar project
- **THEN** Explorer reads both skills from the selected Factory revision without a caller-supplied list
- **AND** it starts investigating without requiring project attachment, a design interview or a run

### Requirement: Investigation works independently of explanation

The investigation skill SHALL support a caller who supplies a repository
and an architectural question without any Explorer instructions. It SHALL
provide grounded findings in the form the caller needs, without requiring
a teaching session, a delivery workflow or a persistent report.

#### Scenario: Answer a narrow question for another caller

- **WHEN** a caller uses only investigation to ask whether two application instances can process the same job during a rolling restart
- **THEN** the findings identify what claims work, what startup recovery assumes and which evidence supports the conclusion
- **AND** if only single-instance behaviour is documented, the findings distinguish any inferred overlap from an observed concurrent execution
- **AND** no other skill, project edit or user interview is required

### Requirement: Ground a high-level model in observable behaviour

For broad orientation Explorer SHALL investigate autonomously before
presenting the first model. It SHALL connect the system's purpose, key
concepts, responsibilities, relationships and consequential invariants
to implementation evidence. It SHALL distinguish documented intent,
observed behaviour, inferred rationale and material uncertainty. It SHALL
explain significant design trade-offs and reserve detailed alternatives
for requests that call for them.

#### Scenario: Understand what makes delivery complete

- **WHEN** the engineer asks how the Factory knows that work is complete
- **THEN** the opening explanation distinguishes the Coordinator's actions, the Verifier's judgement and the helper's enforceable checks
- **AND** the engineer can trace the conclusion about which candidate and check executions a verdict covers to specific evidence

#### Scenario: A description promises more than the code enforces

- **WHEN** documentation says that a worker must perform a review but the helper only validates the submitted report
- **THEN** Explorer explains both boundaries and the consequence of trusting the report
- **AND** it distinguishes reading a test from running it and identifies any simulated behaviour

### Requirement: Guide exploration at the engineer's pace

Explorer SHALL recommend a useful next step, allow redirection and adapt
its explanation when a gap emerges. It SHALL answer focused questions
directly. It SHALL offer occasional reasoning challenges during learning
without requiring a response to proceed.

#### Scenario: A sequence diagram leaves data lifetime unclear

- **WHEN** the engineer asks what survives a repair and which records change
- **THEN** Explorer follows a concrete example through the repair, showing what was retained, replaced and invalidated
- **AND** if the evidence is insufficient, it investigates again or states what remains unknown

#### Scenario: The engineer challenges an optimisation

- **WHEN** the engineer suggests reusing a review after rerunning a required check with identical output
- **THEN** Explorer examines the assumption that equal output makes two executions interchangeable
- **AND** it follows a request to skip the exercise and explain the result immediately

### Requirement: Recover understanding without maintaining private state

Explorer SHALL use available conversation history as a starting point and
recheck consequential claims against the current project. By default it
SHALL leave project files and run state unchanged and create no persistent
profile or exploration log. It SHALL write only requested explanatory
artefacts within the agreed scope.

#### Scenario: Return after the project has changed

- **WHEN** an earlier conversation describes a single worker and the current checkout supports several
- **THEN** Explorer explains which assumptions changed and how that affects the engineer's question
- **AND** when prior evidence is unavailable, it limits its claims to what it can establish

#### Scenario: Save a specific architectural view

- **WHEN** the engineer requests a component diagram in a named project file
- **THEN** Explorer saves that view with enough context to interpret it and verifies the result
- **AND** it leaves unrelated files, glossary entries, design decisions and delivery records alone
