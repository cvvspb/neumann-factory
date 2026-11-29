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

## Live verification

Two real Factory runs overlapped on 28 November 2026. Each used a fresh
Builder and Verifier and passed unit, strict OpenSpec and Git whitespace
checks on its feature and integration candidates.

| Run | Coordinator chat | Verified feature | Verifier report | Integrated |
| --- | --- | --- | --- | --- |
| `designer-spec-sync-20261128` | `01a22319-d0c4-7260-887f-954253cafbeb` | `044e6fe33789` | `verifier-941aa8befafa` | `c333e7bfd39f` |
| `parallel-workflow-20261128` | `01a22317-7520-7c81-80c6-ac00d8f70e0f` | `e8c9d6791d46` | `verifier-7183b21625f9` | `ccce5981b5f6` |

The workflow Coordinator observed the moved target tip, rebuilt the candidate
and passed the checks again before landing. Both feature worktrees were
removed after their run archives were verified. The named local archives
contain the captured checks, verdicts, integration attempts and cleanup receipts.

## Fixture verification

Temporary Git fixtures covered worktree placement, record isolation, lock
contention, stale-tip retry and archive retention. The workflow run archive
contains the fixture script and output.
