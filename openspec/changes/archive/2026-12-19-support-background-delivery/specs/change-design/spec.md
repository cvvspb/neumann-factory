## ADDED Requirements

### Requirement: Group related decisions before starting delivery

In interactive background delivery, Designer and Architect SHALL group
decisions by independently testable, landable outcome. The role SHALL
present a one-line recap identifying each ready batch, scope and local
target and wait for the user's explicit “go” for that batch. One go
SHALL authorise one handoff through local landing under the agreed
scope. Other discussion SHALL continue while the batch waits.

#### Scenario: Finish one change while beginning the next

- **WHEN** the user settles the export rows and columns, sees the recap
  and replies “go, now let's discuss the invoice editor”
- **THEN** the Designer keeps one draft through both decisions and hands
  off one accepted revision in its existing worktree
- **AND** it identifies the handoff briefly and continues discussing the
  editor without waiting for implementation, checks or landing

#### Scenario: Topic changes before go

- **WHEN** the user accepts the specs, pauses a draft, asks to hold it
  or changes topics without giving the batch a go
- **THEN** the role keeps the unresolved or held work available and launches
  no delivery for it, including when the conversation ends

#### Scenario: A revised scope needs a new recap

- **WHEN** the scope changes after the recap
- **THEN** the role refreshes the recap and waits for a go on the revised scope

#### Scenario: Two batches are ready

- **WHEN** the user says “go” without identifying which of two pending
  recaps they mean
- **THEN** the role clarifies the intended batch before launching it
- **AND** a repeated go for a batch already sent causes no second handoff

#### Scenario: Ordinary design

- **WHEN** the user accepts a design without requesting implementation
- **THEN** the Designer records acceptance as usual without launching a
  Coordinator or landing specs on the shared branch

### Requirement: Keep background deliveries separate and recoverable

The interactive role SHALL launch a fresh Coordinator through the host
with resolved settings and a self-contained brief for each independent
accepted batch. Each Coordinator SHALL own its worktree and delivery
through local landing and cleanup. The interactive role SHALL relay
decisions, blockers and outcomes in the original chat when available,
distinguishing launch, run progress, verification, landing and cleanup
using observed evidence.

#### Scenario: A second design is ready

- **WHEN** a second independent change is accepted while the first is active
- **THEN** it can proceed in another worktree with its own Coordinator
- **AND** a change requiring the first result waits for that dependency
  while the conversation continues

#### Scenario: Launch fails or is uncertain

- **WHEN** the host cannot launch a background Coordinator
- **THEN** the role identifies the limitation and supplies a usable opening
  for the selected runtime without claiming execution
- **AND** if a launch might have succeeded, the role reconciles the
  session, worktree and run before retrying or arranging takeover

#### Scenario: Delivery completes but landing is blocked

- **WHEN** verification passes but combining the change would break another
  accepted outcome
- **THEN** the Coordinator preserves the work and reports the decision,
  evidence, options and recommendation through the available channel
- **AND** the user sees which change is blocked and which others landed,
  including the integrated commits and any cleanup left

### Requirement: Protect accepted work from later discussion

The interactive role SHALL keep compatible additions for a follow-up. It
SHALL promptly direct a hold or invalidating correction to the current
Coordinator. Only the Coordinator SHALL change the handed-off worktree or
operate its run. A revised agreement SHALL follow the existing rules for a
new accepted revision, linked run and fresh evidence. A revised scope
requires its own recap and go.

#### Scenario: A later idea can wait

- **WHEN** a filename improvement is accepted during verification of the
  export contents and the current export can safely land alone
- **THEN** the improvement awaits its own recap and go, leaving the current
  agreement and verification intact

#### Scenario: A correction races with landing

- **WHEN** the user withdraws an agreed behaviour while the change is in flight
- **THEN** the interactive role requests a hold and checks acknowledgement
  and the target before claiming the landing has stopped
- **AND** the Coordinator pauses affected work if still possible or reports
  the actual landing so the correction can proceed as a new change
