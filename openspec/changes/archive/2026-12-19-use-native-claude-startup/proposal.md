## Why

Ordinary unattended Claude Code dispatches disable the runtime's usual project
instructions, skills, plugins and other customisations. Trusted projects
should be able to use these without changing Factory code.

## What Changes

- Stop supplying `--safe-mode` on ordinary dispatches for all roles, including
  tracing off, `--local-only`, metadata tracing and fallback after a tracing
  preparation failure. Leave any runtime-directed safe mode alone.
- Keep subscription authentication, identity isolation, unattended prompt
  handling and the existing explicitly selected native LangSmith plugin
  setup. Preserve all tracing arguments and opt-ins for this change.
- Explain the trust implications of unattended startup and the scope of
  Factory tracing switches. A project or user hook may act independently of
  Factory tracing. Roles and evidence checks still apply.

## Capabilities

### Modified Capabilities

- `role-model-selection` uses the runtime's usual startup for ordinary workers.
- `factory-tracing` distinguishes Factory exports from independently configured
  runtime integrations.

## Impact

Update core dispatch and the bundled adapter, fixtures, tests and current
guidance. Keep normal startup free of replacement flags, permission lists and
new configuration. Leave tracing CLI redesign and unrelated proposals outside
this change.
