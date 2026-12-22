# Change design

## Purpose

Define how the Designer uses interview skills, gathers project evidence and drafts a project-native change for user acceptance. Cover entry to a fresh Coordinator chat and OpenSpec use for substantive Factory changes.

## Requirements

### Requirement: Give each Designer interview instruction one owner

The Designer role SHALL identify the techniques it takes from each skill by
reference and state any Factory-specific exception where it applies. Interview
rounds belong to `grilling`. The choice between looking up a
fact directly and delegating it, early drafting, confirmed closure,
acceptance and handoff belong to the Designer role.

#### Scenario: The interview continues around an early draft

- **WHEN** the Designer and user have identified the problem and one concrete success example, and a secondary design choice remains open
- **THEN** the Designer drafts the smallest useful project-native change and uses it to continue the interview
- **AND** it seeks acceptance before handing the change to a Coordinator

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
The factory repository SHALL use a project-local OpenSpec installation for its own substantive changes. Consumer projects SHALL be able to choose their own specification process.

#### Scenario: A contributor picks up this change
- **WHEN** the Coordinator sets up the factory's documented development tooling
- **THEN** the local OpenSpec CLI recognises the active change and validates it in strict mode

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
revision, take over the same worktree, start the run there and own delivery
integration and cleanup. The Builder SHALL make the changes to the project.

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

### Requirement: Base design decisions on project evidence

The Designer SHALL look up project facts itself or ask a worker, as it judges
best. It SHALL base its claims on evidence the user can inspect and SHALL wait
for that evidence before it asks for a decision that depends on it.

#### Scenario: A finding changes the question

- **WHEN** the user assumes that two exports behave alike and the evidence shows that only one includes page two
- **THEN** the Designer shows the evidence for both and asks which behaviour the user intends

#### Scenario: A gap remains

- **WHEN** the evidence covers only one of the two exports
- **THEN** the Designer looks further or says what is unknown before it relies on a claim about both

### Requirement: Deliver an approved batch in the background

Designer and Architect SHALL show one line for each ready batch with its scope
and local target, and SHALL wait for the user's explicit go for that batch. One
go SHALL start one delivery through local landing. One fresh Coordinator SHALL
own the worktree and run of that delivery until cleanup. A hold SHALL stop it.
How to group decisions and when to report SHALL be the role's own judgement.

#### Scenario: Finish one change while beginning the next

- **WHEN** the user sees the line for the export batch and replies “go, now let's discuss the invoice editor”
- **THEN** one Coordinator receives the export batch with the user's go
- **AND** the conversation about the editor continues without waiting for it

#### Scenario: There is no go

- **WHEN** the user accepts specs, agrees with a detail, changes topic, changes the scope after the line was shown or says “go” without a clear batch
- **THEN** the role launches no delivery for that batch until the user gives a clear go for its current line

#### Scenario: A launch fails or is uncertain

- **WHEN** the host cannot open a Coordinator or the outcome of a launch is unknown
- **THEN** the role says so and gives the user the same brief to open by hand once it knows that no Coordinator started
- **AND** a second Coordinator never starts for the same batch while the first may be working

#### Scenario: The user stops a delivery

- **WHEN** the user holds a delivery or withdraws an agreed behaviour while it is in flight
- **THEN** the role passes it to the Coordinator at once, which pauses, checks for holds right before landing and reports what stopped
- **AND** the role looks at the target before it says that the landing stopped
- **AND** paused work waits for the user, and a landed change is corrected by a new change

#### Scenario: Landing would break another accepted outcome

- **WHEN** verification passes but combining the change would break another accepted outcome
- **THEN** the Coordinator preserves the work and brings the user the evidence, options and a recommendation
