# Add a Designer before implementation

## Why

The factory can verify a change against an accepted spec. When the starting point is a proposed solution, that process can produce exactly what was requested while missing the underlying problem. Give the idea a code-informed design conversation and make its outcome usable in a fresh Coordinator chat.

## What Changes

- Start vague ideas with a Designer. Keep direct Coordinator entry for accepted specs.
- Use the target project's requirements process. Adopt OpenSpec for substantive changes to the factory itself, beginning with this change. Provide a lightweight Markdown path for projects without a spec convention.
- Hand the Coordinator a bounded outcome and exact, revision-bound references to the accepted project files. Carry those inputs through verification and explicit revision during a run.

## Capabilities

### New Capabilities

- `change-design` covers the interview, project-native spec and peer-chat handoff. See [the scenarios](specs/change-design/spec.md).
- `accepted-run-inputs` covers multi-file acceptance and evidence continuity. See [the scenarios](specs/accepted-run-inputs/spec.md).

## Impact

The work affects the factory's contributor tooling, role and workflow instructions, Python helper and focused tests. [Design decisions](design.md) constrain the implementation. [Tasks](tasks.md) track delivery. The existing v0.2 plan remains the historical baseline. Consumer repositories, deployment and publication are outside this change.
