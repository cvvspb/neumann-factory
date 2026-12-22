## REMOVED Requirements

### Requirement: Apply settings before a fresh session starts

**Reason**: A run no longer launches an Observer.

**Migration**: See "Apply role settings before opening a session".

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
- **AND** it retains unattended prompt handling with `--permission-prompts none` and the existing explicitly selected native tracing startup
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

- **WHEN** a Coordinator dispatches any Claude Code role without a selected native tracing plugin
- **THEN** Factory omits `--safe-mode` and adds no substitute that disables the runtime's usual customisations
- **AND** it leaves the runtime's own safe-mode choice intact, including an inherited `CLAUDE_CODE_SAFE_MODE`
- **AND** this applies with Factory tracing off, in metadata mode and when tracing preparation fails

### Requirement: Register each return with its worker

Factory SHALL assign each invocation its own `report.json` path under the
run's artifacts, as the sole stored report. It SHALL preserve the pinned
opening, raw output, observations and terminal outcome. Registration SHALL
hash the original report and bind it to the worker, run, assignment and
attempt. Reports SHALL remain claims, separate from captured checks.

#### Scenario: Write a report

- **WHEN** a Verifier writes its report
- **THEN** a JSON object with its verdict, omissions and findings is enough
- **AND** the Factory takes the candidate, inputs, check results and review identity from its own record of that review
- **AND** a Builder report can take any form

#### Scenario: Capture a successful dispatch

- **WHEN** the expected worker finishes successfully and leaves a report for its reserved invocation
- **THEN** Factory registers the bytes once at their assigned path without Coordinator transcription or file import
- **AND** registration checks the originating context, available producer identity and observations
- **AND** recording a Builder return does not integrate work

#### Scenario: Protect against stale and ambiguous returns

- **WHEN** launch or execution fails, the report is missing, a Verifier report is invalid, the return is ambiguous, or the invocation context is stale
- **THEN** available report bytes and diagnostics remain inspectable against the original invocation and Factory records the failure where ownership permits
- **AND** the result cannot grant approval or attach a report to another invocation
- **AND** stdout, a chat verdict and manually supplied bytes cannot substitute for the invocation's report file

#### Scenario: Review the integrated evidence

- **WHEN** Factory dispatches a delivery Verifier against an integrated candidate
- **THEN** its pinned opening identifies the applicable agreement with its amendments, configuration changes, candidate and latest required check executions, with their outcomes and output paths
- **AND** only a current Verifier verdict on the review context that the Factory saved at dispatch is eligible for approval

#### Scenario: Completion rechecks an in-place report

- **WHEN** a registered Verifier report has been changed or removed before completion
- **THEN** Factory refuses completion using that report and identifies the integrity failure
- **AND** Factory retains the recorded hash and available evidence without creating a backup copy, reconstructing the bytes or accepting a substitute report

#### Scenario: Reissue a malformed or missing report

- **WHEN** a worker's turn has ended in an identifiable, reusable conversation and its report was malformed or missing
- **THEN** a correction can continue the conversation with a new invocation and report path
- **AND** earlier report files and their failed outcomes are preserved

#### Scenario: Review work committed before the run started

- **WHEN** the feature branch had commits before `start` and Factory supplies `review.diff`
- **THEN** the diff covers every change since the branch left local `main`, up to the reviewed candidate
- **AND** it starts at the run's starting commit when the work is on `main` itself or shares no history with a local `main`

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
- **THEN** dispatch uses the current unambiguous thread and available turn for correlation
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

## ADDED Requirements

### Requirement: Apply role settings before opening a session

The Factory SHALL open fresh sessions in the selected runtime with the
requested model and effort. The settings SHALL be available before opening
a Designer or Coordinator chat. For manual launch, identify the role and
settings in the opening instructions. An automated Coordinator launch SHALL
apply the caller’s settings and carry the caller’s overrides into the run.

#### Scenario: Open a Coordinator after design acceptance

- **WHEN** the user opens a fresh Coordinator from an accepted design handoff with an explicit Coordinator selection
- **THEN** the choice is applied at peer-chat launch or provided to the user for manual selection before the chat starts

#### Scenario: The evaluation driver launches a Coordinator

- **WHEN** an evaluation driver supplies a Coordinator runtime, model and effort and explicit worker selections for an automated run
- **THEN** the driver opens the Coordinator in the requested runtime and applies the requested model and effort through its launch controls
- **AND** the Coordinator saves the caller's choices when starting the run and dispatch uses those saved choices for workers unless the Coordinator names others

#### Scenario: Start a Designer directly

- **WHEN** the operator opens a Designer directly with an explicit role selection
- **THEN** the launch uses that choice, with manual selection instructions where the chat requires them

#### Scenario: A Codex Coordinator launches the shipped Claude Verifier

- **WHEN** the Codex Coordinator dispatches a Verifier saved with Claude Code
- **THEN** Factory starts the installed Claude Code CLI with the Verifier's saved settings and pinned opening
- **AND** the invocation captures a worker conversation identity distinct from the Coordinator

#### Scenario: Dispatch a worker with the saved runtime

- **WHEN** dispatch selects a worker with Codex or Claude Code settings
- **THEN** the Factory starts the corresponding installed CLI with that worker's requested model and effort and a pinned opening for the exact invocation
- **AND** it preserves available identity and terminal outcome without holding the Coordinator write lock for the lifetime of the worker
- **AND** it registers a validated return under the checkout lock for the originating run and attempt

#### Scenario: Reject a launch that contradicts the saved role

- **WHEN** the selected CLI is unavailable or cannot apply a requested launch setting
- **THEN** Factory reports the launch failure with the role and requested selection and retains available diagnostics
- **AND** dispatch starts neither a native Codex subagent nor a substitute runtime or model
