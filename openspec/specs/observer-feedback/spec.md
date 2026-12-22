# observer-feedback Specification

## Purpose
Help users turn friction they encounter with any Factory role into a
reviewable Factory improvement without interrupting their current work.

## Requirements

### Requirement: Observe interactions within one project

The Factory SHALL support enabling and disabling feedback per local project.
While enabled, it SHALL cover user interactions with any Factory role across
that project's chats and linked worktrees, including conversations without
a run. It SHALL keep observation history, decisions and suggestions local
to that project.

#### Scenario: Explore without starting delivery

- **WHEN** the user enables feedback and works with Explorer and Architect in a project without a delivery run
- **THEN** both conversations contribute to the same review history without requiring a project attachment, a spec or a run
- **AND** neither role needs to write a report or maintain a conversation log

#### Scenario: Two projects use the same Factory

- **GIVEN** project A has pending feedback
- **WHEN** the user interacts with a Factory agent in project B, even with the same configured project ID
- **THEN** project B neither supplies evidence to A nor sees, consumes or approves A's suggestions

#### Scenario: No observation requested

- **WHEN** feedback is disabled or the session cannot be identified as a user interaction with a Factory role in the enabled project
- **THEN** the Factory collects no interaction records for that session, launches no feedback review and displays no suggestions there

### Requirement: Review new work occasionally

The Factory SHALL trigger a fresh, independent Observer after a batch of
user interactions, a confirmed delivery landing, a recorded cancellation
or stall, or a reported session end with unreviewed activity. It SHALL
coalesce overlapping triggers and keep the foreground conversation and
delivery independent of review availability and outcome.

#### Scenario: A conversation continues without a landing

- **WHEN** the interaction threshold is reached across chats
- **THEN** a review can start while the user keeps working
- **AND** tool calls, automated workers and the review's own activity neither count as user interactions nor trigger recursive reviews

#### Scenario: The user leaves a short conversation

- **WHEN** a supported host reports session end below the threshold
- **THEN** the remaining interactions are due for review even if that chat never reopens
- **AND** if launch must wait, the next eligible interaction in the same project can start the review

#### Scenario: Completion precedes landing

- **WHEN** verification completes but landing is pending or blocked
- **THEN** the Factory does not record a landing trigger
- **AND** after the Coordinator confirms landing, review can use the saved outcome even after feature worktree cleanup

#### Scenario: Delivery stalls as a review finishes

- **WHEN** a stall or cancellation arrives during a review and the host repeats the notification
- **THEN** the new outcome remains available for review once, including if the first review did not cover it
- **AND** an interrupted review cannot mark unseen work as reviewed or block ordinary delivery

### Requirement: Investigate from bounded evidence

Each Observer SHALL start without inherited chat history. It SHALL use a
compact index and selected original evidence to assess Factory behaviour,
distinguish observations from hypotheses and return only advisory findings.
It SHALL preserve code, instructions, run state, evidence, acceptance,
verdicts and repair budgets.

#### Scenario: Repeated steering reveals a possible improvement

- **WHEN** the user asks for the missing entry point in two walkthroughs
- **THEN** the Observer can inspect the relevant exchanges and role instructions without loading entire transcripts
- **AND** a proposal identifies the evidence, uncertainty, a bounded Factory change, what to preserve and how to check its effect

#### Scenario: No actionable finding

- **WHEN** the evidence shows ordinary clarification, is unavailable or cannot support a Factory improvement
- **THEN** the Observer can finish with no suggestion and records any material evidence gap
- **AND** an existing Coordinator request for diagnosis still returns advice through the normal run procedure

### Requirement: Offer one suggestion at the next interaction

The Factory SHALL offer at most one ready suggestion at the next user
interaction with any Factory role in the originating project. The notice
SHALL identify the proposal, reason, scope, intended benefit, local Factory
target and reply options. It SHALL leave the user's request intact and keep
the investigation out of the working agent's context.

#### Scenario: Switch roles and worktrees

