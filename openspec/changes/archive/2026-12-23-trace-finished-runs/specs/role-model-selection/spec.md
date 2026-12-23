## MODIFIED Requirements

### Requirement: Delegate tool permissions to the runtime

The Factory SHALL leave tool availability, permission modes and sandbox policy
to the runtime for every role. It SHALL preserve role instructions and
coordination duties, apply the selected model and effort, and enforce the
existing evidence and session checks. It SHALL introduce no permission
settings, caller overrides or automatic approval bypasses.

#### Scenario: Dispatch any delivery role

- **WHEN** the Factory dispatches an implicit or explicit Claude Code role
- **THEN** it supplies no Factory tool lists, permission mode, role-specific MCP or browser restrictions, or permission bypass
- **AND** it retains unattended prompt handling with `--permission-prompts none`
- **AND** the CLI continues to reject `launch`, `--tools` and `--allowed-tools` before side effects

#### Scenario: Investigate with available tools

- **WHEN** a Verifier investigates the candidate
- **THEN** it may use available tools for independent diagnostics while its instructions require preserving the candidate, acceptance criteria, shared run state and evidence
- **AND** the existing review context remains available to the Verifier
- **AND** diagnostics do not replace captured checks or grant permission to repair the candidate

#### Scenario: A runtime refuses access

- **WHEN** a required action or source is unavailable
- **THEN** role guidance requires the agent to report the limitation and continue independent work without silently escalating access
- **AND** missing mandatory evidence prevents a passing verification

#### Scenario: Use a native host

- **WHEN** an operator opens a Factory role directly, including Explorer or Architect
- **THEN** instructions describe its duties and leave technical access decisions to the host without claiming Factory enforcement
- **AND** controlled evaluation retains its independent isolation requirements

#### Scenario: Ordinary Claude Code startup

- **WHEN** a Coordinator dispatches any Claude Code role
- **THEN** Factory omits `--safe-mode` and adds no substitute that disables the runtime's usual customisations
- **AND** it leaves the runtime's own safe-mode choice intact, including an inherited `CLAUDE_CODE_SAFE_MODE`

### Requirement: Continue a Verifier conversation within one run

Factory SHALL start delivery verification separately from the Builder and
normally continue the Verifier conversation within the run when the requested
settings are the same. It SHALL distinguish conversation identity from each review and
require a new verdict for the current context. Reuse SHALL add no public CLI
options or configuration settings. A newer pending Verifier invocation for
the current integration SHALL make the earlier pass ineligible.

#### Scenario: Follow up on a repair

- **WHEN** the Coordinator integrates a repair after a failed verdict and obtains the required checks
- **THEN** a resumable Verifier continues the same run's conversation with the current candidate, requirements and evidence
- **AND** the Verifier reviews prior findings, the repair and relevant regressions against the accepted requirements and writes a new verdict
- **AND** a previous failing verdict alone does not disqualify a later valid review by that Verifier

#### Scenario: Bind each review to its own evidence

- **WHEN** a Verifier writes a report in a reused conversation
- **THEN** the new review is attributed to the current run, assignment, attempt, integration, candidate, accepted inputs and required check results
- **AND** Factory leaves older report files in place and keeps their recorded hashes and captures separately identifiable
- **AND** stale, mismatched or ambiguous returns cannot replace the current decision or authorize completion

#### Scenario: Handle an unavailable or unreliable conversation

- **WHEN** no usable conversation can be resumed, its context is exhausted or unreliable, or the Coordinator requests a fresh reviewer
- **THEN** Factory uses the requested settings and the latest accepted inputs, outstanding findings and evidence for the fresh review
- **AND** a fresh Verifier receives the initial review opening, including when a resume refusal triggered the fresh launch
- **AND** automatic fallback after a resume refusal requires a definite pre-start refusal for the addressed conversation
- **AND** a previous turn that may still be running prevents a new one, and failure evidence stays on record

#### Scenario: Request another review of an unchanged candidate

- **GIVEN** an eligible pass for the current candidate and captured checks
- **WHEN** the Coordinator starts a newer review against those same inputs
- **THEN** completion cannot use the earlier pass while the newer review is pending
- **AND** an invalid or lost return cannot restore that earlier approval
- **AND** completion requires an eligible pass for the current review

