## Why

Independent scenarios make review less dependent on the Builder's account.
Their value depends on what each scenario predicts, which behavior its
evidence reaches, and whether repairs preserve the basis for the expectation.

## What Changes

- Ground each scenario in concrete inputs and an observable expectation
  based on accepted requirements or relevant pre-change behavior. Preserve
  expectations across repairs and explain material revisions using independent
  evidence.
- Where practical, exercise representative scenarios through the interface
  consumers use. Consider relevant behavior before and after the changed code,
  including failure paths that bypass it.
- Use substitutes to isolate dependencies or reproduce conditions while
  exercising the behavior under review. Explain what such diagnostics
  establish and what remains unverified.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` strengthens how the Verifier derives, exercises and
  revisits independent scenarios.

## Impact

Integrate the guidance into the existing paragraphs in `roles/verifier.md`
and the corresponding OpenSpec requirement. The change concerns review
judgment within the existing workflow and findings. It adds no mandatory
execution path, test method, evidence requirement, blocker rule, phase or
report field. Runtime, dispatch, CLI and an evaluation rerun are outside
scope.
