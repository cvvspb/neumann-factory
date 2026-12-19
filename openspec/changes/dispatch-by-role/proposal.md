## Why

A Coordinator should be able to send a task to a named role without knowing
how Claude Code exposes and pre-approves tools. A Builder needs to run local
diagnostics during development. A Verifier needs independent access to the
candidate and captured checks without changing them.

## What Changes

- **BREAKING** Rename the Factory command `launch` to `dispatch`, including its
  trace retries. Remove `--tools` and `--allowed-tools` from the Factory CLI.
- Derive access from the resolved role. Keep permissions out of caller flags
  and configuration layers. Use the installed runtime's permission controls.
- Make the Python dispatch path distinguish a role name from its resolved
  settings, a brief path from the rendered prompt, and available tools from
  permission rules. Keep durable evidence fields and native runtime flags
  stable.
- Preserve active-run selection, role and assignment defaults, explicit briefs,
  session capture, tracing options and retry semantics. Leave changes to the
  tracing interface and a writable Verifier environment for separate decisions.

## Capabilities

### Modified Capabilities

- `role-model-selection` applies access appropriate to the selected role.
- `accepted-run-inputs` uses the active run for the renamed command.

## Impact

Migrate affected CLI callers, fixtures, tests, guidance, workflows, role
instructions, evaluation and current specifications together. Preserve prior
archives and pre-existing run data. Continue using the native host for Codex.
