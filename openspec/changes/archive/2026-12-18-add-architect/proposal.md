# Add Architect for module and interface reviews

## Why

Knowing how a system works still leaves an engineering decision. Which
piece of knowledge should move behind an interface, and would moving it
make the next change easier? Passing tests alone cannot answer that.

## What Changes

- Open Architect directly to review a codebase, an interface or a likely change.
- Prioritise evidence of costly changes. Show what callers could stop knowing
  and when the existing design is worth keeping.
- Compare alternative interfaces for a selected problem. Give the engineer
  a small, testable first step they can take to Designer.

## Capabilities

### New Capabilities

- [architectural-review](specs/architectural-review/spec.md) covers assessment,
  trade-offs and guidance for behaviour-preserving refactoring.

### Modified Capabilities

- [architectural-exploration](specs/architectural-exploration/spec.md) shares
  investigation with Architect while retaining Explorer's own explanation skill.
- [role-model-selection](specs/role-model-selection/spec.md) adds independent
  direct launch settings for Architect.

## Impact

Role instructions, a review skill, helper lookup, tests and operator guidance.
[Design decisions](design.md) keep review separate from delivery. No automatic
reviews, code changes by Architect, new dependencies or run migrations.
