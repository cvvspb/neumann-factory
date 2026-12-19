## Why

The runtime already decides what a worker can access. Maintaining another
tool list for every role makes projects depend on a Factory change whenever
they adopt a new review tool or development environment. The Factory should
coordinate work, preserve evidence and define the duties of each role.

## What Changes

- **BREAKING** Remove Factory-managed tool selection and permission modes for
  all roles. Respect the host's existing permission decisions. Leave the
  removed `--tools` and `--allowed-tools` options unavailable.
- Keep role responsibilities, including preservation of the candidate and
  shared evidence during verification. A Verifier may investigate with the
  available runtime tools. Only the Coordinator records authoritative checks.
- Keep unattended dispatch using `--permission-prompts none`, the current
  safe-mode and explicit tracing startup paths, and existing evidence gates.
  Preserve the review diff and other context supplied to workers.
- Add no sandbox, experiment workflow, caller options or settings. Changing
  Claude Code startup customisation, including `--safe-mode`, is a separate
  decision. Independent evaluation isolation remains in place.

## Capabilities

### Modified Capabilities

- `role-model-selection` delegates tool availability and permissions to the runtime.

## Impact

Update dispatch, tests, role instructions and operator guidance. Continue
applying the saved runtime, model and effort. The runtime can deny access an
agent needs, and the Factory no longer promises a technically read-only
review session. Preserve unrelated active proposals and historical archives.
