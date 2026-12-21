# Boundaries

The goal is deep modules with small interfaces. A caller should be able to
deliver a run without knowing how approval, attribution or ownership are stored.

- **Run** owns `run`: identity, phase, candidate, assignments, accepted inputs,
  repairs and history. It sequences the other modules and saves the record.
- **Evidence** owns `evidence`: captured checks, registered reports and the
  review state. It decides what can count towards completion.
- **Sessions** owns `sessions`: Coordinator launches and worker invocations with
  their settlements. It decides whether a return can be attributed and is current.

Run keeps the dispatch lifecycle set by `unify-worker-dispatch`: reservation
withdraws approval before the worker starts, and recovery, abandonment and
takeover go through Run under the checkout lock. The other two modules decide
the parts they own when Run asks them.

Run passes a section to its owner and writes back what `to_record()` returns.
It never looks inside. Outside readers open a run and use `summary()`. `Run.read`
opens one in its checkout. `Run.inspect` opens a copy kept elsewhere, which the
isolated evaluator uses. The evaluator still hashes the captured bytes itself.

# Values passed between modules

`RunFacts` is frozen at `start`: run and project identity, checkout, Factory
revision, configuration, required checks, starting commit and role settings.
`Progress` is a frozen view of what moves during delivery: phase, candidate,
accepted input fingerprint, current assignment and integration count. Run builds
it for each call, so neither module holds a copy that can go stale.

`Producer` identifies a worker return by its invocation ID. Evidence saves what
it needs to judge the report later, namely the assignment attempt, the review
context and the capture hashes, alongside the report.

# Review state

`review` has two fields, `pending` and `report`. Starting a review sets `pending`
and withdraws the current report. A registered return replaces both. A failed or
abandoned return clears `pending`. A new check or a repair withdraws the report.
A pending review always prevents completion.

A report counts only with the complete capture of the turn that produced it. The
capture's own `invocation.json` lists its files, and Evidence compares that list
with the saved one before checking the hashes.

The design was drawn at `7407427`. Worker dispatch has since been unified, so
the continued-review marker it proposed to merge is already gone. Invocations
take the place of its dispatch slots, and settling one already updates the
session, so there is no second list of worker sessions to keep in step.

# Landing

`tools/land.py prepare` opens the delivery run with the package beside the
script and asks Evidence for completion problems. The review context records the
integration it covers and leaves out the phase, so the same rules judge a run in
`verifying` and one that is already `complete`. Observer feedback uses them too.

A delivery run can be pinned to another Factory revision than the script's
checkout, for example after `main` has moved. Its own helper already judged
completion. Landing checks the saved evidence again with the rules beside the
script, and refuses a record it cannot read. The safeguards that belong to
landing stay in the script: worktree and branch ownership, clean pins, linear
history, required checks on the combined candidate, the target lock and archive.

Preparation then records the hash of the run record and of every file that
judgement relied on. Later steps compare the hashes. Equal bytes keep the
judgement valid, and the package can move with `main` without blocking `land`
or `cleanup`. A cleanup retry checks the archived copies after the worktree is gone. Linked runs need the sectioned format, a terminal phase and no
running check or live worker.

# Format

There is no version marker and no migration. A record without the three sections
is refused with its path and recorded Factory revision. A finished one is
passed over when a command selects or starts a run, because it has no work left
to protect. An unfinished one blocks, since its workers may still be running.

# Checks

A structural test fails if a module outside the owner names an owned key or
reaches a private attribute of Evidence or Sessions. The existing CLI tests keep
their expectations and read the new record through one test helper.
