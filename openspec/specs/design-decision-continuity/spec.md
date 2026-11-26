# design-decision-continuity Specification

## Purpose
Carry consequential agreements from the design conversation into delivery, leave routine choices delegated and close questions the existing product already answers.

## Requirements

### Requirement: Account for consequential decisions at acceptance
The Designer SHALL use the existing acceptance conversation to show where each consequential agreement is reflected in the project-native change. The Designer SHALL correct a missing or misclassified agreement before handing over the accepted files. Choices left to delivery SHALL remain delegated.

#### Scenario: A draft loses part of the agreement
- **WHEN** the user requires a dashboard, delegates its layout and defers live updates, but the draft omits the deferral
- **THEN** the Designer corrects the draft before handoff and gives the user a compact account pointing to the dashboard acceptance scenario, the delegated layout and the deferred scope
- **AND** a fresh Coordinator can recover all three from the handoff and the files at the accepted revision without the grilling transcript

### Requirement: Close a solved design question
The Designer SHALL demonstrate existing behaviour that answers the user's actual question and SHALL close the conversation without drafting a change or starting a run when the user confirms it is sufficient.

#### Scenario: Identify a failed check with existing diagnostics
- **WHEN** a user asks for a dashboard to find which check failed and the existing run's `resume` handoff identifies it
- **THEN** the Designer shows the user how to find the failed check on that run and asks whether this answers the question
- **AND** on confirmation, grilling ends successfully with no proposal, implementation handoff or new run

### Requirement: Interrupt according to the cost of waiting
The Coordinator SHALL honour binding decisions, exercise delegated choices within acceptance and defer a non-urgent alternative to delivery handoff. If acceptance becomes impossible within scope or delay would cause substantial avoidable rework, the Coordinator SHALL pause affected work, continue independent work where possible and give the user the evidence, options, cost of delay and a recommendation.

#### Scenario: A cheaper alternative to an agreed dashboard
- **WHEN** the accepted change requires a dashboard, the dashboard remains worthwhile and a CLI is merely cheaper
- **THEN** the Coordinator delivers the dashboard and mentions the CLI at handoff without interrupting delivery

#### Scenario: The user delegates the interface
- **WHEN** the user delegates the choice of interface and a CLI meets the acceptance scenario
- **THEN** the Coordinator may choose the CLI and proceed without requesting a decision

#### Scenario: A storage migration changes the decision
- **WHEN** an unexpected storage migration puts acceptance outside the agreed scope, or proceeding before a decision would cause substantial avoidable rework
- **THEN** the Coordinator pauses the dependent work, continues any independent work and promptly presents evidence, viable options, the cost of delaying the decision and a recommended course to the user
