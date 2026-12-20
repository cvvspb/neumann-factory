## MODIFIED Requirements

### Requirement: Derive independent verification scenarios

The first Verifier SHALL derive a few scenarios from the accepted outcomes and
pre-change behavior before reading implementation material. The Coordinator
SHALL open the review with the agreement and necessary evidence references,
without priming the Verifier with the Builder's implementation or conclusions.
The Verifier SHALL summarize its scenarios and their support in existing findings.
The Verifier SHALL own each diagnostic through a result or a concrete blocker.

#### Scenario: Establish expectations before reading implementation material

- **WHEN** the Verifier starts the initial review of an integrated candidate
- **THEN** the Coordinator supplies the pinned role instructions, accepted agreement, authoritative requirements and necessary review and evidence references, omitting Builder conclusions, solution summaries, inline implementation diffs and implementation tests
- **AND** before reading the implementation diff, Builder report or implementation tests, the Verifier reads the agreement and authoritative requirements and identifies each scenario's concrete inputs, expected observable result, its basis in the accepted requirements or relevant pre-change behavior, and what would falsify success
- **AND** it considers representative cases, boundaries, failures, interactions and regression risks as appropriate to scope, then examines the implementation and captured evidence against its expectations
- **AND** it exercises representative scenarios through the interface consumers use where practical and considers relevant behavior before and after the changed code, including failure paths that bypass it

#### Scenario: Investigate and report a coverage gap

- **WHEN** captured checks leave a scenario uncovered
- **THEN** the Verifier chooses, prepares and runs a focused diagnostic where practical, preserving the pinned candidate and shared evidence
- **AND** it uses a substitute when useful to isolate a dependency or reproduce a condition while still exercising the behavior under review
- **AND** if the first route cannot run and a practical alternative is available within its authority and review constraints, it pursues that alternative
- **AND** existing findings identify which scenarios are supported by executed evidence or inspection, what the diagnostics establish and what remains unresolved

#### Scenario: Escalate a diagnostic blocker

- **WHEN** a diagnostic cannot make further meaningful progress within the available permissions, environment and review constraints
- **THEN** the Verifier records the attempted diagnostic, the observed blocker, the affected expectation and the prerequisite that would allow it to proceed
- **AND** if resolving the blocker requires authorization, environment access or a project decision, the Coordinator handles that prerequisite within the existing workflow
- **AND** when the prerequisite is available, the Verifier resumes or rechecks the diagnostic and owns the verdict for the current review

#### Scenario: Follow up after a change to the candidate

- **WHEN** the Verifier reviews a repair or other follow-up
- **THEN** it reuses the scenarios and preserves their expectations from the earlier review, supplementing them with applicable repair and regression cases
- **AND** it explains any material revisions to those expectations in existing findings and identifies the independent evidence justifying them
- **AND** existing requirements for the current candidate, current evidence and a new verdict still apply

## ADDED Requirements

### Requirement: Ground the verdict in evidence for core requirements

The Verifier SHALL require evidence for every core requirement before passing.
A requirement is core when leaving it unconfirmed prevents establishing the
accepted outcome, including behavior the agreement requires preserving. An
unresolved core requirement SHALL warrant an inconclusive verdict unless
evidence establishes an acceptance failure. Missing mandatory captured
evidence SHALL also warrant an inconclusive verdict in the absence of an
established acceptance failure.

#### Scenario: Required checks pass but leave a core outcome unresolved

- **GIVEN** every configured check has eligible passing evidence
- **WHEN** practical diagnostics and source inspection leave a core requirement unresolved
- **THEN** the Verifier returns `inconclusive` and records a blocking omission identifying the requirement, the evidence gap and what would resolve it
- **AND** completion remains unavailable until the current evidence supports an eligible passing review

#### Scenario: Source inspection establishes the expected behavior

- **GIVEN** direct execution of a core scenario is impractical
- **WHEN** inspection establishes the observable result by tracing the current candidate from the relevant inputs and state through the behavior in question
- **THEN** the Verifier may rely on that inspection and explains the path, the relevant assumptions and why it establishes the result
- **AND** the inspection carries no credit for a missing mandatory captured check

#### Scenario: Evidence contradicts the accepted outcome

- **WHEN** evidence establishes an unmet accepted requirement or an acceptance-blocking regression
- **THEN** the Verifier returns `fail`, cites the contradictory evidence and reports any other unresolved omissions

#### Scenario: Optional coverage remains unavailable

- **GIVEN** the evidence supports the core requirements and all mandatory captured checks qualify
- **WHEN** remaining uncertainty concerns optional coverage or a hypothetical concern with no bearing on the accepted outcome
- **THEN** the Verifier may pass and records the limitation as non-blocking
