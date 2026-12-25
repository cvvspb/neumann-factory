# Replace the evaluation tool with Harbor

## Why

The evaluation tool in `evaluation/` is about 3,700 lines. It reads the Factory's run
records and pins the Factory's file list, so it broke whenever those changed. It is
built around one model and effort for every session of a comparison and launches only
Codex.

Harbor is a public tool that runs coding agents on tasks in containers and grades them
with hidden tests. A trial ran all six scored cases in it, with plain Codex, plain
Claude Code and the Factory. The 44 runs of 24 December compared two Factory versions
and one candidate. The refactoring in between needed one small change to the evals.

The user asked for evals that are bound to no model, can run a model without the
Factory and are tied to the Factory so loosely that Factory changes need no eval
changes. On 2026-12-25 the user approved the replacement: "yes, replace the old code".

## What Changes

- Add the six scored cases as Harbor tasks in `evaluation/tasks/`. Briefs, reference
  fixes, hidden tests and grading recipes keep their published bytes.
- Add `evaluation/factory_agent.py`, which runs the Factory as a Harbor agent,
  `evaluation/export_factory.py`, which exports a Factory revision without the
  reference solutions, and `evaluation/round.py`, which runs several contestants on
  several tasks.
- Rewrite `evaluation/README.md` as the guide for these.
- **Removed:** the old runner, driver, grader, relay, their configuration, cases and
  tests, and `evaluation/Dockerfile.django`. The two unscored cases go too: the slugify
  smoke check and the synthetic line count.

## What is lost

- The old tool excluded a comparison by itself when a session ran on another model.
  The new one shows the model and effort of every session, and the reader decides.
- It froze the suite and refused paid runs without a fresh calibration. Now tasks are
  versioned in Git, and the guide says when to grade the reference and the unchanged
  checkout again.
- It could grade a saved submission again without a model. Harbor keeps the logs and
  grading output of a run, not a submission that this repository can grade again.

## Capabilities

- `delivery-evaluation` is rewritten for the Harbor setup.
- `role-model-selection` loses its promise that a driver rejects a comparison.

## Limits

- Harbor is needed only to run evaluations. The Factory and its tests stay
  standard-library only.
- The Factory's Coordinator always runs in Codex during an evaluation. The Builder and
  the Verifier can use either CLI.
- The launcher uses private methods of Harbor's Codex agent to count tokens, so the
  guide pins Harbor's version.
