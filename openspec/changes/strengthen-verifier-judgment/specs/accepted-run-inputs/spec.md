## MODIFIED Requirements

### Requirement: Derive independent verification scenarios

The first Verifier SHALL derive a few scenarios from the accepted outcomes and
pre-change behavior before reading implementation material. The Coordinator
SHALL open the review with the agreement and necessary evidence references,
without priming the Verifier with the Builder's implementation or conclusions.
The Verifier SHALL summarize its scenarios and their support in existing findings.

#### Scenario: Establish expectations before reading implementation material

- **WHEN** the Verifier starts the initial review of an integrated candidate
- **THEN** the Coordinator supplies the pinned role instructions, accepted agreement, authoritative requirements and necessary review and evidence references, omitting Builder conclusions, solution summaries, inline implementation diffs and implementation tests
- **AND** before reading the implementation diff, Builder report or implementation tests, the Verifier reads the agreement and authoritative requirements and identifies each scenario's concrete inputs, expected observable result, its basis in the accepted requirements or relevant pre-change behavior, and what would falsify success
- **AND** it considers representative cases, boundaries, failures, interactions and regression risks as appropriate to scope, then examines the implementation and captured evidence against its expectations
- **AND** it exercises representative scenarios through the interface consumers use where practical and considers relevant behavior before and after the changed code, including failure paths that bypass it

#### Scenario: Investigate and report a coverage gap

- **WHEN** a scenario is not demonstrated by captured checks
- **THEN** the Verifier investigates with available diagnostic tools while preserving the candidate and shared evidence
- **AND** it uses substitutes to isolate dependencies or reproduce conditions while exercising the behavior under examination
- **AND** existing findings summarize the scenarios and distinguish demonstrated behavior, inspection and remaining uncertainty, explaining what diagnostics using substitutes establish and what remains unverified
- **AND** diagnostics do not replace mandatory captured evidence, unavailable required evidence still warrants an inconclusive verdict, and hypothetical concerns alone do not block

#### Scenario: Follow up after a change to the candidate

- **WHEN** the Verifier reviews a repair or other follow-up
- **THEN** it reuses the scenarios and preserves their expectations from the earlier review, supplementing them with applicable repair and regression cases
- **AND** it explains any material revisions to those expectations in existing findings and identifies the independent evidence justifying them
- **AND** existing requirements for the current candidate, current evidence and a new verdict still apply
