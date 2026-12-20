# Change design

## Purpose

Define how the Designer uses interview skills, gathers project evidence and drafts a project-native change for user acceptance. Cover entry to a fresh Coordinator chat and OpenSpec use for substantive Factory changes.

## Requirements

### Requirement: Give each Designer interview instruction one owner

The Designer role SHALL identify the techniques it takes from each skill by
reference and state any Factory-specific exception where it applies. Interview
rounds belong to `grilling`. Lookup routing, early drafting, confirmed closure,
acceptance and handoff belong to the Designer role.

#### Scenario: The interview continues around an early draft

- **WHEN** the Designer and user have identified the problem and one concrete success example, and a secondary design choice remains open
- **THEN** the Designer drafts the smallest useful project-native change and uses it to continue the interview
- **AND** it seeks acceptance before handing the change to a Coordinator

### Requirement: Route project lookups during a Designer interview

The Designer SHALL inspect a source directly when it can identify the source
and the observation that would settle the question. A quick search to locate
that source is sufficient. When the answer requires discovering which paths
govern the behaviour, tracing across them or reconciling conflicting evidence,
the Designer SHALL delegate the investigation if the host supports it. The
Designer MAY switch approaches as it learns more.

#### Scenario: A known handoff settles the question

- **WHEN** the user wants to identify a failed check and the run's handoff names it
- **THEN** the Designer reads the handoff directly and shows the user the failed check
- **AND** closes the interview when the user confirms that this answers the question

#### Scenario: The first read reveals a second export path

- **WHEN** the Designer reads the table export and discovers that a background export handles pagination separately
- **THEN** it can switch to delegated research to establish how both paths handle page two
- **AND** it continues with any independent interview questions while that research runs and waits for the evidence before asking the user to decide the pagination behaviour

#### Scenario: The host has no research worker

- **WHEN** a question calls for delegation and the host cannot start a worker
- **THEN** the Designer investigates directly and identifies any gap that still affects the decision

### Requirement: Return research that informs a design decision

The Designer SHALL brief the worker on the factual question, the design
decision it informs and the interview context needed to investigate it. It
SHALL ask for findings with inspectable references, evidence that challenges
the premise, and gaps or ambiguities that could change the decision. The
Designer owns follow-up and the conversation with the user.

#### Scenario: A research finding changes the question

- **WHEN** the user assumes both exports behave alike and the worker finds that only one includes page two
- **THEN** the worker identifies the evidence for each path and flags the discrepancy
- **AND** the Designer uses it to ask which behaviour the user intends for the two exports

#### Scenario: The first answer covers only one path

- **WHEN** the worker reports evidence for the table export and flags the background export as unexamined
- **THEN** the Designer follows up with the same worker where available, commissions a further lookup or inspects the decisive source directly before relying on a claim about both paths

### Requirement: Code-informed design before implementation
The factory SHALL provide a Designer role as the default entry for a vague idea. The Designer SHALL investigate facts available in the project, treat the proposed solution as a hypothesis and ask the user about consequential choices. Once the problem and one concrete success example are clear, it SHALL draft the smallest useful change in the project's normal requirements location and refine it with the user.

#### Scenario: An idea for an OpenSpec project
- **WHEN** a user proposes a dashboard and the checkout already offers run diagnostics
- **THEN** the Designer inspects those diagnostics and asks what the user still cannot determine
- **AND** once the user supplies a concrete failure case, the Designer drafts or refines the relevant OpenSpec change and uses the draft for the next design discussion

#### Scenario: A project with no spec convention
- **WHEN** a user agrees a problem and success example in a plain Git project
- **THEN** the Designer records the outcome, acceptance examples, scope boundaries and consequential decisions in a project Markdown document outside `.agent/`
- **AND** the project can proceed through implementation and verification with OpenSpec absent

### Requirement: Independent Coordinator entry
The Factory SHALL support fresh Coordinator entry from a self-contained
accepted change without design history. The Coordinator SHALL reuse a
supplied dedicated feature worktree or create one from a recorded suitable
target-branch commit containing the accepted spec versions when applicable.
The Coordinator SHALL start the run there with a saved assignment that
captures the accepted agreement, preserving the primary checkout's branch
and local work.

#### Scenario: The user asks the Designer to start implementation in a new chat
- **WHEN** the user accepts a change and requests implementation in a new Coordinator chat
- **THEN** on a host supporting peer-chat creation, the Designer opens that chat for the existing feature worktree with the bounded outcome, accepted project revision and binding paths
- **AND** the user follows execution directly with the Coordinator, which owns the run even after the Designer chat closes

#### Scenario: The user already has a spec

- **WHEN** a user brings an actionable, accepted change and its dedicated
  feature worktree directly to a fresh Coordinator
- **THEN** the Coordinator verifies the accepted inputs and starts the run in
  that checkout without a Designer session or interview transcript

#### Scenario: The user brings an accepted spec on the target branch

- **WHEN** a user brings an actionable, accepted change directly to a fresh
  Coordinator without a dedicated feature worktree
- **THEN** the Coordinator records a committed revision of the intended target
  branch containing the accepted spec versions, and creates a dedicated
  feature worktree at that base before starting the run
