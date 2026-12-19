## Why

The Coordinator currently records an integration by combining candidate
reconciliation, an optional Builder return and a manual phase change. A Git
commit or a partial Builder report alone cannot tell the Factory that the
Coordinator is ready for verification. Repair and cancellation are also
explicit workflow decisions with their own safeguards.

## What Changes

- **BREAKING** Remove `checkpoint --phase` and `checkpoint --repair` without
  aliases. Add top-level `integrate`, `repair` and `cancel`.
- `integrate` records the reviewed, committed candidate, optionally accepts
  the Builder return, invalidates superseded evidence and enters verifying.
  The Coordinator still reviews and commits the work. Integration does not
  commit, merge, start checks or dispatch agents.
- `repair` starts another attempt of the current assignment under the existing
  repair limits. `cancel` ends the run with the existing interruption safeguards.
- Retain `checkpoint --reconcile` and `--new-assignment` while those operations
  are reviewed separately. Keep optional explanations, automatic history,
  derived guidance, active-run selection and evidence checks.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` describes the three operations on the active run.

## Impact

Update the CLI, shared run logic, affected callers, tests, roles, docs and
workflow. Preserve native session and capture provenance, revision binding,
tracing and the completion gate. Do not silently accept a revised agreement
while integrating ordinary implementation changes.
