## 1. Register and grade cases

- [ ] 1.1 Extract the pilot into a registered case with pinned inputs, public checks, a private grading recipe and calibration expectations. Keep target-specific logic in the case directory.
- [ ] 1.2 Verify that the pilot calibrates and its saved submissions can be regraded. Exercise the same runner and common grader with a non-Django fixture that uses a different target, check command and criteria.

## 2. Run and report a batch

- [ ] 2.1 Add the configurable parallel default and explicit job limit override. Apply the same limit to calibration and attempts, and preserve per-attempt isolation, timing, failure evidence and cleanup on interruption.
- [ ] 2.2 Add the ordered batch summary and document how to register a case, tune the default and override the limit for one run.
- [ ] 2.3 Verify the configured default, serial override, overlapping attempts across cases and solvers, and isolation from failed calibration and interrupted work in fixtures.
- [ ] 2.4 Compare serial and overlapping runs at different job limits. Record Docker allocation, peak memory, batch wall time and grading outcomes, then choose the initial default.
- [ ] 2.5 Run an overlapping standalone and Factory comparison on the registered pilot with the configured default. Record actual sessions and grading evidence separately from fixture checks.
