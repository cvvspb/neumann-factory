# Number each integration and derive what still counts

## Why

Evidence keeps several stored answers to one question: does this result still
count? They are an invalidation reason and an eligible flag on each check, a
pending review, a current report, and comparisons of the attempt, inputs,
candidate and required checks. Every command that changes the run has to update
the right ones. Evidence and Sessions also both store every worker report, and
each load checks that the two copies agree.

The architecture review of 22 December computed the rule below beside the present
one in the 12 test modules that use runs. All 1,244 answers were the same.

## What Changes

- `integrate` saves a number when it pins a candidate. Each check and each review
  carries the number of the integration it was made for.
- Whether a result counts is worked out when someone asks: it belongs to the
  pinned integration, it is the latest of its kind and its files are intact. A run
  that is building has no pinned integration, so nothing counts.
- Worker reports are saved only in `sessions`, with the invocation that wrote
  them. Sessions validates a return and settles it in one step.
- The stored flags and the methods that only kept them up to date go away.
- Landing and other readers ask Run whether it can complete and what the decision
  rests on. They no longer pass one module's answer to another.
- **BREAKING** An unfinished run in the earlier record format is refused with the
  Factory revision that created it. Finish or cancel it with that revision.
  Finished ones are passed over. There is no migration.

These rules stay as they are: the latest review decides, a pending, failed or
lost review leaves no earlier approval, altered files never count, a new check
needs a new review, and a repair or an amendment withdraws earlier results.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` defines the integration number, what counts and where a
  report is saved.

## Impact

`neumann_factory/` (`evidence.py`, `session.py`, `run.py`, `common.py`),
`tools/land.py`, the evaluator's reading of dispatch captures, tests and the
operating guide. CLI commands, flags, exit codes and agent roles stay the same.
