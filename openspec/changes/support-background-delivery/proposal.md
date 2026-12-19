# Keep designing during delivery

## Why

An engineer accepts the rule for exporting all 25 matching invoices and
immediately asks about CSV filenames. Today the Designer gives them a
handoff or opens a separate chat for delivery. The engineer has to keep
track of that chat, pass on related decisions and find out what landed.
Architect has no documented way to continue a refactoring discussion while
a Coordinator delivers the chosen step. Dispatching each agreement as it
comes up can force delivery to restart while the design is still changing.

## What Changes

- In an interactive Architect or Designer conversation, show one line
  summarising a ready batch. Wait for the user's “go” for that batch
  before sending it to a background Coordinator for local delivery and
  landing. Keep ordinary review, drafting, direct Coordinator entry and
  manual handoff available.
- Group related decisions into one independently testable change before
  starting work. While one Coordinator delivers a settled batch, continue
  the discussion and send independent changes to separate Coordinators.
  Collect compatible additions for later. Flag corrections that invalidate
  work in flight immediately.
- Return brief, attributable updates in the same conversation. Surface
  decisions that need the user and distinguish launch, verification,
  landing and cleanup. Recover interrupted work without a second owner.

## Capabilities

### Modified Capabilities

- [architectural-review](specs/architectural-review/spec.md) adds a route
  from an agreed refactoring to delivery while review stays read-only.
- [change-design](specs/change-design/spec.md) keeps the design conversation
  open across handoffs and follow-up decisions.

## Impact

Update Architect, Designer, Coordinator, the shared workflow and user
guidance. Use the installed host for sessions, Git for worktree isolation
and the existing Factory commands for revision-bound runs. No additional
service, run format, CLI option, remote publication or deployment.
