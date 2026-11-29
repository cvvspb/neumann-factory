## Why

The slugify pilot exercises independent grading on one small change. Extend it to see whether the Factory delivers more complete patches as a task requires more behaviours or coordination across components.

## What Changes

- Keep `django__django-12983` as an unscored smoke check. Register the six scored candidates in [fixtures.json](fixtures.json), with an admission gate before any paid attempt.
- Compare one standalone session with the normal Factory workflow on each admitted case, using the same model and effort and one 30-minute solve window per attempt. Grade frozen submissions with the pinned upstream checks in fresh environments.
- Verify every solver session's applied model and effort before counting a pair as model-matched. Preserve grading evidence when settings are unknown or differ.
- Report paired outcomes, elapsed time, and whole-attempt tokens and cost. Record completeness, component coupling and file count separately.

## Capabilities

### Modified Capabilities

- `delivery-evaluation`: admit and freeze a six-case public benchmark pilot and run a repeatable paired comparison.

## Impact

Reuse the existing evaluation runner, driver, case registry and grading evidence. The Coordinator retains ownership of the normal Factory workflow. Benchmark repair and new model routing are outside this change.
