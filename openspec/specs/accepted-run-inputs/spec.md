# Accepted run inputs

## Purpose

Define how the Factory protects the accepted agreement during building, pins a clean candidate at integration and verifies it against the saved inputs.

## Requirements

### Requirement: Revision-bound multi-file handoff

The Coordinator SHALL supply one or more distinct project-relative files
in a single `start --change PATH [PATH ...]`. The first is the primary change
and the rest are binding inputs. The Factory SHALL require `--accepted-revision`
for multiple files, allow it for a single file and check every selected file
against any supplied revision before run creation. It SHALL reject
`--binding-file`. Existing single-file invocations and run records SHALL
remain usable.

#### Scenario: Only unrelated files have changed

- **WHEN** the accepted proposal, behavioural delta and binding design file supplied together under `--change` still match the handed-over revision but an unrelated commit has advanced HEAD
- **THEN** the Coordinator can start the run and the helper snapshots all three accepted files without changing shared project configuration
- **AND** the proposal remains the primary reference and both additional inputs stay available to workers and verification

#### Scenario: A behavioural delta changed before dispatch

- **WHEN** any selected file differs from the accepted revision, is missing at that revision or is absent from the working tree
- **THEN** the helper identifies the affected input and refuses to start the run or authorise Builder dispatch against a different agreement

#### Scenario: A single accepted file

- **WHEN** the Coordinator passes a single file with or without an accepted revision
- **THEN** the helper continues to use that file as the primary change and checks it against the revision when supplied

#### Scenario: Invalid selection

- **WHEN** the caller omits the paths, repeats a path, supplies several paths without a revision or uses the removed option
- **THEN** start refuses before creating a run

### Requirement: Verification follows the accepted inputs
The helper SHALL bind checks and verification to the accepted inputs throughout the run. The Verifier SHALL be able to cite any of the selected canonical files. An agreed revision during execution SHALL require an explicit `checkpoint --accepted-revision COMMIT`, preserved earlier evidence and fresh eligible verification.

#### Scenario: A selected acceptance example changes during a run
- **WHEN** the Coordinator resumes or attempts completion after a selected behavioural scenario was edited
- **THEN** the helper reports the changed agreement and prevents the earlier checks and verdict from completing the revised change
- **AND** after the revised inputs are explicitly accepted and the implementation integrated, fresh checks and a passing Verifier report can complete the run

#### Scenario: A delivery checkbox changes
- **WHEN** a Builder checks off a task outside the selected binding inputs
- **THEN** the accepted requirements fingerprint stays the same, and the usual clean-candidate rules still apply to the final checks and verdict

#### Scenario: Revise requirements independently of implementation

- **WHEN** the Coordinator records an approved revision of the selected files
- **THEN** the helper checks their bytes against that commit, preserves the previous agreement and evidence, and invalidates superseded checks and review
- **AND** this action cannot silently adopt another implementation commit, change the checks, grant approval or reset repair limits
- **AND** ordinary edits to selected inputs, even a single initially unpinned file, cannot silently revise the saved agreement

### Requirement: Select the project and Factory checkouts

The CLI SHALL default to the Git worktree containing the invoking directory.
An explicit `--project` SHALL select a Git checkout root. The executable's own
installation SHALL supply Factory sources, subject to existing revision checks.

#### Scenario: Run from a subdirectory

- **WHEN** the caller omits the project inside a linked worktree
- **THEN** the helper uses that worktree's root for project paths and run records
- **AND** an explicit project root takes precedence over the current worktree

#### Scenario: No valid checkout

- **WHEN** the caller omits the project outside a Git worktree or explicitly names a subdirectory as the project
- **THEN** the helper refuses before creating project files or run state

#### Scenario: Identify a run's inputs

- **WHEN** a caller starts a run with a primary change path
- **THEN** the run records that path and the selected Factory revision without a second change identifier
- **AND** the CLI rejects `--version`, `--framework` and `start --change-id`

### Requirement: Validate Factory records by their contents

