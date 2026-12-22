## Why

The Observer should notice when the Factory itself wastes time and suggest a
fix. Today it has never completed a review in this repository. Its answers are
rejected for being over 180 characters, a limit that its prompt does not
mention. For a landing it sees commit IDs and hashes, not what happened. It
retries in the background and hides the reason for each failure. Around that
sit notices in chats, reply commands, a background handoff and landing receipts,
about 1,170 lines in all.

## What Changes

- When a run lands or is cancelled, the Factory writes a readable brief from its
  records: the agreement, the timeline, checks that did not pass and the reports.
- One fresh Observer session reads the brief and the project's open issues, and
  answers once. The command waits for it and prints the result. The brief and
  the answer are always saved.
- Issues live in one file per project, with each occurrence, the suggestion and
  the user's decisions. A later run can add to an issue or show that a fix worked.
- `observer issues` lists them, `observer decide` records the user's decision and
  `observer review` reviews a saved run by hand. An approved suggestion starts
  as an ordinary delivery.
- **BREAKING** The `feedback` command goes away with everything under it: chats
  opened by the Factory, hooks, notices, `go`, `defer` and `dismiss` replies,
  background handoffs, handoff receipts, outcome evidence files and
  `tools/land.py land --feedback-handoff`. Existing feedback records stay on disk
  and are not read.

Reviewing conversations is left for a later change. Each app needs its own
connection, and reviews of runs have to prove useful first.

## Example

A unit check stops at its 300-second limit in three runs, although the code is
sound. The first review records it as OBS-1. The next two add their occurrence.
The Coordinator tells the user once, with the evidence from each run. The user
says "go on OBS-1" and an agent designs a normal change to split the test suite.
After it lands, the next review reports whether the check still ran out of time.

## Capabilities

### Modified Capabilities

- `observer-feedback` is replaced by reviews of finished runs and one issue list.
- `role-model-selection` drops feedback chats and handoffs from the rule for
  Claude Code sessions.

## Impact

`neumann_factory/observer.py` replaces `feedback.py` and `feedback_hosts.py`.
`neumann-factory`, `tools/land.py`, `agents.py`, the pinned module list, roles,
the shared workflow, the operating guide and tests change with it. Run records,
delivery rules and evaluation keep their behaviour. The change starts after the
agreed rules work lands, which also removes `dispatch --role observer`.
