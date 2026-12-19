## Why

The last edit to the root README took 369 seconds of unit tests before
landing. Those tests do not check the file or its links. A broken link
to a guide could still pass.

## What Changes

- For a landing that only edits the root `README.md`, check the incoming
  diff and the local links in the committed README. Skip the Python suite,
  OpenSpec validation and dependency setup for that landing.
- Prove the scope against the recorded local main tip. Keep normal checks
  for every other change, including other Markdown files.
- Keep the shared review, branch lock and exact checked fast-forward.

## Capabilities

### Modified Capabilities

- `parallel-factory-runs` defines the checks for a README-only landing on
  Neumann Factory's local main.

## Impact

Repository-local tooling, contributor instructions and Git fixtures. No
changes to the Factory runtime, run evidence, or consumer project policy.
