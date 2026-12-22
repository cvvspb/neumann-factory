## Why

The full test suite takes about three and a half minutes, which every delivery
waits for at least twice. Most of that time goes into starting processes: each
Factory command reads its own source files with one Git process per file, each
test starts a new Python process per command, and macOS inspects every new
stand-in executable for about a quarter of a second. Several tests still cover
removed commands and flags, and others repeat a rule that another test covers.

## What Changes

- Factory commands read all the committed files of one Factory revision in one
  batch, in place of one Git process per file. A checkout that `git status`
  reports as clean needs no further Git process to be fingerprinted. Results
  and refusals stay the same.
- Tests run the CLI inside the test process. They start it as a real process
  where that matters: for a separate Factory checkout, another working
  directory, a signal or a concurrent command.
- Stand-in commands share one checked-in launcher.
- Tests wait for an event where they waited for a fixed time.
- Tests of removed commands and flags go away. A rule that several tests
  repeated keeps one test.
- The Evidence rules for completion, for damaged saved checks and for the
  summary of unsuccessful checks get unit tests on a saved run, without a
  delivery. They replace slower CLI tests of the same rules.
- The Observer reviews after a landing get their own test module.

`tools/run_tests.py` keeps running half as many modules at a time as the
machine has cores. More was hardly faster and makes time limits fire.

## Impact

`tests/`, `neumann_factory/project.py` and `docs/TEST_COVERAGE.md`. Commands,
flags, exit codes, run records, delivery rules, landing and agent roles stay
the same, so this change has no spec delta.
