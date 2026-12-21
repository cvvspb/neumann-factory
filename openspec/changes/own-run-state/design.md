# Boundaries

The goal is deep modules with small interfaces. A caller should be able to
deliver a run without knowing how approval, attribution or ownership are stored.

- **Run** owns `run`: identity, phase, candidate, assignments, accepted inputs,
  repairs and history. It sequences the other modules and saves the record.
- **Evidence** owns `evidence`: captured checks, registered reports and the
  review state. It decides what can count towards completion.
- **Sessions** owns `sessions`: Coordinator launches and worker invocations with
  their settlements. It decides whether a return can be attributed and is current.

Run passes a section to its owner and writes back what `to_record()` returns.
It never looks inside. Outside readers open a run and use `summary()`.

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

The design was drawn at `7407427`. Worker dispatch has since been unified, so
the continued-review marker it proposed to merge is already gone. Invocations
take the place of its dispatch slots, and settling one already updates the
session, so there is no second list of worker sessions to keep in step.

# Landing

`tools/land.py prepare` opens the delivery run with the package beside the
script and asks Evidence for completion problems. It refuses if the run was
recorded by different Factory sources, since those rules could differ. Running
the script from a matching Factory checkout resolves that.

Preparation then records the hash of the run record and of every file that
judgement relied on. Later steps compare the hashes. Equal bytes keep the
judgement valid, and the package can move with `main` without blocking `land`
or `cleanup`. Linked runs need the sectioned format, a terminal phase and no
running check or live worker. They can come from another Factory revision.

# Format

There is no version marker and no migration. A record without the three sections
is refused with its path and recorded Factory revision. The refusal applies to every
record in the checkout, including finished ones, so a run is started from a
worktree without earlier-format records.

# Checks

A structural test fails if a module outside the owner names an owned key or
reaches a private attribute of Evidence or Sessions. The existing CLI tests keep
their expectations and read the new record through one test helper.
