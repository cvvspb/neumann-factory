## Why

A Coordinator can identify which documents govern a project and how to
verify it. The Factory already has enough information to attach that project
without a separate configuration file, a hand-picked revision or repeated
defaults.

## What Changes

- **BREAKING** Remove the `init` options for importing a file and overriding the revision.
- **BREAKING** Require a flat list of document paths in place of document groups. Remove `execution_scope` from project configuration.
- Read `.agent/project.json` in place. Require only `documents` and `checks`, with `id` and `argv` for each check.
- Generate missing project identity and Factory revision once, and supply check defaults at execution time.
- Keep global project selection, Git storage safeguards, document integrity checks and role selection.

## Design choices

- Use the repository name shared by its linked worktrees for a missing
  project ID. Convert it to a valid Factory ID. Store it with the selected
  Factory commit and preserve valid existing values.
- Include a root `AGENTS.md` automatically when present. Collect each canonical
  path once. The Coordinator chooses the other files explicitly.
- Apply check defaults in memory. Keep the original configuration bytes as
  evidence. The default working directory is the project root and the default
  timeout is 300 seconds. Keep `roles` and `repair_limit` optional with the
  existing role precedence and default repair limit of two.
- The accepted change and assignment carry the execution boundaries. Keep
  historical records intact and use the corresponding helper for earlier runs.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` — attach a project in place from its documents and checks.

## Impact

Update the CLI, runtime, template, self-hosted attachment, guidance, tests
and evaluation fixtures. Retain all three Factory checks with their current
commands and timeouts. No changes to role-setting commands are included.
