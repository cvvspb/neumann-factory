## MODIFIED Requirements

### Requirement: Use the checkout's sole active run

The Factory SHALL use the checkout's sole active run for `dispatch`,
`integrate`, `repair`, `cancel`, `complete` and `resume`. The Factory SHALL retain generated run IDs,
checkout ownership checks and evidence identity. Resume SHALL return the
saved `framework_revision` and `role_settings` as top-level fields.

#### Scenario: Recover the saved launch choices

- **WHEN** a caller uses `resume` after the installation's local main or the role defaults change
- **THEN** the response includes the run's recorded Factory revision and role settings with their sources, even when the running Factory cannot be used
- **AND** inspection leaves the saved run unchanged

#### Scenario: Work in a linked worktree

- **WHEN** two worktrees each have an active run and older completed or cancelled runs
- **THEN** a delivery command targets only the active run in the selected worktree, including when it is blocked
- **AND** resume leaves completed and cancelled runs and their handoffs untouched

#### Scenario: Inspect a finished run

- **WHEN** someone investigates a completed or cancelled run
- **THEN** the instructions direct them to the saved or archived `handoff.md`, `run.json` and captured artifacts

#### Scenario: No safe selection

- **WHEN** an active run is required but no active run exists, the choice is ambiguous or an unsafe or incomplete record prevents reliable selection
- **THEN** the helper refuses with a diagnostic before dispatch or mutation and never guesses from recency
- **AND** the diagnostic distinguishes no active run from multiple active runs, identifying conflicting run IDs or a problematic record when applicable
- **AND** a fresh dispatch uses the selected snapshot without holding the Coordinator write lock for the worker's lifetime

#### Scenario: Another file sits beside the runs

- **WHEN** `.agent/runs/` holds a file that is no run, such as `.DS_Store`
- **THEN** every command works as it does without that file and leaves it in place

#### Scenario: A Coordinator returns after replacement

- **WHEN** a delayed command targets the active run from a known different Coordinator thread or independently identifiable session
- **THEN** the Factory prevents unintended dispatch or mutation and explains how to inspect the handoff and explicitly record a takeover
- **AND** a returning Coordinator can inspect with resume and take over the active run via `resume --takeover` before continuing
- **AND** missing runtime identity alone does not prevent delivery

### Requirement: Give each part of the run record one owner

The Factory SHALL save a run as one `run.json` with the sections `run`,
`evidence` and `sessions`. Only the owning module SHALL read or write the
contents of its section. Each save SHALL replace all three sections together.
A registered report SHALL identify its producer by invocation ID.

#### Scenario: Save a worker return

- **WHEN** a Verifier return is registered
- **THEN** one save records the report, the review state and the settled invocation
- **AND** the report names the invocation that produced it, independently of the order in which sessions were recorded

#### Scenario: Refuse a worker return

- **WHEN** a Verifier return is invalid, stale or cannot be attributed
- **THEN** no approval remains for the run and the problem is recorded with that invocation
- **AND** the review can be repeated with a new invocation

#### Scenario: Read a run from outside delivery

- **WHEN** landing or Observer feedback needs the state of a run
- **THEN** it uses the summaries and completion answer of the owning modules
- **AND** it holds no separate copy of the completion rules

#### Scenario: Pass over a finished earlier record

- **WHEN** the checkout holds a run whose record says that it completed or was cancelled, in this or an earlier format, even if the rest of the record is damaged
- **THEN** it does not block starting or selecting another run, and stays unchanged
- **AND** a run folder whose phase cannot be read is refused by name, because it could be the active run
- **AND** the active run is still validated in full

### Requirement: Report the state of a run as facts

The Factory SHALL report the phase, observed checkout, pinned candidate,
amendments, configuration changes, Factory versions, mismatches, constraints,
unresolved invocations, outstanding checks and repairs used and allowed. It
SHALL NOT suggest a next step. The command result, the handoff and `resume`
SHALL agree for the same state. `resume` SHALL leave the run record unchanged.

#### Scenario: Read the state after a failed check

- **WHEN** a configured check fails and the Coordinator reads the integration result, the handoff or `resume`
- **THEN** each names the outstanding check and the constraint it causes
- **AND** the Coordinator decides whether to retry, repair, request a review or cancel

#### Scenario: Read the state with a worker outstanding

- **WHEN** a Builder or Verifier invocation is running or its outcome is not yet recorded, including after a takeover
- **THEN** `resume` and the handoff identify the invocation and its observed outcome
- **AND** completion does not rely on an earlier review while a newer one is pending

#### Scenario: Read a finished run

- **WHEN** a run completes or is cancelled
- **THEN** its handoff shows the final phase and the preserved evidence

#### Scenario: Read the state from any delivery command

- **WHEN** the Coordinator runs `start`, `dispatch`, `integrate`, `repair` or `amend`
- **THEN** the result includes the state of the run, which `dispatch` returns under `run`
- **AND** it names a required check that has no current result as missing, without showing an earlier attempt's pass

#### Scenario: Read a refusal

- **WHEN** a command is refused and there is a way to resolve the refusal
- **THEN** its error message MAY name it
- **AND** saved state, the handoff and worker openings hold the problem alone

#### Scenario: Another Coordinator inspects the run

- **WHEN** a known different Coordinator runs `resume`
- **THEN** the response alone adds that the run belongs to another Coordinator, and the shared handoff does not

#### Scenario: Read the state while another command works

- **WHEN** the Coordinator runs `resume` while another command holds the checkout, such as `integrate` running its checks
- **THEN** it returns the last saved state with the present observations and says that another command is running
- **AND** it does not describe a check of that command as interrupted
- **AND** it changes no file, including the handoff
- **AND** every other delivery command, including `resume --takeover`, still refuses

#### Scenario: Observe an untracked Git repository

- **WHEN** the project contains an untracked Git repository
- **THEN** the observed checkout lists it as an untracked path and is not clean
- **AND** starting, resuming, repairing and dispatching a Builder work as with any untracked file, and integration refuses
