## MODIFIED Requirements

### Requirement: Validate Factory records by their contents

The Factory SHALL use project configurations, run records and Verifier
reports without requiring, emitting or interpreting a `format_version` field.
It SHALL retain the other input, checkout, revision and evidence checks.

#### Scenario: Deliver without format markers

- **WHEN** a valid project configuration and a valid passing Verifier report omit the field
- **THEN** attachment, start, resume, worker report registration and completion work with the required eligible checks
- **AND** the new run record has no format marker

#### Scenario: Reject invalid records

- **WHEN** a configuration lacks required inputs, a run belongs to another checkout or a Verifier omits required evidence fields
- **THEN** the corresponding operation still refuses the invalid record

### Requirement: Require all configured checks for completion

The Factory SHALL run every configured check on successful entry into
verification. It SHALL persist the pin before launching commands, retain
each attempt's evidence and return failed or incomplete results clearly.
Each captured execution SHALL have its own `checks/check-<execution-id>/`
directory within the run. Worker reports SHALL remain separate artifacts.
Only a fresh passing Verifier verdict citing the current full set and
the pinned candidate and inputs SHALL permit completion.

#### Scenario: Run only one check during development

- **WHEN** the Builder or Coordinator runs tests directly during development
- **THEN** those diagnostics do not satisfy the Factory's verification requirements
- **AND** integration captures all configured checks independently, including any checks previously run by hand

#### Scenario: Reconcile a changed configuration

- **WHEN** a project adds, removes or redefines a required check during delivery
- **THEN** the saved definitions remain binding and the Coordinator must restore them or start another run for the revised configuration

#### Scenario: Reject removed flags

- **WHEN** a caller tries the removed check or checkpoint commands or obsolete manual check selection
- **THEN** the Factory refuses before mutation or command execution

#### Scenario: Retry only failed and missing evidence

- **WHEN** a configured check fails on a valid pin
- **THEN** integration remains in verifying and reports the failure, continuing other configured checks while safe
- **AND** another explicit integrate on the same clean pin, agreement and attempt runs only failed and missing checks, including unfinished executions once accounted for
- **AND** valid earlier passes stay eligible, running another check clears any superseded review, and a repeat with every check passing neither reruns checks nor duplicates reports
- **AND** altered evidence, stale results, changed inputs or a moved candidate cannot be treated as an eligible pass or authorize a silent repin

### Requirement: Select the active run in the checkout

The Factory SHALL use the checkout's sole active run for `dispatch`,
`integrate`, `repair`, `cancel`, `complete` and `resume`. The CLI SHALL reject
`--run ID` without aliases. The Factory SHALL retain generated run IDs,
checkout ownership checks and evidence identity. Recovery and abandonment
SHALL identify an invocation in the selected active run. Resume SHALL return the
saved `framework_revision` and `role_settings` as top-level fields.

#### Scenario: Recover the saved launch choices

- **WHEN** a caller uses `resume` after the installation's local main or the role defaults change
- **THEN** the response includes the run's recorded Factory revision and role settings with their sources, even when reporting a helper mismatch
- **AND** inspection leaves the saved run unchanged

#### Scenario: Work in a linked worktree

- **WHEN** two worktrees each have an active run and older completed or cancelled runs
- **THEN** a delivery command targets only the active run in the selected worktree, including when it is blocked
- **AND** resume leaves completed and cancelled runs and their handoffs untouched

#### Scenario: Inspect a finished run

- **WHEN** someone investigates a completed or cancelled run
- **THEN** the instructions direct them to the saved or archived `handoff.md`, `run.json` and captured artifacts
- **AND** `resume --run ID` is rejected before refreshing a handoff or modifying any run, even when an active run exists

#### Scenario: No safe selection

- **WHEN** an active run is required but no active run exists, the choice is ambiguous or an unsafe or incomplete record prevents reliable selection
- **THEN** the helper refuses with a diagnostic before dispatch or mutation and never guesses from recency
- **AND** the diagnostic distinguishes no active run from multiple active runs, identifying conflicting run IDs or a problematic record when applicable
- **AND** a fresh dispatch uses the selected snapshot without holding the Coordinator write lock for the worker's lifetime

#### Scenario: A Coordinator returns after replacement

- **WHEN** a delayed command targets the active run from a known different Coordinator thread or independently identifiable session
- **THEN** the Factory prevents unintended dispatch or mutation and explains how to inspect the handoff and explicitly record a takeover
- **AND** a returning Coordinator can inspect with resume and take over the active run via `resume --takeover` before continuing
- **AND** missing runtime identity alone does not prevent delivery

#### Scenario: Retry a saved trace

- **WHEN** the caller tries to use a saved Claude session ID for a manual publication or nesting retry
- **THEN** dispatch refuses the removed operation even if the original run has ended and a different run is active
- **AND** automatic integration work remains tied to the original capture independently of active-run selection

### Requirement: Derive the next action from current progress

The Factory SHALL reject `checkpoint --next` before mutation and derive
next-action guidance from the current run and evidence. The command
result, generated handoff and `resume` SHALL agree for the same state and
observations. Guidance SHALL neither execute a step nor change eligibility,
control flow or approval. Inspection with resume SHALL preserve the authoritative run record.

#### Scenario: Follow verification to completion

