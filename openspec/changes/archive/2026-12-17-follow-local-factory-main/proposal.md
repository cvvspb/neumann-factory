## Why

A developer who keeps one local Factory installation up to date has to repin each attached project to use a newly shipped role or helper. They want a single laptop preference while retaining reproducible delivery runs.

## What Changes

- Allow an installation to opt in to the latest local Factory `main` for fresh sessions and new runs. Preserve current pinning by default.
- Keep the exact Factory revision chosen at run start for the life of that run.
- Document how to enable the preference, return to pinned behaviour and continue work after a Factory update.

## Capabilities

### Modified Capabilities

- `role-model-selection` — select the Factory revision for a fresh launch and preserve it during delivery.

## Impact

The local helper, its regression tests and operator guidance change. Project attachments stay intact. No automatic network updates, changes to shipped models or migration of saved runs.
