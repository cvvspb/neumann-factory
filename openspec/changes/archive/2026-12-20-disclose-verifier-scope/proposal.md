# Include Claude review in the initial delivery recap

## Why

A user can approve a background delivery and still have to return after
the checks pass to say whether Claude Code may send private material to
Anthropic. The user should know what the Verifier needs when deciding
whether to start the batch.

## What Changes

- Keep Claude Code as the default Verifier. When selected, name Anthropic
  and the review material in the existing one-line recap before asking
  for a go. Include necessary rechecks of that change.
- Carry the user's actual decision into the Coordinator handoff. Ask again
  if the destination or data scope changes, or if the host requires it.
- Apply the same wording to Observer suggestions that can start background
  delivery. Keep the originating project's conversations and records local.

> **Export** · Include all filtered rows, keep columns unchanged, land on local
> `main`. “Go” also approves sending this change’s specs, relevant source,
> diff and check evidence to Anthropic via Claude Code for review and rechecks.

## Capabilities

### Modified Capabilities

- [change-design](specs/change-design/spec.md) covers the disclosure and
  decision carried from a recap to a background Coordinator.
- [observer-feedback](specs/observer-feedback/spec.md) covers the same
  decision when a suggestion starts a Factory delivery from another project.

## Impact

Update the shared workflow, handoff instructions, user examples and
Observer notices. Preserve the existing role selection and host controls.
The [design](design.md) limits each decision to one batch. This grants
no standing permission to send project data.
