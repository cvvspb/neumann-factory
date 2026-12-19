## Why

The Builder already knows which approaches it tried and why it made
implementation choices. Continuing the conversation lets it address review
feedback while checking what changed in the checkout since the last turn.

After a repair the Verifier already knows the acceptance criteria, earlier
evidence and unresolved findings. A new conversation for each attempt loses
that context. Keeping it lets the reviewer follow each correction while
assessing the current candidate independently of the Builder.

## What Changes

- Reuse the Builder conversation within the run by default. Leave the
  choice to start fresh to the Coordinator, including when revising a brief.
  Preserve the identity of each attempt and return.
- Start a separate Verifier conversation for a run. Reuse it by default
  across repairs within that run, including a revised assignment under the
  same agreement. Continue to use the run's saved role choices.
- Obtain a new verdict against the current candidate and checks on each
  review. Distinguish the conversation from each invocation, capture and
  report. Preserve prior evidence and reject stale returns.
- Use a fresh Verifier when continuation is unavailable or its context is
  unreliable. The Coordinator can choose a fresh review if it suspects
  repeated misunderstanding or conflicting assessments.
- Keep the existing public commands and settings. Observer lifetime,
  acceptance criteria and repair limits are outside this change.

## Capabilities

### Modified Capabilities

- `role-model-selection` governs conversation reuse and the provenance of
  each Builder return and Verifier result.

## Impact

This change follows `streamline-delivery-cli`. Update the runtime, worker
instructions, coordination workflow, evaluation, tests and user guidance
together. Preserve the existing checks, report validation, recovery and
tracing rules. Existing runs continue with their pinned helpers.
