## Why

The initial handoff says to dispatch the Builder. Today a Coordinator can
advance to verifying, record passing checks, import the Verifier's report and
still see that original instruction on resume. A caller should not have to
predict and maintain the next step after every update.

## What Changes

- **BREAKING** Remove `checkpoint --next` with no alias or replacement input.
- Derive next-action guidance from recorded progress, evidence and recovery
  conditions for checkpoints, handoffs and resume. Keep `next_action` as a
  useful output and never use an old instruction as authority.
- Keep recovery and completion decisions with the Coordinator. Do not change
  `--reason`, phase transitions, blockers, repair limits or the evidence gate.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` derives current next-action guidance throughout a run.

## Impact

Migrate callers, instructions, documentation, workflow and tests. Retain
assignment text, historical explanations, session identity, read-only resume
and terminal records. No new CLI input, configuration or automatic execution.
