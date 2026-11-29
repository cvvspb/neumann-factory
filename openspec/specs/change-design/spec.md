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
accepted change without design history. On direct entry in a Git project, the
Coordinator SHALL reuse a supplied dedicated feature worktree. Otherwise it SHALL
create one before startup from a recorded commit on the intended target
branch containing the accepted spec versions. It SHALL start the run there with the
accepted project revision and exact binding paths, preserving the primary
checkout's branch and local work.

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
  project revision and exact binding paths, preserving the primary checkout's
  branch and local work

#### Scenario: An alternative appears during delivery
- **WHEN** the accepted change explicitly requires a dashboard and the Coordinator discovers a cheaper CLI alternative while the dashboard remains feasible at modest cost
- **THEN** the Coordinator delivers the dashboard and raises the CLI alternative at handoff
- **AND** if the user delegated the choice of interface, the Coordinator may select the CLI within the accepted criteria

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
  accepted project revision and exact binding paths from the handoff

#### Scenario: A binding file changes between acceptance and takeover

- **WHEN** a selected binding file is missing or its contents differ from the
  accepted project revision
- **THEN** the Coordinator identifies the affected path and resolves the
  discrepancy with the user before starting the run
