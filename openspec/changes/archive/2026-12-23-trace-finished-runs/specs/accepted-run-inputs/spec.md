## MODIFIED Requirements

### Requirement: Change a run through separate commands

The Coordinator SHALL use separate `integrate`, `repair`, `amend` and `cancel`
commands. Each SHALL enforce checkout locking and Coordinator identity,
record history and retain evidence safeguards. Any Builder capable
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
- **AND** the explanation does not affect acceptance or enter traces
- **AND** a running check still stops the command, and the Coordinator is responsible for any surviving worker

#### Scenario: Continue checkpointing progress

- **WHEN** a Coordinator performs a meaningful delivery action
- **THEN** the Factory saves history and the handoff without a public checkpoint, manual blocker, or standalone note operation
- **AND** only successful complete grants completion
