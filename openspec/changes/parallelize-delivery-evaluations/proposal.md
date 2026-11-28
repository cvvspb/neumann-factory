## Why

The delivery evaluation runs one case and finishes each solver's submission and
grade before starting the next solver. It also embeds the pilot's target,
checks and grading criteria in the shared code. A growing case set needs to
run independent attempts concurrently and register cases from different projects.

## What Changes

- Compare the selected solvers across multiple registered cases in parallel by
  default. Start with a configurable limit of two jobs and allow an explicit
  `--jobs` override, including `--jobs 1` for sequential runs.
- Let a case supply its own target, solver checks and independent grading recipe.
  Keep dispatch and the common grader usable across target projects.
- Keep per-case comparison evidence and add a batch summary linking to it.
- Give temporary resources batch ownership, clean them up on exit, and
  provide targeted recovery for an abandoned batch.

## Capabilities

### Modified Capabilities

- `delivery-evaluation` runs and reports independent comparisons across selected
  cases from multiple target projects.

## Impact

The change covers the local evaluation tools, case format, documentation and
tests. Migrate the existing pilot and demonstrate the case interface with a
fixture from a different target project. The first delivery covers cases that
run offline in their pinned Docker images. Separate service containers, live
service dependencies and selecting new scored cases are follow-up work.
