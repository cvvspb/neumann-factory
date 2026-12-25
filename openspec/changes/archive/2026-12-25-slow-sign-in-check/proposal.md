# Repeat a sign-in check that timed out

## Why

Before a Claude Code session, the Factory asks `claude auth status` which account it would use.
On 23 December that check did not answer within 15 seconds. The Builder did not start, and the
Coordinator had to dispatch it again by hand. The second check answered. The Observer raised this
as OBS-3, and the user approved its suggestion on 2026-12-25 ("yes").

## What Changes

- If a sign-in check times out, the Factory repeats that check once, for a worker turn and for an
  Observer review.
- Each try gets at most 15 seconds, so a slow first try leaves the full time for the second. An
  Observer review still ends within its own time limit.
- If the second try times out too, the session does not start and the problem is recorded, as
  today.
- Every other result stays as it is and causes no repeat: signed out, another account, a command
  that fails or is missing.

## Capabilities

### Modified Capabilities

- [role-model-selection](specs/role-model-selection/spec.md) adds one requirement, "Repeat a
  sign-in check that timed out".

## Impact

`neumann_factory/agents.py`, its tests and one sentence in the operating guide.
