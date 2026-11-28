# Clarify the Designer interview instructions and route project lookups

## Why

The Designer role repeats the grilling skill's rule for grouping questions and
gives two instructions for looking up facts. The role calls for investigation
in the interview chat while the skill says to delegate every lookup. Reading one decisive test first-hand can improve
the next question. Exploring several implementations in the interview can fill
the same context with search output the Designer only needs a few lines from.

## What Changes

- Give each interview instruction one owner. Use the skills for interview and
  domain-modelling techniques. Keep Factory-specific decisions about lookup,
  early drafting, acceptance and handoff in the Designer role.
- Give the Designer an explicit rule for choosing direct inspection or delegated
  research, with permission to switch as the evidence develops.
- Give each delegated lookup a decision to inform, enough interview context and
  a way to return evidence, contradictions and gaps to the Designer.
- Compare the current and proposed instructions on a narrow and a broad case
  using scripted user replies and evidence-based grading by the Verifier.

## Capabilities

### Modified Capabilities

- `change-design` gains scenarios for skill use, early drafting and project fact-finding during the interview.

## Impact

The change belongs in the Designer role instructions. A standing Researcher
role, changes to the shared grilling skill, delivery orchestration and a general
evaluation framework are outside this joint NF-1 and NF-2 change.
