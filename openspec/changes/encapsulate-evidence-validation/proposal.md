# Encapsulate evidence validation

## Why

An earlier passing check can stop counting towards completion while its
output still matters for integrity. Today a maintainer must read both
`mismatches()` and `gate()` to see why.

## What Changes

Move both decisions behind a read-only [Evidence interface](design.md).
A maintainer should be able to change how the helper selects and validates
the results a Verifier must cite by editing Evidence alone.

## Capabilities

No behavioural delta. Preserve the CLI, storage formats, validation rules
and order, diagnostics, exit codes, side effects and recovery paths.

## Acceptance examples

Run the same integration cases before and after extraction. Keep the
Candidate, accepted inputs and required checks fixed across reruns.

| Case | Expected behaviour |
| --- | --- |
| Each required check’s latest result is eligible. A valid passing Verifier report cites exactly those results on a clean Candidate. | `complete` succeeds. |
| A required check passes, then fails. A fresh passing report cites the failure. | Completion refuses the failed result by ID. The earlier pass cannot qualify. |
| A required check passes twice. A fresh report cites the first pass. | Import succeeds. Completion refuses the superseded citation with the latest-result diagnostic. |
| The report cites the second pass, but someone alters the first pass’s output. | `resume` identifies the older path and `complete` refuses. If the active report is also altered, both commands report the output first. |
| Completion refuses the failed check during verification. | Exit 2, save `blocked`, the reason, `completion-blocked` history and recovery guidance. Return to `verifying`, rerun successfully and import a fresh pass. Completion clears the blocker. |

## Impact

Limit delivery to the single standard-library `neumann-factory` file and
integration tests. Leave collection, report registration and invalidation
unchanged. Defer session ownership and Run, Role and Session abstractions.
Exclude bug fixes and new workflow restrictions.
