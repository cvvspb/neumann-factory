# Retire the provider-layer rule and the original implementation plan

## Why

The v0.2 plan described a first version for a single agent runtime. Its rule
against a provider layer was to be reconsidered once a second runtime was
needed. The Factory now runs both Codex and Claude Code, and the rule stands in
the way of giving their command-line details one owning module.

## What Changes

- Remove `docs/IMPLEMENTATION_PLAN.md` and the references to it.
- Drop the provider-layer rule from `AGENTS.md`. Agents still launch through
  the installed CLIs.
- Remove the two deferred items in `TODO.md` that kept the runtimes apart, and
  keep automatic model routing deferred.

## Capabilities

### Modified Capabilities

- `change-design` no longer requires the v0.2 plan to remain available.

## Impact

Contributor guidance only. The plan stays in Git history.
