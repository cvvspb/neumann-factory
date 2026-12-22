# Evaluate only the current Factory

## Why

The delivery evaluator still carries a second worker route for Factory
revisions that used native Codex subagents, four file lists for four package
layouts and a comparison mode built for one historical pairing. That comparison
was never run, and only the current Factory is worth measuring. Every change to
the package layout has to be repeated in the evaluator's lists.

## What Changes

- **BREAKING** The evaluator supports Factory revisions that save run records
  with the sections it reads. Shared dispatch is older than those sections, so
  this also excludes every revision without it. It refuses the rest, whichever
  driver is used.
- Remove the native worker route from the driver, the runtime evidence and the
  attempt records.
- Remove the dispatch cutover comparison with `--baseline-suite` and
  `--baseline-runtime-preflight`. A scored suite compares standalone Codex with
  one Factory revision. `--factory-only` still compares two current revisions
  on individual cases.
- Read the exported package modules from the pinned Git tree, so adding or
  merging a module needs no evaluator edit.
- Treat any session opened outside Factory dispatch as an incomplete inventory.
- Drop two leftovers in the driver: a second `PATH` assignment that already
  replaced the first, and an agent depth limit for disabled agents.

The unfinished cutover task in the archived `unify-worker-dispatch` change will
not be done.

## Capabilities

### Modified Capabilities

- `delivery-evaluation` drops the cutover requirement and the historical worker
  route.

## Impact

`evaluation/delivery.py`, `evaluation/codex_solver.py`,
`evaluation/runtime_evidence.py`, their tests and `evaluation/README.md`.
Results saved from older revisions stay on disk. Runtime preflights saved
before this change need to be repeated before a scored round. The Factory CLI
is unchanged.
