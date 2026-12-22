# Load only the Factory package from the Factory folder

## Why

Python searches a script's own folder first, and `neumann-factory` adds that
folder to the front of the search path again. A stray file there named like a
standard-library module, for example `hashlib.py`, therefore runs at import,
before the Factory checks that its own files are unchanged. The check then
passes, because it only compares the files the Factory knows. This was
reproduced at 3a6afc0. `tracing/langsmith.py` and `tools/land.py` have the same
problem with their own folder and the Factory folder, also under `python -I`.

## What Changes

- The three commands drop their own folder from the search path before they
  import anything that a file there could replace.
- They load the `neumann_factory` package from the checkout beside them and
  take the Factory folder off the search path again. Submodules load from the
  package itself, so nothing needs the folder afterwards. Putting the folder
  last is not enough. Python would still search it for optional modules that the
  platform lacks, such as `msvcrt` on macOS, and another `neumann_factory` on
  `PYTHONPATH` would load instead of the adjacent one.
- The guide's manual cleanup recipe runs Python in isolated mode and loads the
  package the same way.

## Capabilities

### Modified Capabilities

- `role-model-selection` adds one rule beside the Factory revision checks.

## Impact

`neumann-factory`, `tracing/langsmith.py`, `tools/land.py`, the operating guide
and tests. Commands, flags and records stay the same.

Not covered: a file planted inside `neumann_factory/`, which belongs to the
work on how the Factory checks its own files, and the scripts in `evaluation/`,
`tools/run_tests.py` and `tools/check_readme.py`, which do not load the package
to act on a run. `PYTHONPATH` entries for other folders still apply, as for any
Python program.
