## Why

The repository already selects its tracing integration, destination and
content opt-in. A Coordinator dispatching a worker should have no second
set of tracing decisions to make.

## What Changes

- **BREAKING** Remove `--langsmith-eu-project`, `--langsmith-profile`,
  `--langsmith-native-plugin` and `--local-only` from all Factory dispatch
  invocations, without replacement flags or per-run settings.
- Reuse existing repository tracing configuration, including explicit off,
  external plugins, metadata-only publication and native content opt-in.
  Unconfigured projects continue to work without a tracing service.
- Keep `--publish-session` and `--nest-dispatch` available while their future
  is considered separately. Use configured LangSmith settings for publication
  without per-invocation overrides. Preserve recorded capture and trace
  identities and avoid silently redirecting retries.
- Keep the worker's own outcome, local capture, existing role behaviour and
  verification independent of tracing.

## Capabilities

### Modified Capabilities

- `factory-tracing` relies on the selected integration and existing settings.
- `role-model-selection` keeps ordinary runtime startup after the per-dispatch
  opt-out is removed.

## Impact

Update CLI parsing, tracing preparation and the bundled adapter, affected
callers, guidance, tests and specifications. Document that a repository's
native plugin opt-in now applies to ordinary dispatches without a CLI override.
Leave the architecture of retries, integration selection and unrelated
OpenTelemetry work outside this change.
