# Let the agent decide the next step

## Why

The Factory should record facts and enforce a few hard rules, and the agent
should decide what to do. Today it also suggests a next step, refuses work that
is safe to do and rejects reports over details it already knows. This is the
first of several changes agreed with the user. It covers the core delivery loop.

## What Changes

- **BREAKING** Remove `next_action` from the run record, command results,
  handoff and invocation status. Every command returns the phase, mismatches,
  constraints, unresolved invocations, `outstanding_checks` and `repairs`.
  `dispatch` returns them under `run`.
- Keep the stop at ten repairs. Only the user can allow more in the same run.
  `repair --approval TEXT` quotes their words and allows ten more.
- Let `repair` run without an earlier verification or failure, and accept any
  revised brief.
- Let a Builder dispatch and `repair` go ahead when the candidate moved, a
  guide or check directory is missing or check output was altered. They show
  each problem as `known_problems`. Integration, a Verifier review, accepting
  its report and completion still need these resolved.
- Let `integrate` rerun a check whose output was altered. The altered result
  never counts.
- Keep the file and hash of a Builder report without checking its format.
- Ask a Verifier only for its verdict, omissions and findings. The Factory
  compares its own saved review context and stops asking for copied IDs.
- Keep a worker's report usable after a Coordinator takeover.
- Let `dispatch` start a Verifier while a check fails. Completion still needs
  every check to pass.
- Delete the spec scenarios that only cover removed options and old records.

The hard rules stay: completion needs every configured check and a current
Verifier pass on the same clean commit, altered evidence never counts, the
latest review decides and the saved agreement stays protected.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` reports facts instead of a next action and changes the
  rules for repairs, drift and altered output.
- `role-model-selection` changes default dispatch, report contents and takeover.
- `factory-tracing` loses two scenarios about removed options.

## Impact

Run, evidence and session modules, the CLI, role instructions, the change
workflow, the operating guide and tests. Active runs finish with their pinned
Factory version. Observer dispatch and its report stay as they are here.
