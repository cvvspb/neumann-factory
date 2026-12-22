# Keep commands usable beside stray files, old runs and running checks

## Why

The architecture review of 22 December reproduced four small defects. In each,
a Factory command refuses because of something that has nothing to do with the
active run:

1. A stray file in `.agent/runs/`, such as Finder's `.DS_Store`, blocks every
   run command, including `cancel`. Every entry there is read as a run.
2. One damaged finished run, or a finished run in another format, blocks `start`
   and the selection of the active run. Every saved run is validated to find the
   active one. This would also block any change to the `run.json` format.
3. An untracked Git repository inside the project blocks `start` and `resume`
   with "Is a directory". The checkout reader opens it as a file.
4. `resume` refuses while `integrate` runs its checks, which take minutes. That
   is when a Coordinator or a user most wants to see the state.

## What Changes

- Selecting a run looks only at folders in `.agent/runs/`. Other files stay as
  they are and have no effect.
- A run whose record says that it completed or was cancelled is passed over
  without validating the rest. Only the active run is validated. A folder whose
  phase cannot be read could be the active run, so it is still refused by name.
- An untracked Git repository counts as an untracked path in the observed
  checkout. Work can start and resume. Integration still needs a clean checkout.
- `resume` answers while another command holds the checkout. It returns the last
  saved state, says that another command is running and writes nothing. Every
  other command still refuses.

## Limits

Changes inside an untracked repository do not change the observed fingerprint.
Git does not look inside either, and such a checkout can never be integrated.

`tools/land.py` still refuses a feature checkout with an unexpected entry in
`.agent/runs/`, because it removes that folder with the worktree.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` selects and reports runs in the four cases above.

## Impact

`neumann_factory/run.py`, `neumann_factory/project.py`, `neumann-factory`, the
operating guide and tests. The run record keeps its format.
