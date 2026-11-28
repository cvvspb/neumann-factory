## 1. Register and grade cases

- [ ] 1.1 Extract the pilot into a registered case with pinned inputs, public checks, a private grading recipe and calibration expectations. Keep target-specific logic in the case directory.
- [ ] 1.2 Verify that the pilot calibrates and its saved submissions can be regraded. Exercise the same runner and common grader with a non-Django fixture that uses a different target, check command and criteria. Verify that case setup, public checks, calibration and grading run in the pinned images with networking disabled.

## 2. Run and report a batch

- [ ] 2.1 Add the configurable two-job default and explicit override. Apply one limit to calibration and attempts, and preserve per-attempt isolation, timing and failure evidence.
- [ ] 2.2 Add the ordered batch summary and document how to register a case, tune or override the job limit, find saved evidence and recover an abandoned batch.
- [ ] 2.3 Verify the configured default, serial override, overlapping attempts across cases and solvers, and isolation from failed calibration and interrupted work in fixtures.
- [ ] 2.4 Implement batch-owned scratch, container cleanup on exit and targeted recovery. Verify normal exit, failed and timed-out work, interruption, and a stopped batch with leftovers. Check that recovery preserves evidence and refuses to clean a running batch.
- [ ] 2.5 Run an overlapping standalone and Factory comparison on the registered pilot at the two-job default. Record actual sessions, Docker allocation and grading evidence separately from fixture checks.
