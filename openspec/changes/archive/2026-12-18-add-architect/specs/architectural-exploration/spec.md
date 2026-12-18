## MODIFIED Requirements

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
