## Goals

Make expected behavior explicit before the first review is exposed to the
implementation. Keep the existing review and evidence lifecycle.

## Decisions

- Encode the sequence in the Coordinator and Verifier roles. A path or
  reference to the review diff or captured checks can be available at launch.
  The Verifier controls when to inspect implementation material.
- Put the scenario summary and its level of support in existing
  `findings`. Do not require a plan handoff, separate artifact,
  machine-checked report field or additional phase.
- Keep the current evidence standards and blocker rules. Focus independent
  diagnostics where the evidence leaves a relevant scenario uncovered.

## Example

For a change that accepts a new form of input, derive an invalid-input case
and its expected observable failure from the agreement and baseline behavior
before seeing the Builder's approach. After examining the candidate, explain
which behavior was exercised, which was supported by inspection and which
remains uncertain.
