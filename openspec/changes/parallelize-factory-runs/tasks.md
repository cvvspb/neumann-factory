## 1. Document the workflow

- [ ] 1.1 Document worktree creation, resume and the external path option.
- [ ] 1.2 Document per-feature integration ownership, serialized updates,
  conflict handling, required checks, evidence retention and cleanup.

## 2. Run the self-hosted pilot

- [ ] 2.1 Choose two independent accepted Factory changes and identify each
  feature's Coordinator.
- [ ] 2.2 Run both changes concurrently and capture each run's committed
  candidate, required checks and Verifier verdict.
- [ ] 2.3 Have each Coordinator land and clean up its own change, one target
  update at a time. Capture combined checks and confirm both run records
  survive worktree removal. Record live sessions separately from fixtures.
