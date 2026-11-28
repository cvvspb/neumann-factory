## 1. Register and grade cases

- [ ] 1.1 Extract the pilot into a registered case with pinned inputs, public checks, a private grading recipe and calibration expectations. Keep target-specific logic in the case directory.
- [ ] 1.2 Verify that the pilot calibrates and its saved submissions can be regraded. Exercise the same runner and common grader with a non-Django fixture that uses a different target, check command and criteria.

## 2. Run and report a batch

- [ ] 2.1 Add automatic Docker-memory sizing and the explicit job limit override. Bound Docker work, including calibration, and preserve per-attempt isolation, timing, failure evidence and cleanup on interruption.
- [ ] 2.2 Add the ordered batch summary and document how to register a case, inspect the effective limit and set an override.
- [ ] 2.3 Verify the automatic limit, serial override, overlapping attempts across cases and solvers, and isolation from failed calibration and interrupted work in fixtures.
- [ ] 2.4 Measure Docker memory peaks in setup, public checks and grading, both serially and under overlap. Record the VM allocation and grading outcomes. Use the observations to set the initial reservation and headroom.
- [ ] 2.5 Run an overlapping standalone and Factory comparison on the registered pilot with the measured defaults. Record actual sessions and grading evidence separately from fixture checks.