- **WHEN** the Coordinator integrates reviewed work and moves to verifying without supplying a next action
- **THEN** guidance points to explicit integration retries for failed or missing checks and then fresh verification when all latest required results qualify
- **AND** after a matching eligible passing review the guidance points to completion, never another Builder dispatch
- **AND** a failed, inconclusive, superseded or invalid review does not suggest that approval is complete

#### Scenario: Recover and finish

- **WHEN** a run has unfinished checks, unexpected input changes or drift from a pinned verification candidate, blockers or an exhausted repair budget
- **THEN** guidance surfaces the applicable inspection or recovery step before ordinary delivery and respects existing recovery safeguards
- **AND** a repair or new assignment gives guidance for the current attempt and ignores superseded evidence
- **AND** completed and cancelled runs give terminal guidance without directing further delivery

#### Scenario: Inspect an unsettled Builder

- **WHEN** a Builder is still running or the active attempt has an unregistered capture or an unresolved interrupted invocation
- **THEN** resume and the handoff identify the outstanding invocation, the observable outcome and whether to wait, recover or account for the stopped worker
- **AND** a settled failed handoff stays visible alongside the guidance for reviewed work

#### Scenario: Inspect a pending Verifier review

- **WHEN** a newer Verifier invocation is awaiting a return or reconciliation for the current integrated candidate
- **THEN** resume and the handoff identify the invocation and its available recovery step and withhold completion guidance based on the earlier review
- **AND** this guidance persists after a Coordinator takeover until the newer invocation is reconciled

#### Scenario: Reject the removed option

- **WHEN** the caller supplies `--next` to checkpoint, including alongside another valid change
- **THEN** the CLI refuses before changing run state or the handoff and does not expose a replacement override

### Requirement: Use explicit commands for lifecycle decisions

The Coordinator SHALL be able to integrate, repair and cancel with separate
commands. Each SHALL operate under the existing checkout lock and Coordinator
identity rules, record meaningful history automatically, derive current
guidance and retain applicable tracing and evidence safeguards. Initial
integration SHALL require that any Builder capable of affecting the candidate
has stopped and its invocation is settled. Integration SHALL permit reviewed
work produced directly by the Coordinator and reviewed work from a settled
Builder with a failed or missing report. Keep the missing or failed handoff
visible, including its invocation reference. Only `cancel` SHALL accept an
optional positional explanation. `repair` SHALL accept an optional assignment
file. The CLI SHALL reject obsolete flags and commands without aliases.

#### Scenario: Reject obsolete explanations before changing a run

- **WHEN** the Coordinator supplies `--report` or `--session-id` to `integrate`, `--reason` to `integrate`, `repair` or `cancel`, a positional explanation to `integrate`, or obsolete `--assignment` to `repair`
- **THEN** the CLI reports a usage error without changing the run or executing checks

#### Scenario: Integrate and verify the current implementation

- **WHEN** the Coordinator runs `integrate` on reviewed, committed work with no unresolved Builder invocation
- **THEN** Factory pins the clean candidate, enters verifying and executes the required checks
- **AND** the result identifies the candidate, check outcomes and next action without committing files or automatically dispatching a Verifier
- **AND** a registered Builder report is optional

#### Scenario: Integrate after a failed Builder handoff

- **GIVEN** the Builder has stopped and its terminal failure or abandonment is recorded
- **WHEN** the Coordinator reviews and commits the candidate and runs `integrate`
- **THEN** the failed or missing Builder report does not prevent initial integration
- **AND** the integration and handoff preserve the failure and its invocation reference
- **AND** required checks and a fresh qualified Verifier report still govern completion

#### Scenario: Verify a previously integrated candidate

- **WHEN** the Coordinator retries integration on the current clean verification pin
- **THEN** Factory retries only outstanding required checks without requiring a new Builder invocation, commit or report

#### Scenario: Integration cannot proceed

- **WHEN** a Builder can still affect the candidate, its invocation needs recovery or abandonment, the candidate is dirty, the saved agreement is altered or another required safeguard fails
- **THEN** initial integration leaves the candidate unpinned, executes no required checks and identifies the blocker

#### Scenario: Repair the same assignment

- **WHEN** the Coordinator runs `repair` after verification or an eligible constrained result
- **THEN** the next attempt consumes the existing repair budget and returns to building with the existing execution instructions, releasing the pin and invalidating previous verification
- **AND** exhausted limits and other safeguards stay in force

#### Scenario: Materially revise a Builder assignment

- **WHEN** the Coordinator supplies `repair FILE` for a materially revised brief
- **THEN** the Factory starts the new assignment in building, preserves earlier records, releases the pin and consumes the existing run-wide allowance once
- **AND** identical briefs, renaming and repeating a previous assignment cannot reset the budget and the revised brief supplements the original agreement

#### Scenario: Cancel active work

- **WHEN** the Coordinator runs `cancel [REASON]` on an active run including during recovery
- **THEN** the run ends as cancelled without requiring a passing result, replaying a command or adopting current files
- **AND** local history records the supplied explanation or a generated cancellation message when omitted
- **AND** the explanation does not affect acceptance or enter tracing payloads
- **AND** the Coordinator is responsible for accounting for any surviving workers first

#### Scenario: Continue checkpointing progress

- **WHEN** a Coordinator performs a meaningful delivery action
- **THEN** the Factory saves history, applicable tracing and handoff guidance without a public checkpoint, manual blocker, or standalone note operation
- **AND** only successful complete grants completion
