## Why

A Verifier can inherit the Builder's assumptions even in a separate conversation
if it sees the implementation or its tests before deciding what success looks
like. The review should start with concrete expectations derived from the
agreement and how the project behaved before the change.

## What Changes

- The first Verifier derives a few review scenarios from the accepted outcomes
  and pre-change behavior before reading implementation material.
- The Coordinator supplies the agreement and evidence references in a fresh
  review without suggesting the Builder's conclusions or solution.
- The Verifier reports scenario coverage in its existing findings and revisits
  the scenarios on follow-up.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `accepted-run-inputs`: Define the review sequence and how scenario evidence is
  reported.

## Impact

Update the Verifier and Coordinator roles and any directly applicable guidance.
The Factory phase lifecycle, runtime dispatch, session reuse, permissions, CLI,
report schema and mandatory evidence rules remain as they are. This change
does not add an artifact, mechanical gate or evaluation work.