The Factory SHALL use project configurations, run records and Verifier
reports without requiring, emitting or interpreting a `format_version` field.
It SHALL retain the other input, checkout, revision and evidence checks.

#### Scenario: Deliver without format markers

- **WHEN** a valid project configuration and a valid passing Verifier report omit the field
- **THEN** attachment, start, resume, report import and completion work with the required eligible checks
- **AND** the new run record has no format marker

#### Scenario: Reject invalid records

- **WHEN** a configuration lacks required inputs, a run belongs to another checkout or a Verifier omits required evidence fields
- **THEN** the corresponding operation still refuses the invalid record

### Requirement: Attach a project in place

The Factory SHALL accept `init` without subcommand parameters, read the
selected project's `.agent/project.json` in place and preserve the supplied
project choices. It SHALL generate a missing project ID, pin a missing
Factory revision and ensure only run storage is ignored by its added rule.

#### Scenario: First attachment from a linked worktree

- **WHEN** a Coordinator supplies only valid documents and checks and runs `init` from a linked worktree
- **THEN** the helper records a valid project ID derived from the repository name shared by its worktrees, even when the name contains unsupported characters
- **AND** it records the full selected Factory commit and ensures the exact `/.agent/runs/` ignore rule while keeping the configuration trackable

#### Scenario: Preserve project choices

- **WHEN** a valid ID or pin is supplied explicitly or a Coordinator repeats initialization after a Factory update
- **THEN** the helper preserves each supplied value, fills only missing identity fields and leaves an already attached project unchanged

#### Scenario: Missing or invalid project inputs

- **WHEN** the project configuration is missing or invalid, or run storage is already tracked
- **THEN** the helper explains the problem without overwriting the configuration or weakening the storage safeguards

#### Scenario: Refuse obsolete import options

- **WHEN** the caller supplies `init --config` or `init --ref`
- **THEN** the CLI rejects the invocation without changing project files

### Requirement: Configure a project with documents and checks

The Factory SHALL require only a nonempty flat `documents` list of canonical
project-relative files and a nonempty `checks` list of named argument arrays
for attachment. It SHALL retain document and configuration integrity checks,
optional role overrides and the optional repair limit, which defaults to two.
Project configuration SHALL no longer require or define `execution_scope`.

#### Scenario: Snapshot the supplied files

- **WHEN** a run starts with repeated document paths and a root `AGENTS.md`
- **THEN** the Factory captures each configured document and the root instructions once, without guessing additional document paths
- **AND** changing a captured document invalidates the previous verification

#### Scenario: Default and override check settings

- **WHEN** a check supplies only a unique `id` and nonempty `argv`
- **THEN** it runs in the project root with a timeout of 300 seconds
- **AND** valid explicit `cwd` and `timeout_seconds` values take precedence, the captured evidence records the effective settings and the project file omits any implicit defaults

#### Scenario: Reject incomplete or unsafe input

- **WHEN** documents are grouped, empty, missing or outside the project, or checks are empty, duplicated, malformed or use invalid overrides
- **THEN** the Factory refuses the configuration before creating an attachment or accepting a run

### Requirement: Generate run identity and the first action

The Factory SHALL generate and return a unique ID on every successful
`start`, save the required assignment and enter `building` directly.
The handoff SHALL direct the Coordinator to dispatch the Builder without
an initial checkpoint. The Factory SHALL remove the `ready` phase and
continue to reject `start --run` and `start --next`.

#### Scenario: Dispatch immediately

- **WHEN** the Coordinator starts a run with valid inputs and a nonempty assignment
- **THEN** the first assignment is on its first attempt with no repairs used and the Coordinator can dispatch the selected Builder immediately
- **AND** start itself neither launches a Builder nor records a Builder session

#### Scenario: Resume before the first dispatch

- **WHEN** the Coordinator starts a run and resumes it using the returned ID before dispatch
- **THEN** the handoff identifies the same run in building, includes the saved assignment and explains how to dispatch the Builder
- **AND** no Builder has been launched and the handoff needs no caller-supplied next action

