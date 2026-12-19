## Why

A Coordinator can run out of repairs for one assignment even while the run
has room for another attempt. Rewriting a brief to get past that limit uses
another repair and distracts from the failure. One ceiling still prevents
unbounded retries across revised assignments.

## What Changes

- Give each new run one fixed allowance of ten repairs in addition to
  the first attempt. Stop earlier when progress stalls.
- Count each successful `repair` and `repair --assignment FILE` once. Keep
  assignment and attempt identities for evidence and tracing.
- **BREAKING** Remove the per-assignment allowance and the project setting
  `repair_limit`. Do not introduce a replacement flag or setting.
- Keep the existing response to repeated failures or conflicting evidence.
  A Coordinator can stop early and seek a scope decision whenever further
  progress needs a change to the agreement.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` defines the project settings and how the run counts repairs.

## Impact

Apply after `streamline-delivery-cli`. Update runtime validation, guidance,
handoffs, tests and active documentation. Existing pinned runs keep their
original limits. This change does not reopen blocked runs, revise verification
criteria or change the requirements for completion.
