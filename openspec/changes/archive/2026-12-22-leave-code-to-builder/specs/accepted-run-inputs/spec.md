## ADDED Requirements

### Requirement: Leave project changes to the Builder

The Coordinator SHALL NOT edit the project's files during a run. The Builder
SHALL make every change to code, tests, guides and configuration, including
repairs. The Coordinator SHALL write assignments, briefs, amendments and
delivery checklists, review the Builder's work and commit it. The Factory SHALL
report changes that no Builder report covers and SHALL NOT refuse them.

#### Scenario: One runtime for every role

- **WHEN** the user asks for the same runtime or model in every role, or asks one agent to run the whole process
- **THEN** the Coordinator still dispatches a separate Builder and a separate Verifier with those settings

#### Scenario: Review finds a problem

- **WHEN** the Coordinator's review, a check or the Verifier finds a problem in the project's files
- **THEN** the Coordinator gives the findings to the Builder in a brief, after `repair` if the candidate is pinned
- **AND** the Coordinator makes no fix itself, however small

#### Scenario: No Builder can run

- **WHEN** the selected Builder runtime cannot start or finish the work
- **THEN** the Coordinator tells the user what failed and what it recommends, and does not write the change itself

#### Scenario: Integrate changes without a Builder report

- **WHEN** `integrate` pins a commit that differs from the previously integrated commit, or from the starting commit at the first integration, and no Builder report was registered since then
- **THEN** integration goes ahead and records that no Builder report covers the changes between the two commits
- **AND** the results of `integrate`, `resume` and `complete` list it under `unreported_changes`, and the handoff shows it
- **AND** the entry stays for the rest of the run, including after a repair, an amendment and a later Builder report

#### Scenario: Integrate changes with a Builder report

- **WHEN** a Builder report was registered since the previous integration, or since the start at the first integration
- **THEN** integration adds no entry
- **AND** integrating the same commit again or retrying checks on the pin adds none either

## MODIFIED Requirements

### Requirement: Pin the feature candidate only at integration

The Factory SHALL retain the starting commit for history. It SHALL have no
pinned candidate while building. Only a successful `integrate` SHALL pin
a clean reviewed feature commit and its verification inputs. A shared target
branch moving independently SHALL have no effect on that pin.

#### Scenario: Work freely during building

- **WHEN** the Builder edits ordinary files or configured guides, or the Coordinator commits its work or incorporates parallel work, during building
- **THEN** normal progress, Builder reporting, resume and external development diagnostics work without adopting the checkout, even with uncommitted work
- **AND** handoff and resume distinguish the observed checkout from a pinned candidate and do not treat ordinary development as a mismatch
- **AND** the helper still protects the saved agreement, project identity, role selections and evidence integrity

#### Scenario: Integrate the reviewed checkout

- **WHEN** the Coordinator successfully integrates a clean committed checkout
- **THEN** the Factory pins that commit and snapshots the committed guides and project configuration for verification
- **AND** only Factory checks captured during verification with matching clean before and after states, inputs, required checks, output integrity and attempt can qualify
- **AND** dirty checks, superseded evidence and stale reviews cannot count, and a failed integration leaves no pin

#### Scenario: Protect the reviewed result

- **WHEN** the feature checkout changes while verifying
- **THEN** the helper reports the difference and refuses to credit checks or complete against the changed state
- **AND** the Coordinator can restore the pinned state or explicitly return to building under the existing repair or new assignment rules, even if the checkout already changed
- **AND** returning to building releases the pin and invalidates previous verification without erasing history, and requires another integration

#### Scenario: Acknowledge an interrupted check

- **WHEN** a previous integration left a check without a final outcome
- **THEN** ordinary `resume` reports it, its process group and whether it still runs, without changing run state or replaying anything
- **AND** while it runs, integration, repair, amendment, dispatch, cancellation and completion refuse and name its process group
- **AND** once it has stopped, the next of these commands records it as interrupted without a confirmation from the Coordinator
- **AND** a retry preserves valid passes and respects the checkout lock and the existing pin
- **AND** an interrupted check never counts and two verifications never overlap

### Requirement: Change a run through separate commands

The Coordinator SHALL use separate `integrate`, `repair`, `amend` and `cancel`
commands. Each SHALL enforce checkout locking and Coordinator identity,
record history and retain tracing and evidence safeguards. Any Builder capable
of changing the candidate SHALL stop before initial integration. Only `cancel`
SHALL accept a positional explanation.

#### Scenario: Integrate and verify the current implementation

- **WHEN** the Coordinator runs `integrate` on reviewed, committed work with no running Builder
- **THEN** Factory pins the clean candidate, enters verifying and executes the required checks
- **AND** the result identifies the candidate and check outcomes without committing files or automatically dispatching a Verifier
- **AND** a missing Builder report is shown and does not stop integration

#### Scenario: Integrate after a failed Builder handoff

- **GIVEN** the Builder has stopped without a usable report
- **WHEN** the Coordinator reviews and commits the candidate and runs `integrate`
- **THEN** the failed or missing Builder report does not prevent initial integration
- **AND** the integration and handoff preserve the failure and its invocation reference
- **AND** required checks and a fresh qualified Verifier report still govern completion

#### Scenario: Verify a previously integrated candidate

- **WHEN** the Coordinator retries integration on the current clean verification pin
- **THEN** Factory retries only outstanding required checks without requiring a new Builder invocation, commit or report

#### Scenario: Integration cannot proceed

- **WHEN** a Builder is still running, the candidate is dirty, the saved agreement is altered or another required safeguard fails
- **THEN** initial integration leaves the candidate unpinned, executes no required checks and identifies the blocker

#### Scenario: Repair the same assignment

- **WHEN** the Coordinator runs `repair` in an active run with no running check
- **THEN** the next attempt uses one repair and returns to building with the existing execution instructions, releasing the pin and invalidating previous verification
- **AND** no earlier verification or failure is needed

#### Scenario: Repair despite drift

- **WHEN** the candidate moved, a guide or check directory is missing or check output was altered, and the Coordinator runs `repair` or dispatches a Builder
- **THEN** the command goes ahead and shows each problem, and the Builder's opening lists the ones that remain
- **AND** an altered agreement, a changed project identity or uncommitted Factory files still stop it
- **AND** integration, a Verifier review and completion still need the drift resolved

#### Scenario: Revise a Builder assignment

- **WHEN** the Coordinator supplies `repair FILE`
- **THEN** the Factory starts the new assignment in building, preserves earlier records, releases the pin and uses one repair of the run
- **AND** the brief supplements the original agreement, may repeat an earlier brief and cannot reset the count

#### Scenario: Cancel active work

- **WHEN** the Coordinator runs `cancel [REASON]` on an active run including during recovery
- **THEN** the run ends as cancelled without requiring a passing result, replaying a command or adopting current files
- **AND** local history records the supplied explanation or a generated cancellation message when omitted
- **AND** the explanation does not affect acceptance or enter tracing payloads
- **AND** a running check still stops the command, and the Coordinator is responsible for any surviving worker

#### Scenario: Continue checkpointing progress

- **WHEN** a Coordinator performs a meaningful delivery action
- **THEN** the Factory saves history, applicable tracing and the handoff without a public checkpoint, manual blocker, or standalone note operation
- **AND** only successful complete grants completion
