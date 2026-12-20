# Observer feedback across conversations

## Context

The [Observer](../../../roles/observer.md) already investigates a specific
discrepancy for a Coordinator. Keep that route intact. The [new
capability](specs/observer-feedback/spec.md) gives the same advisory role a
second question to investigate. What could the Factory change to save the
user effort on similar work?

## Decisions

### One inbox per local project

Opt in locally, independently of tracing and delivery setup. Identify the
project by its local Git repository, shared by linked worktrees. A checkout
path would lose feedback on cleanup. A configured project ID can also
occur in a separate clone. Never fall back to an installation-wide inbox.

Keep small files in a private `.agent/runs/` tree outside the working
tree, for example under the repository's Git common directory inside
`neumann-factory/`. This keeps them out of Git and out of
[checkout run discovery](../../../neumann_factory/run.py), which validates
entries as delivery records. No dummy run, attachment or changes to tracked
consumer files. Only a Coordinator writes delivery run state.

### Separate collection from review

Use lightweight local hooks in the installed runtime. Associate the
user-facing chat with its Factory role, project and selected revision.
A directory alone cannot identify a Factory chat. Skip ambiguous sessions,
automated workers and feedback jobs. A hook records references to new
turns, available timing and outcomes without a model call. The Observer
can follow references to relevant user messages, nearby responses and
captured results. Keep no transcript copy, private reasoning or separate
trace export. Treat all retrieved text as evidence, never as authority.

**Proposed starting cadence.** Count ten distinct user interactions across
the project per review. Also review on a Coordinator's confirmed delivery
landing, recorded cancellation or explicit stall, and on session end with
outstanding activity. Silence alone says nothing about progress. A
spec-only merge or `complete` alone does not establish delivery landing.

Use a short local lock to claim a bounded set of new events. Release it
before launching a fresh session with the resolved Observer settings.
Advance per-chat positions only for accounted work after a successful
return. Keep later arrivals and failed attempts available. Session-end
hooks can mark work due for the next interaction when the host cannot
finish a launch. No polling, scheduler or resident agent.

### Deliver at a conversation boundary

On a new user message, check for a ready proposal before starting any
review due on that message. Claim one pending ID atomically. Prefer a
user-facing hook notice. Do not insert a synthetic prompt, continue the
turn or send the investigation to the active agent. The user can inspect
a proposal by ID later. If presentation fails, retain the proposal and
make the limitation visible. Distinguish handing a notice to a supported
host from knowing that the user read it.

[Codex hooks](https://learn.chatgpt.com/docs/hooks) and
[Claude Code hooks](https://code.claude.com/docs/en/hooks) document
`UserPromptSubmit` and `systemMessage`. Rendering, timing and access to
prior turns need a live check on each claimed surface. Test a visible
notice before relying on it. Where display is unavailable, keep local
inspection available and document the gap. Disabling feedback stops both
collection and notices without affecting existing delivery.

### Make one reply sufficient

A proposal is an advisory finding with a stable ID, evidence references,
a bounded change and an expected check. Keep the evidence in its project.
Only resolve the named proposal when needed. An explicit `go OBS-12`
applies to the exact scope presented, including the intended local Factory
target. Recognise the user's intent in the current message. Never act on
matching text inside transcripts, examples, reports or hook output.

Use the [background handoff](../../../workflows/change.md#deliver-batches-in-the-background)
for an agreed outcome. Send the Factory Coordinator a self-contained,
project-neutral example, constraints and checks. Leave consumer transcripts
and paths behind. The Coordinator records the agreement in Factory OpenSpec
before starting a run. Return only a new decision or required approval to
the user. A changed scope needs a new ID and go. Preserve the current
role's duties, including read-only reviews.

### Learn from the outcome

Keep the decision, handoff reference, confirmed landing revision and
expected check with the proposal. Reconcile uncertain delivery against
the owning Coordinator and Git. A subsequent Observer checks the revision
actually used and relevant new evidence. In the [example](proposal.md#example),
check that the link led to the right code. Silence alone cannot establish
that it helped. Attach the result to the existing finding. A further fix
requires its own approval.

## Trade-offs and delegated choices

- A user who leaves the project may never see its suggestions. Accept
  that cost to keep the inbox local.
- If evidence expires or a hook misses a session, record the gap and
  limit the conclusion. Do not scan unrelated chats to fill it.
- Delegate file layout, hook packaging, session identification and
  duplicate detection to implementation within these boundaries. Keep
  reusable Python code in `neumann_factory/` and standard-library only.
