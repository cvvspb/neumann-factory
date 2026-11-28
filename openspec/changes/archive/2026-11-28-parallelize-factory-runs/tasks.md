## 1. Document the workflow

- [x] 1.1 Document worktree creation, resume and the external path option.
- [x] 1.2 Document per-feature integration ownership, serialized updates,
  conflict handling, required checks, evidence retention and cleanup.

## 2. Run the self-hosted pilot

- [x] 2.1 Choose two independent accepted Factory changes and identify each
  feature's Coordinator.
- [x] 2.2 Run both changes concurrently and capture each run's committed
  candidate, required checks and Verifier verdict.
- [x] 2.3 Have each Coordinator land and clean up its own change, one target
  update at a time. Capture combined checks and confirm both run records
  survive worktree removal. Record live sessions separately from fixtures.

[Live pilot record and fixture results](../../../../docs/PARALLEL_RUNS_PILOT.md).