#### Scenario: Take over with a newer review still pending

- **GIVEN** an earlier pass is ineligible because a newer review is pending for the same candidate and check executions
- **WHEN** a different Coordinator runs `resume --takeover` for the active run
- **THEN** takeover changes the Coordinator identity and leaves the newer invocation pending until its outcome is recorded
- **AND** the newer review registers when its worker returns, or with the next command if its launcher could not record it
- **AND** completion still refuses to use the earlier pass

#### Scenario: Keep separate runs and roles independent

- **WHEN** another checkout or run starts verification or a worker of another role returns
- **THEN** Factory never continues another run's or role's session as the Verifier
- **AND** reuse cannot bypass mandatory evidence, revive expired approval or grant the Builder authority to review its own work

### Requirement: Load only the Factory package from the Factory folder

The Factory command, the trace command and the landing tool SHALL load
the `neumann_factory` package from the checkout that contains them. They SHALL
NOT load any other module from that checkout, so that no stray file there runs
before the Factory checks its own files.

#### Scenario: A stray file has the name of a standard-library module

- **WHEN** the Factory folder or `tools/` holds a file such as `hashlib.py` or `argparse.py` and one of these commands runs
- **THEN** the command uses the standard library's module and the stray file does not run
- **AND** the same holds under `python -I`

#### Scenario: Python does not search the script's folder

- **WHEN** the command runs under `python -I` or with `PYTHONSAFEPATH` set
- **THEN** it still loads the package beside it

#### Scenario: Another Factory package is on the search path

- **WHEN** `PYTHONPATH` names a folder with a different `neumann_factory` package
- **THEN** the command loads the package beside it

#### Scenario: A planted module stands beside a module of the package

- **WHEN** the package folder holds a folder or compiled module with the name of one of its own modules, such as `role/` beside `role.py`
- **THEN** every command refuses and names it before any of its code runs

### Requirement: Launch a worker role

`dispatch` SHALL launch only Builder and Verifier.
It SHALL accept a role, a brief and the settings of this turn. It SHALL supply
the pinned role instructions, agreement with its amendments, current assignment
and applicable review and check references. It SHALL record the available
Coordinator context and keep invocation and conversation identities distinct.
Each conversation SHALL have at most one unresolved turn.

#### Scenario: Select a default or explicit role

- **WHEN** the Coordinator omits the role during building or verifying
- **THEN** Factory selects Builder or Verifier respectively
- **AND** an explicit Builder or Verifier role requests a fresh conversation

#### Scenario: Request a review while a check fails

- **WHEN** the Coordinator dispatches a Verifier during verification with a failed or missing required check
- **THEN** the Verifier starts and its opening shows the latest result of each required check
- **AND** no verdict permits completion until every required check passes and a current review covers those results

#### Scenario: Refuse conflicting launch inputs

- **WHEN** a caller requests a non-worker role or names an invalid model or effort
- **THEN** the CLI refuses before launching, creating a capture or mutating state

#### Scenario: Use the current dispatch context

- **WHEN** a different Coordinator thread dispatches a worker after resumption
- **THEN** dispatch records the current unambiguous thread as the one that launched the worker
- **AND** a missing thread neither blocks a valid launch nor causes an earlier thread to be attributed to it

#### Scenario: Continue an identifiable conversation

- **WHEN** Factory considers continuing a worker conversation
- **THEN** it continues only if the session identity is known and the latest invocation used the same requested settings and has a trustworthy, recorded terminal outcome suitable for continuation

#### Scenario: A conversation has an outstanding or lost turn

- **WHEN** the latest invocation of a conversation is still running or was lost
- **THEN** Factory sends no other turn to that conversation and selects no older invocation as the continuation point
- **AND** a dispatch after a lost turn starts a fresh conversation

#### Scenario: A resumed conversation is definitely unavailable

- **WHEN** the CLI definitively refuses the addressed conversation before starting the requested turn
- **THEN** Factory retains the refusal under the original invocation and starts fresh with the same requested settings, a distinct invocation ID, a rebuilt opening and a new report path
