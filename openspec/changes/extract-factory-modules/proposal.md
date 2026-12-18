# Extract Run, Role, Session and Evidence

## Why

Changing the captured output format currently requires coordinated edits in check execution
and completion validation. A Claude dispatch reconstructs role settings and assignment
identity by reading the run dictionary and loading the helper as a script.

## What Changes

Move the four responsibilities into importable Python modules. Keep both executable names,
arguments, diagnostics, on-disk records, checkpoint semantics and agent workflow. Use the
standard library throughout. Remove the one-file rule from the contributor instructions.

## Capabilities

No workflow or CLI delta. The existing helper revision check and framework snapshots must
cover all Python sources of the split helper. The evaluator must install those same sources
from the selected revision and continue to support historical single-file revisions.

## Impact

The scripts, the bundled tracing adapter, the isolated evaluation installer, tests and
contributor guidance change together. Existing receipts, role defaults and projects require
no edits. Saved runs continue to use their matching Factory checkout.
