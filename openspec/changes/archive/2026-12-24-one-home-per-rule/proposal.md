# Give each rule one home

## Why

The Coordinator's instructions are spread over three files that repeat each other: the
operating guide, `roles/coordinator.md` and `workflows/change.md`, about 13,200 words.
The limit of ten repairs, for example, is explained in all three, as are worktree
setup, dispatch, takeover and the checks before a landing. Of the 91 code commits between 18 and
23 December, 34 edited all three. Each copy can go stale, and an agent that reads
two versions has to guess which one holds.

The user agreed on 2026-12-23 ("change 5 - agreed").

## What Changes

Each rule is written once. Other files link to it.

| File | Holds | Does not hold |
| --- | --- | --- |
| `roles/*.md` | What this agent is responsible for, decides and must never do | Commands with their options, the order of steps |
| `workflows/change.md` | The steps in order: who acts, with which command, and what must be true before the next step | How to judge something, how a command works inside |
| `docs/OPERATING_GUIDE.md` | Setup, each command and its options, what the Factory does with them, recovery | Who decides what |

- `rules.md` in this change lists every rule of the present files with its new home. It
  is written before the files change, and the Verifier uses it to check that no rule was
  lost or changed.
- `AGENTS.md` says where a new rule goes.
- A test follows every local link and heading in the instruction files, since they now
  depend on them. It uses the check that `tools/readme_links.py` already has.

## Decisions

- An agent must be able to work from its role and the workflow alone, because a run pins
  those two and not the guide. A prohibition and a decision only the user can make
  therefore stand in the role or the workflow, never only in the guide.
- A step in the workflow can name a rule in a few words with a link. It does not repeat
  the conditions.
- The meaning of every rule stays. Where two copies differ, the accepted spec decides. A
  difference that no spec settles goes to the user.

## Limits

- Fewer words is an expected result and not the acceptance criterion.
- No test can show that agents follow the shorter text as well. The evaluation round after
  this change gives the first sign.
