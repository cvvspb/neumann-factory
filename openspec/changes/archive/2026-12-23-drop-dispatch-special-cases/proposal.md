# Drop two special cases from a worker turn

## Why

When a CLI refuses to continue a conversation, the Factory launches a second worker
by itself. That takes a second pass through dispatch, a saved link between the two
invocations and the parsing of each CLI's refusal messages. None of the archived runs
needed it.

The Factory also interprets a turn's output a second time whenever it reads the
turn's record, and rejects the turn if the result differs. It has just written that
record from the same output. The second reading only catches a record that someone
edited by hand before it was settled. It also lets a later change to the parser
invalidate a finished turn.

The user agreed on 2026-12-23 to remove both before the worker turn is split into
steps ("yes for 4").

## What Changes

- A refused continuation is a failed return like any other. The result says that the
  next `dispatch` starts a fresh conversation, and the Coordinator runs it.
- **Removed:** the automatic second launch, `fallback_from` and `resume_unavailable`.
- A turn's output is interpreted once, when the turn ends. The hashes of the captured
  files, the link to the reservation and the comparison with the saved events stay.

## Capabilities

- `role-model-selection` describes what follows a refused continuation and when a
  turn's output is interpreted.

## Limits

- After a refusal the Coordinator runs `dispatch` once more, and repeats any settings
  chosen for that turn alone.
- A record that was edited by hand together with its events, before it was settled,
  is no longer caught. After that, its saved hash still shows any edit.
