# Have one way to land on main

## Why

There are two ways to change Neumann Factory's `main`. `tools/land.py` lands a
completed run. Spec-only landings, README edits and unusual cases follow shell recipes
in the operating guide, which repeat the script's checks, lock, update and cleanup by
hand. Each rule has to be kept right in both places, and a test runs one of the
recipes out of the guide.

The script also carries its own copies of Git, file, configuration, lock and
check-running code that the Factory package already has.

The user agreed on 2026-12-23 ("6 - agreed").

## What Changes

- `tools/land.py prepare` takes exactly one of three kinds of landing:
  - `--run RUN` lands a completed run, as now.
  - `--specs CHANGE` lands only `openspec/changes/CHANGE/` as committed at the tip of the
    feature branch. The branch can hold other work. It stays, with its worktree.
  - `--readme` lands commits that edit only the root `README.md`.
- `land` runs the full configured checks. For `--readme` it runs only the diff and local
  link checks. Everything else is the same for all three: a detached candidate that the
  caller names, the branch lock, the recorded tip and a linear fast-forward.
- The script uses the Factory package's code instead of its own copies.
- **Removed:** the manual landing and cleanup procedure in the guide with its shell
  recipes, the separate `tools/check_readme.py` command, and the tests of both.
- `tools/land.py` and `neumann-factory` load no stray module when `PYTHONPATH` names the
  Factory folder or its `tools/` folder.

## Decisions

- A landing without a run saves its evidence in the external archive, under
  `~/.local/share/neumann-factory/archive/PROJECT_ID/landings/`. `.agent/runs/` holds
  runs only.
- `--readme` refuses a range with any other change, instead of falling back to the full
  checks. Such a change needs a run.
- `--readme` removes the clean worktree and the branch after landing, as a delivery
  does. It refuses a checkout that holds runs.
- `--specs` refuses if `main` changed that folder since the branch left it, so that it
  never overwrites someone else's edit.

## Capabilities

- `parallel-factory-runs` describes the three kinds of landing.
- `role-model-selection` closes the search-path gap.

## Limits

- There is no written procedure to fall back on. A change that fits none of the three
  needs a run. A branch with merge commits is refused.
- Other projects keep their own way to land. The guide tells them what a safe update
  needs and gives no recipe.
- Python loads a few modules, such as `os`, before a script's first line runs. A stray
  file with such a name on `PYTHONPATH` still runs. No script can prevent that.
