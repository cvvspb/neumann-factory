# Give the Observer a project-local feedback loop

## Why

Today a Coordinator can ask the Observer to diagnose a delivery problem.
If you repeatedly have to steer an agent during an otherwise successful
conversation, that friction can disappear with the chat. It may never
produce a run, a failed check or a landing.

## What Changes

- Let a project opt in to occasional independent reviews of interactions
  with any Factory role. Review recent work even when nothing lands.
  Keep the existing on-demand diagnosis available.
- Have a fresh Observer investigate a small amount of evidence, suggest a
  specific Factory improvement when warranted and exit. Keep a short local
  record so later reviews can check whether the change helped.
- Show at most one pending suggestion at the next interaction with any
  Factory role in the **same project**. Let the user keep working, defer
  or dismiss the suggestion, or approve a separate background delivery
  to the Factory with one explicit reply.

## Example

During two Explorer walkthroughs you had to ask where to start reading
the code. Neither chat started a run. Later, while you are working with
Designer in the same project, you see this suggestion alongside your
ordinary conversation.

> **OBS-12 · Explorer** — You asked twice where to start reading. Include
> one verified entry-point link in walkthroughs so you can jump straight
> to the code. Keep file creation on request. Target Factory local `main`.
> Reply `go OBS-12`, `defer OBS-12` or `dismiss OBS-12`.

You reply “Go OBS-12. Should the CSV include hidden columns?” Designer
continues the export discussion. A separate Coordinator takes the approved
Factory change through verification and local landing. When this project
uses the updated Explorer, a later review can check the next walkthrough
against the expected improvement.

## Capabilities

### New Capabilities

- [observer-feedback](specs/observer-feedback/spec.md) covers project-local
  observation, proposals, user decisions and follow-up.

## Impact

The [design](design.md) covers runtime hooks, the local inbox, role
instructions and the existing background handoff. Delivery also updates
the glossary, workflow, operating guide and tests. Projects keep their
own requirements, version choices and run records. A Factory fix can
benefit other projects when they adopt it. Their conversations, evidence
and inboxes stay separate.

This change excludes a global inbox, continuous monitoring by a resident
agent, automatic policy edits, remote publication and deployment.
