## Why

The project needs evidence for two decisions. When does the Factory deliver a better result than a standalone coding agent, and does a new Factory revision improve on its predecessor?

## What Changes

Use one accepted, automatically checkable brief from a project independent of the Factory. Compare standalone Codex with the Factory as configured today. The same brief and grader can then compare two Factory revisions.

Judge whether each solver delivered the agreed behaviour without human rescue. Show the evidence, elapsed time and cost separately. Designer interviews and code-quality scoring are outside this pilot.

## Capabilities

### New Capabilities
- `delivery-evaluation` — Compare deliveries of the same accepted change from a common starting point.

## Impact

The Factory builds and verifies the evaluation runner through its normal Coordinator-led workflow. Once delivered, the operator invokes the runner to compare solvers. The [design](design.md) describes the three steps in the pilot.
