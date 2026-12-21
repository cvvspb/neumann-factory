## Why

`tests/test_factory.py` holds 145 tests in 4,465 lines, 138 of them in one
class. Its size hides which behaviour a test protects, and the whole suite
runs in one process for about seven minutes. Several tests only confirm that
options removed long ago are still refused. This stands in the way of
refactoring the modules one at a time.

## What Changes

- Each area of the Factory gets its own test module. The shared fixtures move
  to `tests/factory_case.py`. The tests that stay keep their bodies unchanged.
- `tools/run_tests.py` runs the test modules in parallel and becomes the
  configured `unit` check. `python3 -m unittest discover -s tests` still works.
- Eight tests of removed options go away. One test covers unknown commands and
  options.
- **BREAKING** Project configuration no longer recognises `repair_limit` as an
  obsolete setting. The Factory ignores it like any other unknown setting.
- Stopping a process group on macOS allows for members that have exited and
  await collection. Before, the Factory could report "Operation not permitted"
  in place of a timeout, which also made one test fail intermittently.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` drops the refusal of the `repair_limit` setting.

## Impact

`tests/`, `tools/run_tests.py`, `neumann_factory/common.py`,
`neumann_factory/project.py`, this repository's configured `unit` check and the
contributor documentation. CLI commands, flags, exit codes, delivery rules and
agent roles stay the same.

Unit tests for individual modules come with the refactoring of each module.
