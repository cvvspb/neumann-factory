# Add Explorer for architectural understanding

## Why

Engineers returning to an evolving codebase spend time rediscovering how
parts fit together and which assumptions a change would break. They need
enough understanding to make a decision, even when they have no change to
propose yet.

## What Changes

- Let an engineer open Explorer directly for an orientation, a focused
  question or a return to an earlier discussion.
- Give Explorer two concise base skills. One investigates how a system
  works. The other helps a person build and test their understanding of it.
- Start broad explorations with an architectural model grounded in a
  substantial investigation. Let the engineer steer depth and direction.
- Keep exploration in the conversation. Save a project artefact only on
  request, with no obligation to maintain an exploration record.

## Capabilities

### New Capabilities

- [architectural-exploration](specs/architectural-exploration/spec.md) covers
  guided exploration, evidence, recovery and requested artefacts.

### Modified Capabilities

- [role-model-selection](specs/role-model-selection/spec.md) makes Explorer
  selectable before a fresh chat, independently of delivery.

## Impact

The [design](design.md) covers a role, two Factory skills, direct launch
settings, operator guidance and verification. Only Explorer loads the new
skills by default. Designer, delivery, existing runs and project attachments
keep their behaviour. No new service, index or memory store is required.