#### Scenario: An interruption before dispatch

- **WHEN** the Coordinator returns after an interruption and the checkout or saved inputs have changed
- **THEN** the Coordinator checks the resume result and resolves any mismatches before dispatch
- **AND** an altered accepted agreement still prevents dispatch against the altered files

#### Scenario: Start again for the same change

- **WHEN** the Coordinator ends a run and starts another for the same change
- **THEN** the new run receives a different ID and both runs remain separately addressable

#### Scenario: Obsolete start options

- **WHEN** a caller supplies either `--run` or `--next` to `start`
- **THEN** the CLI refuses before creating a run

### Requirement: Require all configured checks for completion

The Factory SHALL require the full check definitions selected at start throughout the run. It SHALL reject `--required` on both `start` and
`checkpoint` and reject `start --reason`. The Factory SHALL retain its
generated start history and accept optional `checkpoint --reason` for human context.

#### Scenario: Run only one check during development

- **WHEN** the Coordinator captures a passing check and another configured check is missing, failed or ineligible
- **THEN** completion is refused even with a passing Verifier report
- **AND** completion requires fresh eligible passing evidence for the full set and a matching Verifier report

#### Scenario: Reconcile a changed configuration

- **WHEN** a project adds, removes or redefines a required check during delivery
- **THEN** the helper prevents silently switching the check definitions or completing against changed requirements
- **AND** the Coordinator can restore the original configuration or use a new run for the new requirements

#### Scenario: Reject removed flags

- **WHEN** the caller provides a removed start option, `checkpoint --required` or `checkpoint --reconcile`, even alongside valid options
- **THEN** the command is rejected without creating or updating a run or handoff

### Requirement: Select the active run in the checkout

The Factory SHALL use the selected checkout's sole active run for
`dispatch`, `checkpoint`, `integrate`, `repair`, `cancel`, `check`, `complete` and
unqualified `resume`. Only `resume` among these SHALL accept `--run`. The Factory SHALL retain generated run
IDs, checkout ownership checks, evidence identity and explicit lookups via
`resume --run ID` and `role-settings --run ID`.

#### Scenario: Work in a linked worktree

- **WHEN** two worktrees each have an active run and older completed or cancelled runs
- **THEN** a delivery command targets only the active run in the selected worktree, including when it is blocked
- **AND** explicit resume can still inspect a terminal run without selecting it for delivery

#### Scenario: No safe selection

- **WHEN** an active run is required but no active run exists, the choice is ambiguous or an unsafe or incomplete record prevents reliable selection
- **THEN** the helper refuses with a diagnostic before dispatch or mutation and never guesses from recency
- **AND** a fresh dispatch uses the selected snapshot without holding the Coordinator write lock for the worker's lifetime

#### Scenario: A Coordinator returns after replacement

- **WHEN** a delayed command targets the active run from a known different Coordinator thread or independently identifiable session
- **THEN** the Factory prevents unintended dispatch or mutation and explains how to inspect the handoff and explicitly record a takeover
- **AND** a returning Coordinator can inspect with resume and register via the existing Coordinator checkpoint before continuing
- **AND** missing runtime identity alone does not prevent delivery

#### Scenario: Retry a saved trace

- **WHEN** the caller tries to use a saved Claude session ID for a manual publication or nesting retry
- **THEN** dispatch refuses the removed operation even if the original run has ended and a different run is active
- **AND** automatic integration work remains tied to the original capture independently of active-run selection

### Requirement: Derive the next action from current progress

The Factory SHALL reject `checkpoint --next` before mutation and derive
next-action guidance from the current run and evidence. The checkpoint
result, generated handoff and `resume` SHALL agree for the same state and
observations. Guidance SHALL neither execute a step nor change eligibility,
control flow or approval. Resume SHALL preserve the authoritative run record.

#### Scenario: Follow verification to completion

