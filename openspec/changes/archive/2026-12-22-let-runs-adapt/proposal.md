# Let a run adapt without starting over

## Why

The Factory should record facts and enforce a few hard rules, and the agent
should decide what to do. Today a run has to be cancelled and started again when
a model is unavailable, a check changes, the agreement changes or the Factory
itself moves on. The Coordinator also has to confirm by hand that interrupted
work has stopped, which the Factory can check. This is the second of several
changes agreed with the user. It builds on `let-the-agent-decide`.

## What Changes

- Let `dispatch` take `--runtime`, `--model` and `--effort` for one worker turn.
  The saved settings stay the default. A difference between the requested and
  observed settings is shown and no longer blocks the report. `complete` shows
  the Verifier's requested and observed settings.
- Let `integrate` adopt committed project configuration as it adopts guides, run
  every check as now defined and show each change to the Verifier and the user.
- Add `amend FILE --approval TEXT`. The original agreement never changes. Only
  the Coordinator can add an amendment, in the user's words. Earlier checks and
  reviews stop counting, and the Verifier judges against both.
- Let any committed Factory version continue a run, and record each version that
  changed it. Uncommitted changes to the Factory's own files still stop delivery.
  A folder or compiled module planted in the package in place of one of its
  modules is refused before it runs.
- **BREAKING** Remove `dispatch --recover` and `dispatch --abandon`. The next
  delivery command records finished and lost workers and interrupted checks. It
  refuses while a check or a Builder it depends on still runs.
- Show the Verifier work that was committed before the run started.
- State in the specs some behaviour that already holds: which results a command
  returns, where a remedy may appear, and that altered output of a failed check
  is rerun too.

The hard rules stay: completion needs every configured check and a current
Verifier pass on the same clean commit, altered evidence never counts, the
latest review decides, one Builder works at a time and a run stops at ten
repairs.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` adds amendments, adopts configuration and records
  interrupted checks.
- `role-model-selection` changes worker settings, unrecorded worker outcomes,
  the Factory version of a run and the review diff.
- `change-design` amends the agreement of a run that has started.

## Impact

Run, evidence, session, role and project modules, the CLI, the landing tool,
role instructions, the change workflow, the operating guide, the glossary and
tests. Active runs of an earlier version finish with that version. Observer
dispatch and the landing procedure stay as they are here.
