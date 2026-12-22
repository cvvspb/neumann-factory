# Leave code changes to the Builder

## Why

The user expects the Coordinator to coordinate, the Builder to change the code
and the Verifier to verify it. In the 12 runs since 21 December the Coordinator
wrote the code and the repairs itself, and nobody noticed. The user had asked for
Claude in every role, and one conversation took that as doing every role. The
Factory allowed it. Since 2c3979b the Coordinator role, the change workflow, the
operating guide and the spec say that integration can adopt work produced
directly by the Coordinator. Nothing in the run's output showed that no Builder
had worked on the change.

## What Changes

- Say in the Coordinator role, the change workflow, the operating guide and the
  glossary that the Coordinator does not edit the project's files. The Builder
  makes every change, including repairs. Remove the wording that allows direct
  Coordinator work.
- Say that choosing one runtime or model for every role still means a separate
  session for each role.
- Have `integrate`, `resume`, the handoff and `complete` show changes that no
  Builder report covers, in a list called `unreported_changes`. This is a fact and
  never a refusal.
- Keep one narrow exception in landing. The Coordinator can finish a rebase
  conflict in the detached candidate when keeping both sides unchanged resolves
  it. Any other change goes to a Builder in another run.

The Coordinator still writes assignments, briefs, amendments and delivery
checklists, reviews the Builder's work and commits it. The Designer still writes
specs before a run starts.

## Limits

The Factory cannot tell who typed a change. If a Builder reports and the
Coordinator then edits a file before the same integration, the list stays empty.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` gives project changes to the Builder and reports work
  without a Builder report.
- `parallel-factory-runs` limits what the Coordinator changes while landing.
- `change-design` hands over the worktree without handing the Coordinator the edits.

## Impact

`neumann_factory/run.py`, the Coordinator role, the change workflow, the
operating guide, the glossary and tests. The run record keeps its format.
