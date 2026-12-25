# Run the chosen model without a separate consent

## Why

Before anything goes to Claude Code, the Coordinator has to confirm that the user agreed to
the recipient, the batch, the material and the rechecks. A role default does not count. So a
delivery with Claude Code in a role can stop and wait for an answer, while one with Codex runs
through. The user decided on 2026-12-25: "It should work without me consenting each time: if
claude is chosen for a role - it should execute without unnecessary delay, as well as other
models".

## What Changes

- The role settings decide which model runs, whether the user named it or a default chose it.
  The Coordinator dispatches it without asking, the same for every runtime, in a background
  delivery and in one that the user starts.
- The line for a background batch names the batch, scope, exclusions and target. The sentence
  about sending material to Anthropic goes, and so does the lookup of the reviewer for it.
- The assignment no longer records a review disclosure and a decision on it.

What stays:

- The user's go for each background batch, and holds.
- The host's own permissions. If the host refuses a dispatch, the Coordinator reports it and
  honours it.
- Workers run only in trusted projects.
- The Observer stays off until the user turns it on.
- At the end, the Coordinator reports the Verifier's model, and says if it was not the one the
  user chose.

## Capabilities

### Modified Capabilities

- [change-design](specs/change-design/spec.md) drops the disclosure before a delivery and says
  that the chosen model runs without a separate question.

## Impact

`roles/coordinator.md`, `roles/designer.md`, `workflows/change.md`, the operating guide and the
README. No code enforces the present rule, so no code changes.

## Limits

Material goes to the provider of whichever model the settings choose, including the shipped
defaults, without a notice beforehand. `roles` shows the choice, and the user can change it.