- **AND** the Coordinator starts the run in that checkout with the accepted
  spec paths and revision recorded in the original assignment, preserving the
  primary checkout's branch and local work

#### Scenario: An alternative appears during delivery
- **WHEN** the accepted change explicitly requires a dashboard and the Coordinator discovers a cheaper CLI alternative while the dashboard remains feasible at modest cost
- **THEN** the Coordinator delivers the dashboard and raises the CLI alternative at handoff
- **AND** if the user delegated the choice of interface, the Coordinator may select the CLI within the accepted criteria

#### Scenario: The user brings a self-contained assignment

- **WHEN** a user brings an actionable accepted assignment without separate project spec files
- **THEN** the Coordinator can start in a suitable dedicated checkout using that assignment as the original agreement

### Requirement: Factory development uses OpenSpec
The factory repository SHALL use a project-local OpenSpec installation for its own substantive changes starting with this change. Consumer projects SHALL be able to choose their own specification process.

#### Scenario: A contributor picks up this change
- **WHEN** the Coordinator sets up the factory's documented development tooling
- **THEN** the local OpenSpec CLI recognises this change and validates it in strict mode, and the historical v0.2 plan remains available

### Requirement: Draft specs in a dedicated worktree

For a Git target project, the Designer SHALL use a dedicated feature worktree
for spec writes by default. Before the first spec write, it SHALL create that
worktree from a recorded commit on the intended target branch or use the
worktree already dedicated to the design. When pausing a draft, the Designer
SHALL leave it available at its path. Before acceptance, the Designer SHALL
commit a draft checkpoint only when the user asks.

#### Scenario: First spec write while the primary checkout has other work

- **WHEN** the problem and a success example are clear and the Designer is
  ready to write specs
- **THEN** the Designer drafts in a feature worktree based on the intended
  target branch and leaves the primary checkout's work as it was

#### Scenario: The user postpones delivery

- **WHEN** the user asks to return to the draft later
- **THEN** the Designer reports the worktree and branch and leaves the draft
  available there
- **AND** if the user requested a Git checkpoint, the Designer commits the
  requested draft files and reports the commit

### Requirement: Record acceptance on the feature branch

At acceptance, the Designer SHALL commit the agreed spec files in the feature
worktree or identify a commit on that branch that already contains their
accepted versions. A spec-only merge to the shared target branch SHALL require
an explicit request from the user. The Designer SHALL use the project's
validation and shared-branch update safeguards for that merge.

#### Scenario: The user accepts the specs for delivery

- **WHEN** the user accepts newly written or edited specs and asks to start
  delivery
- **THEN** the Designer commits the agreed files on the feature branch, keeping
  unrelated changes out of the commit
- **AND** the shared target branch stays at its existing revision

#### Scenario: The user explicitly asks to merge the accepted specs

- **WHEN** the user asks the Designer to merge the accepted specs to the shared
  target branch ahead of delivery
- **THEN** the Designer validates and merges the spec-only change using the
  shared-branch update safeguards
- **AND** the Designer reports the landing revision and keeps the worktree
  available for the Coordinator

### Requirement: Take over the same worktree with the accepted inputs

The Designer SHALL hand off the existing worktree, target branch, feature
branch, base commit, bounded outcome, accepted project revision and exact
binding paths. The Coordinator SHALL verify the accepted contents against that
revision, take over edits in the same worktree, start the run there and own
delivery integration and cleanup.

#### Scenario: The Coordinator receives the Designer's worktree

- **WHEN** the user asks the Coordinator to take over an accepted design
- **THEN** the Coordinator starts the run in the Designer's worktree using the
  original assignment identifying the agreed project revision and paths from
  the handoff

#### Scenario: A binding file changes between acceptance and takeover

- **WHEN** a selected binding file is missing or its contents differ from the
  accepted project revision
- **THEN** the Coordinator identifies the affected path and resolves the
  discrepancy with the user before starting the run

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
new original assignment, linked run and fresh evidence. A revised scope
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

### Requirement: Disclose Claude verification before delivery approval

When a background batch uses Claude Code for verification, the Factory
SHALL include Anthropic, the review material and necessary rechecks in the
initial recap. Only an explicit go for the disclosed batch SHALL carry
that scope to the Coordinator. The Coordinator SHALL respect host approval
requirements and obtain a new decision before expanding the scope or
changing the destination.

#### Scenario: Approve one delivery and its repairs

- **WHEN** Designer or Architect offers a batch with Claude Code as Verifier
- **THEN** the one-line recap explains that a go covers sending the change's specs, relevant source, diff and check evidence to Anthropic via Claude Code for review and necessary rechecks
- **AND** after an explicit go, the Coordinator receives the decision and can request a recheck within that scope without a routine second question

#### Scenario: Avoid unintended approval

- **WHEN** a user agrees with a design detail, defers a suggestion or approves another batch
- **THEN** that action grants no permission to send this batch to Anthropic
- **AND** a batch that uses a Codex Verifier requests no Claude review permission

#### Scenario: The actual review differs from the recap

- **WHEN** the recipient changes or the Verifier needs material beyond the disclosed scope
- **THEN** the Coordinator explains the difference and waits for an explicit decision before sending that material
- **AND** if the host independently blocks an otherwise approved review, the Coordinator reports the reason and honours the block
