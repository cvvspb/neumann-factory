## Why

A Coordinator currently passes execution facts back to the Factory, repeats
worker identities and manually chooses when to run each mandatory check.
The operations already identify much of this information. Keeping the
agreement stable and collecting evidence at integration makes a run easier
to resume and review.

## What Changes

- **BREAKING** Remove `checkpoint`, `check`, manual blocker management and
  standalone native session registration. Do not add aliases. Introduce
  `report ROLE FILE [--session-id ID]` and `resume --takeover`.
- Keep accepted requirements fixed for the run. A revised agreement needs
  a new run. Move revised assignments to `repair --assignment FILE`.
- Pin at integration and automatically run all configured checks. A repeated
  integration on the same verification candidate retries failed and missing
  results only. Development diagnostics run outside the Factory.
- Replace manual acknowledgement of interrupted checks with deliberate retry
  or cancellation after the Coordinator accounts for surviving workers.
- Record dispatched sessions and reports automatically. Native workers supply
  reports and available identity together. Preserve captured observations,
  explicit failure evidence, producer validation and independent verification.
- Remove `--reason` from all three lifecycle commands. Generate history
  automatically and allow an optional explanation on `cancel [REASON]`.
- **BREAKING** Rename `role-settings` to `roles` and take the optional
  role as a positional argument. Resolve fresh settings only. Remove
  `--run` from the lookup and return the saved `framework_revision` alongside
  the saved role settings on `resume`.
- Remove `resume --run ID`. Resume only the checkout's active run and inspect
  finished work directly in saved or archived records.
- **BREAKING** Replace `start --role-settings FILE` with optional
  `start --overrides FILE`. Resolve the original caller overrides and current
  defaults at startup and save the result for the run. Launchers no longer
  need to pass a generated selection file to the Coordinator.
- Keep project setup, tracing policy and local landing outside this change.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` defines delivery, recovery, evidence and completion.
- `role-model-selection` defines role lookups, startup overrides, dispatch returns and native reporting.

## Impact

Build on separate-run-commands and pin-at-integration. Update all live callers,
evaluation, workflows, role instructions, examples, tests, handoffs and tracing
as needed. Historical archives remain historical. Keep the reusable runtime
standard-library only. Do not implement a repository landing command.