- **WHEN** the Coordinator integrates a Builder return and moves to verifying without supplying a next action
- **THEN** guidance points to the outstanding or failed required checks and then fresh verification when all latest required results qualify
- **AND** after a matching eligible passing review the guidance points to completion, never another Builder dispatch
- **AND** a failed, inconclusive, superseded or invalid review does not suggest that approval is complete

#### Scenario: Recover and finish

- **WHEN** a run has unfinished checks, unexpected input changes or drift from a pinned verification candidate, blockers or an exhausted repair budget
- **THEN** guidance surfaces the applicable inspection or recovery step before ordinary delivery and respects existing recovery safeguards
- **AND** a repair or new assignment gives guidance for the current attempt and ignores superseded evidence
- **AND** completed and cancelled runs give terminal guidance without directing further delivery

#### Scenario: Reject the removed option

- **WHEN** the caller supplies `--next` to checkpoint, including alongside another valid change
- **THEN** the CLI refuses before changing run state or the handoff and does not expose a replacement override

### Requirement: Describe checkpoint activity automatically

The Factory SHALL accept every otherwise valid checkpoint without a reason.
It SHALL generate an accurate history description from the operation and
preserve additional human context when supplied. Check invalidations and
superseded agreements SHALL retain meaningful explanations even when no
reason is supplied.

#### Scenario: Routine and combined operations

- **WHEN** a Coordinator records progress, combines a session and report with other changes, or acknowledges an interrupted check without `--reason`
- **THEN** the history describes what was actually recorded, including the cause of evidence invalidation where applicable
- **AND** the handoff remains useful without claiming a gate passed based on report import alone

#### Scenario: Explain a decision

- **WHEN** a Coordinator adds a reason to a checkpoint, including a revised accepted agreement
- **THEN** the explanation is retained in history and applicable agreement or invalidation records
- **AND** free text is not used to decide eligibility or added to metadata tracing

### Requirement: Keep the active phase while blocked

For active runs the Factory SHALL derive blocked status from the presence of
outstanding blockers. `blocked` SHALL NOT be a phase. A repeated `--blocker`
SHALL set the current list of nonempty blockers. `--clear-blockers` SHALL
clear that list. The two operations SHALL be mutually exclusive. Reporting a
blocker or clearing blockers alone SHALL preserve the current phase and
attempt. Terminal runs SHALL remain terminal.

#### Scenario: Block and resume current work

- **WHEN** the Coordinator records one or more blockers during building or verifying
- **THEN** the phase is retained, the run stays active, and handoff, resume, tracing and derived next action consistently reflect the outstanding blockers
- **AND** clearing the blockers restores ordinary progress in that same phase without consuming a repair or invalidating evidence solely for the pause
- **AND** clearing blockers does not bypass repair limits, mismatches, unfinished check safeguards or verification

#### Scenario: Refuse contradictory inputs

- **WHEN** a caller supplies `--phase blocked` or combines `--blocker` with `--clear-blockers` in either order
- **THEN** the checkpoint is refused before mutation

#### Scenario: Preserve blocked safeguards

- **WHEN** blockers are present even with a passing Verifier and all required checks
- **THEN** completion refuses without clearing or replacing the outstanding blockers
- **AND** existing restrictions on default dispatch and ordinary checks while blocked still apply, with explicit investigation, recovery and cancellation available

#### Scenario: Automated failures

- **WHEN** the completion gate rejects evidence or a repair hits its limit
- **THEN** the Factory records the blocker and failure history without introducing a separate phase or losing the interrupted phase
- **AND** recovery instructions and the limits on repairs continue to apply

### Requirement: Use explicit commands for lifecycle decisions

The Coordinator SHALL be able to integrate, repair and cancel with separate
commands. Each SHALL operate under the existing checkout lock and Coordinator
identity rules, record meaningful history with optional `--reason`, derive
current guidance and retain the applicable tracing and evidence safeguards.
The Factory SHALL reject `checkpoint --phase` and `checkpoint --repair`
before mutation and SHALL offer no compatibility aliases.

#### Scenario: Integrate and verify the current implementation

