# Load skills by role and assignment

## Why

A Designer opened directly in a project should know how to conduct its first
interview. A Builder working from an accepted change has no use for that
interview material. Both should be able to use a common skill when their work
calls for it.

## What Changes

- Keep one installed copy of each Factory skill. Each role declares which skills it loads at startup and which it loads for a specific task.
- Let the Coordinator reference an additional skill for one assignment.
- Define how a role proceeds when a referenced skill is unavailable.

## Capabilities

### New Capabilities

- `role-skills` covers startup, conditional loading and assignment-specific skills.

## Impact

Factory skill installation, role instructions, worker briefs and the operating guide.
