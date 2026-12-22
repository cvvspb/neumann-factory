# Leave landing and role details to the agent

## Why

The Factory should record facts and enforce a few hard rules, and the agent
should decide what to do. The landing tool asks for facts it can find itself and
for a written review that it cannot judge. Role instructions limit which skills
an agent may read, how the Designer looks up a fact and how a delivery in the
background is run step by step. This is the third of several changes agreed with
the user. It builds on `let-runs-adapt`.

## What Changes

- Let `tools/land.py` land any verified delivery. It archives each active
  OpenSpec change that the agreement cites, and none if there is none.
- **BREAKING** Remove `land --review FILE`. `land --candidate COMMIT` names the
  exact prepared commit. The tool lists the commits on local `main` that the
  Verifier did not see.
- **BREAKING** Remove `prepare --base` and `prepare --linked-run`. The tool finds
  the base commit and every run in the feature checkout, and still refuses if
  one is active.
- Let every role read any skill that helps its task.
- Let the Designer choose between looking up a fact and delegating it.
- Cut the background delivery instructions down to the rules that matter: wait
  for a clear go, say who reviews, one owner per delivery and stop on a hold.

The landing safeguards stay: a verified run, clean checkouts, every required
check on the exact commit, the shared lock, linear history and a confirmed
archive before cleanup. The Verifier still derives its scenarios before it reads
the implementation. A review by Claude Code still needs the user's go.

## Capabilities

### Modified Capabilities

- `parallel-factory-runs` changes what the landing script asks for and archives.
- `role-skills` lets a role read any skill that helps.
- `change-design` shortens the rules for lookups and background delivery.

## Impact

The landing tool, the reader of its evidence in Observer feedback, role
instructions, the change workflow, the operating guide and tests.