- **WHEN** the Coordinator reviews and commits work in building and runs `integrate --report builder.md`
- **THEN** the Factory validates the candidate against the accepted inputs, adopts the clean committed checkout and records the supplied report as a Builder claim without requiring a role or phase
- **AND** the Coordinator can include the relevant native session observations or finished Builder capture while preserving producer and attempt validation
- **AND** the run enters verifying with superseded checks and approval invalidated and guidance to collect required evidence, all in one operation

#### Scenario: Verify a previously integrated candidate

- **WHEN** the reviewed clean candidate already exists at HEAD or the Builder's report was recorded separately
- **THEN** `integrate` can start verification without a new commit or duplicate report
- **AND** merely recording a Builder return, changing HEAD or recording progress never declares an implementation ready

#### Scenario: Integration cannot proceed

- **WHEN** the candidate is dirty, the accepted revision no longer matches, a required safeguard fails or supplied Builder evidence is invalid
- **THEN** integration cannot advance to verifying or silently replace the agreement, skip blockers or grant acceptance
- **AND** an invalid return cannot partially adopt a new candidate while failed sessions retain the existing accountability guarantees

#### Scenario: Repair the same assignment

- **WHEN** the Coordinator runs `repair` after verification or an eligible blocked result
- **THEN** the Factory returns to building, advances the current attempt once, consumes the existing repair budget and invalidates preceding evidence
- **AND** ineligible attempts are refused and exhausted limits retain the existing blocker and recovery guidance

#### Scenario: Cancel active work

- **WHEN** the Coordinator runs `cancel` during an active run, including while blocked
- **THEN** the run ends as cancelled without requiring successful verification or adopting unrelated changes and preserves its records for inspection
- **AND** unfinished checks still require explicit `cancel --ack-stopped` after confirming their processes and descendants have stopped

#### Scenario: Continue checkpointing progress

- **WHEN** the Coordinator checkpoints progress, changes blockers, updates the agreement or records a session or report
- **THEN** the existing operations and validation remain available without any generic phase setter
- **AND** only successful `complete` can grant completion after all required evidence passes

### Requirement: Pin the feature candidate only at integration

The Factory SHALL retain the starting commit for history. It SHALL have no
pinned candidate while building. Only a successful `integrate` SHALL pin
a clean reviewed feature commit and its verification inputs. A shared target
branch moving independently SHALL have no effect on that pin.

#### Scenario: Work freely during building

- **WHEN** the Coordinator edits ordinary files, creates commits, incorporates parallel work or updates ordinary configured guides during building
- **THEN** normal progress, Builder reporting, resume and development checks work without adopting the checkout, even with uncommitted work
- **AND** handoff and resume distinguish the observed checkout from a pinned candidate and do not treat ordinary development as a mismatch
- **AND** the helper still protects selected requirements, project identity, saved assignment, Factory revision, role selections and evidence integrity

#### Scenario: Integrate the reviewed checkout

- **WHEN** the Coordinator successfully integrates a clean committed checkout
- **THEN** the Factory pins that commit and snapshots ordinary committed document changes for verification
- **AND** a development check can count only if its clean before and after states, inputs, required checks, integrity and current attempt match the integrated result
- **AND** dirty checks, superseded evidence and stale reviews cannot count, and a failed integration leaves no pin

#### Scenario: Protect the reviewed result

- **WHEN** the feature checkout changes while verifying
- **THEN** the helper reports the difference and refuses to credit checks or complete against the changed state
- **AND** the Coordinator can restore the pinned state or explicitly return to building under the existing repair or new assignment rules, even if the checkout already changed
- **AND** returning to building releases the pin and invalidates previous verification without erasing history, and requires another integration

#### Scenario: Acknowledge an interrupted check

- **WHEN** the Coordinator confirms the worker and descendants have stopped and runs `checkpoint --ack-stopped` for unfinished checks
- **THEN** those checks are recorded as interrupted without replay, adopting changed files or changing the candidate
- **AND** recovery remains available even with checkout drift, unfinished checks still prevent overlapping work, and cancellation retains its explicit acknowledgement safeguard