- **GIVEN** an Explorer chat closes and the Observer prepares OBS-12
- **WHEN** the user next asks Designer a question in a linked worktree
- **THEN** the user sees OBS-12 alongside the normal exchange without starting an extra turn
- **AND** ignoring it leaves the question answerable and causes no automatic repeat or implementation

#### Scenario: Two chats check the inbox together

- **WHEN** two eligible interactions compete for a pending suggestion
- **THEN** only one receives that suggestion and any remaining proposals wait for another interaction
- **AND** a known failure to present a notice leaves it available for a later interaction

### Requirement: Act only on an explicit decision

The Factory SHALL accept `go ID`, `defer ID` and `dismiss ID` for a
presented proposal in the same project. Only an explicit user go for the
current scope SHALL authorise one separate background handoff through local
Factory landing. The current role SHALL continue its own task within its
existing authority.

#### Scenario: Approve while continuing design

- **WHEN** the user says “Go OBS-12. Should the CSV include hidden columns?”
- **THEN** a fresh Coordinator receives the approved Factory scope and the user can continue discussing columns in the same turn
- **AND** the Coordinator follows normal Factory OpenSpec, verification and landing rules in a dedicated worktree without changing the originating delivery or its project pin

#### Scenario: A reply cannot authorise delivery

- **WHEN** the user gives a bare go for another batch, quotes an example, names an unknown ID or replies to a superseded scope
- **THEN** no Observer handoff starts and a changed proposal needs a fresh notice and explicit go

#### Scenario: Defer or dismiss

- **WHEN** the user defers a suggestion
- **THEN** it stays available by ID without automatic reminders
- **AND** dismissal closes it and later reviews suppress equivalent suggestions

#### Scenario: A launch cannot be confirmed

- **WHEN** a repeated go arrives after an attempted handoff
- **THEN** the Factory reconciles the original attempt before any retry and prevents a second owner
- **AND** if background launch is unavailable, the user receives the limitation and a manual handoff without a claim of successful delivery

### Requirement: Check whether a Factory change helped

The Factory SHALL retain the expected effect and observed delivery outcome
with the project-local proposal. A later review SHALL assess comparable
evidence from the originating project using a Factory version that includes
the change. It SHALL distinguish an observed improvement, recurrence and
insufficient evidence.

#### Scenario: The project still uses the old version

- **WHEN** the change lands on Factory main but the next walkthrough uses an earlier pinned revision
- **THEN** its outcome cannot establish success or failure of the improvement
- **AND** a later walkthrough using the fix can be checked for a working entry-point link and a repeated request for directions without automatically changing policy or starting another delivery

#### Scenario: The Coordinator reports a landing

- **WHEN** the Coordinator that owns a handoff reports its landing with a commit
- **THEN** the Factory saves the commit and whether local `main` contains it, without judging checks, patches or run phase
- **AND** the suggestion counts as landed only if `main` contains the commit, and the Coordinator can report again later

### Requirement: Disclose the Factory review in an actionable suggestion

An actionable Observer notice SHALL use the Factory's Verifier selection.
When Claude Code is selected, the notice SHALL explain that a go authorises
sending the Factory change's specs, relevant source, diff and check evidence
to Anthropic via Claude Code for review and necessary rechecks. The handoff
SHALL carry only the decision for the disclosed scope and the project-neutral
Factory change.

#### Scenario: Approve while continuing another project

- **GIVEN** the originating project uses Codex and the Factory uses Claude Code for verification
- **WHEN** the user sees the disclosure and replies “Go OBS-12. Which customers were in the export?”
- **THEN** the Coordinator receives approval for the specified Factory review alone
- **AND** the question, consumer conversation and consumer evidence stay out of the handoff and review

#### Scenario: An earlier notice omitted the Claude disclosure

- **WHEN** the user replies to a suggestion that did not disclose the now selected Claude review
- **THEN** the earlier reply supplies no authorisation to share data with Anthropic
- **AND** the Factory presents the revised scope for a fresh decision before that review
