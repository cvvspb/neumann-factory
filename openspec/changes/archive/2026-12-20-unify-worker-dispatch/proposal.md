## Why

Factory dispatch applies the pinned opening and captures the worker's return for
Claude Code. Native Codex delivery asks the Coordinator to assemble the opening,
choose the conversation and submit the return. In the December 20 rerun, the
Django 11400 Coordinator asked for a prose verdict and registered a JSON version
that omitted the worker's findings. The verdict direction survived. Both model
settings used native Codex, so the result identifies a handoff failure and
supplies no comparison of runtimes or report storage methods.

## What Changes

- **BREAKING** Use `dispatch` for Builder, Verifier and the in-run advisory Observer
  through the installed Codex and Claude Code CLIs. Factory prepares openings,
  chooses continuations and binds each turn to one invocation. Interactive
  Coordinator and design chats use their existing entry points.
- **BREAKING** Each worker writes one `report.json` in its invocation directory.
  Factory registers that file in place. Remove `report` and the manual report
  arguments to `integrate`. Remove Designer and Coordinator from dispatch.
  Retire the native Codex subagent route for Factory delivery.
- Recover a finished invocation with `dispatch --recover ID` and settle a stopped
  invocation with no recoverable outcome with `dispatch --abandon ID`. Both
  operations address an exact invocation and launch no worker.
- Allow integration once the Builder outcome is settled, including a stopped
  Builder with a failed handoff and reviewed work produced directly by the
  Coordinator. Retain the handoff failure in the run evidence.
- Keep runtime-owned permissions, the independent Verifier workflow, the
  configured check gate and project-local Observer feedback. Qualify the new
  worker route in the isolated evaluator and compare it with the pinned native
  Codex baseline.

## Capabilities

### Modified Capabilities

- `role-model-selection` defines worker-only dispatch, continuation and report attribution.
- `accepted-run-inputs` defines Builder settlement before integration.
- `factory-tracing` separates local worker recovery from tracing operations.
- `delivery-evaluation` qualifies and compares the actual worker launch routes.

## Impact

Update the CLI, runtime modules, role instructions, workflow, operating guide,
fixtures and isolated evaluator together. Preserve the existing approval and
tracing policies. Historical runs and the native evaluation baseline use their
pinned Factory revisions. The installed Factory uses one delivery route.
