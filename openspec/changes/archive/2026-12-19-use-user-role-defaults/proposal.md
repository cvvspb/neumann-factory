## Why

An engineer currently creates a personal file and registers its path again in
each Factory clone. A single conventional file can supply those preferences
across projects and clones.

## What Changes

- **BREAKING** Replace the installation Git key with automatic discovery of
  `~/.config/neumann-factory/role-defaults.json`. Call this layer user defaults.
- Keep all four layers, per-field precedence, runtime constraints and saved
  run selections. Retain explicit project defaults and caller overrides.
- Isolate tests and evaluation lookups from the developer's personal file.

## Capabilities

### Modified Capabilities

- `role-model-selection` — read user defaults by convention on fresh lookups and starts.

## Impact

Update resolution, tests, isolated evaluation and operator instructions.
Leave personal files and Git configuration untouched. The installation's
Factory revision policy remains independent of role selection.
