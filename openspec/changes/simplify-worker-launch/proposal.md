## Why

Named Factory roles have saved launch settings and the runtime can identify
the dispatching Coordinator. A generic worker has no saved selection and
its result cannot be imported as a named role. In a blocked run the old
fallback can launch this worker unintentionally.

## What Changes

- **BREAKING** Remove the generic worker and `launch --model`, `--effort`
  and `--coordinator-chat-id`.
- Infer the Builder or Verifier from the phase or use an explicit Factory
  role. Require an explicit role when the phase has no default.
- Use saved settings and automatically available dispatch context. Keep
  native runtime arguments, checks on observations and trace correlation.

## Capabilities

### Modified Capabilities

- `role-model-selection` defines how a fresh launch selects a role.

## Impact

Update the parser, worker selection, prompt and command construction, current
thread correlation, callers, role and workflow instructions, docs and tests.
Keep existing tool permissions, trace retries and run selection intact.
