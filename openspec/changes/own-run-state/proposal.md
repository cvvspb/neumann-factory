## Why

Run, Evidence and Session share one mutable run dictionary. Any of them can
read or change any key, so a caller must know which report is approved, how
reports point into the session list and in what order a worker return is
checked. `tools/land.py` and the Observer feedback commands parse the same
file with their own copy of the rules. A change to the approval rule touches
several modules.

## What Changes

- `run.json` holds three sections, `run`, `evidence` and `sessions`. Each is
  read and written only by its owning module. One atomic save covers all three.
- Evidence owns checks, reports and a single review state. Callers give it
  commands and ask for its summary or its completion problems.
- A `Sessions` class replaces the loose session functions. It owns Coordinator
  ownership and worker invocations.
- A report identifies its producer by invocation ID instead of list position.
- `tools/land.py` and the feedback commands use these modules. The separate
  completion rules in `tools/land.py` go away.
- **BREAKING** Unfinished runs recorded in the earlier flat format are refused.
  Finish or cancel them with their matching helper first. There is no
  migration. Finished ones stay readable as files and do not block new runs.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` defines the sectioned record, its owners and the
  refusal of the earlier format.
- `parallel-factory-runs` defines how landing judges a completed run.

## Impact

`neumann_factory/`, `tools/land.py`, the LangSmith adapter, the evaluator's
reading of dispatch captures, tests and the operating guide. CLI commands,
flags, exit codes, delivery rules and agent roles stay the same.
