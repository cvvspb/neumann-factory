## Why

A proposal and its accompanying requirements receive the same validation.
A Coordinator can supply the accepted paths as one ordered list without
choosing a different option for each additional file.

## What Changes

- **BREAKING** Replace `start --binding-file` with one multi-value
  `--change PATH [PATH ...]`. Preserve the first path as the primary reference.
- Keep `--accepted-revision` and its validation rules. Multiple files need
  the accepted project commit. A single file can still be used on its own.
- Update commands and instructions while preserving the recorded agreement,
  handoff, dispatch, reconciliation and verification semantics.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` defines how to pass the accepted files together.

## Impact

Update the start parser and run creation, affected callers, tests, guides,
role instructions and workflow. Keep project configuration unchanged.
