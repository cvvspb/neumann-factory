# Factory issue tracker

## Roadmap

The [minimal OpenSpec evaluation pilot](openspec/changes/archive/2026-11-28-evaluate-accepted-delivery/tasks.md) is complete.

1. **Build a minimal evaluation.** Run one accepted task with the Factory and
   standalone Codex. Save both submissions and make them regradable with one
   independent grader.
2. **Establish a representative task set.** Choose a small set of tasks and
   grading criteria before running the comparison. Give both approaches the
   same brief, starting revision, tools and time limit. Compare correct
   deliveries without human intervention, and report wins, ties, losses, time
   and cost.
3. **Rerun with the model held constant.** Use NF-3 to select the same model
   and, where supported, reasoning settings for standalone Codex and each
   Factory role used in the evaluation. Record the settings and rerun the same
   task set.

## Open issues

Add a checkbox with the next `NF-` number and a short description of the problem.
If an issue becomes an OpenSpec change, add its change ID here and track delivery
in that change's `tasks.md`. Tick the box when the issue is resolved.

- [ ] **NF-4 — Separate Claude worker launch from vendor tracing.** Keep worker
  launch and local capture in the launcher. Move LangSmith-specific setup,
  saved-capture publication and trace-link retries behind the integration.
  The same adapter currently behaves differently when selected by name or
  executable path. [OpenSpec change: adopt-opentelemetry-tracing](openspec/changes/adopt-opentelemetry-tracing/proposal.md).

## Resolved issues

- [x] **NF-1 — Trim repeated interview instructions in the Designer role.** The grilling skill owns interview rounds. The Designer owns early drafting, acceptance and handoff.
- [x] **NF-2 — Decide who looks up project facts during a Designer interview.** The Designer inspects known decisive sources directly and delegates cross-path investigation when the host supports it. [Accepted change and verification record](openspec/changes/archive/2026-11-28-route-designer-lookups/tasks.md)
- [x] **NF-3 — Choose the model for each Factory role.** Each role has a default
  model. For a given run, the user can override any role’s model independently.
  For example, they can select a different Builder model and use the default
  Verifier model.
  [Archived OpenSpec change](openspec/changes/archive/2026-11-29-configure-role-models/proposal.md).

- [x] **NF-5 — Hand off the Designer's worktree to the Coordinator.** The
  Designer drafts and records acceptance in a dedicated worktree. The
  Coordinator takes over that checkout and starts the run from the accepted
  revision. On direct entry, the Coordinator uses a supplied dedicated
  worktree or creates one from a committed target revision containing the
  accepted specs before starting.
  [Archived OpenSpec change](openspec/changes/archive/2026-11-29-hand-off-designer-worktree/proposal.md).
  [Verification record](docs/DESIGNER_WORKTREE_HANDOFF.md).

## Deferred work

These are triggers for reconsideration, not a roadmap to implement after v0.2.

| Addition | Reconsider only when |
| --- | --- |
| Scheduler, parallel builders, worktree management | Serial execution is a measured bottleneck and integration ownership is clear. |
| Database or remote run storage | Real transactional concurrency, cross-machine access or substantial queries are needed. |
| Full runtime hooks and transcript ingestion | Useful diagnoses repeatedly lack specific available evidence. |
| Separate Codex turn lookup from the Claude launcher | Codex session log changes repeatedly break trace links or another caller needs the lookup. Prefer a host-provided turn ID when available. |
| Continuous observer or automatic actions | Advisory findings are demonstrably accurate and allowed actions can be bounded. |
| Observer calibration / false positives / framing comparisons | The advisory observer is useful enough to consider broader authority. One demonstration is not calibration. |
| Automatic prompt/playbook optimisation | Recurring failure classes and representative independent evaluations exist. |
| Separate services for evaluation cases | A selected case needs a companion container or live service to exercise a required check. |
| Code quality in delivery evaluations | Revisit after the first correctness comparison, using two passing submissions to identify a quality difference worth measuring. |
| Standing Researcher role | A second role needs delegated project research, or repeated failures show the need for standing worker instructions. |
| Provider adapters or model routing | A second actual runtime is needed after the first route works. |
| Embeddings, context scoring, memory retrieval | Direct references cannot resolve a concrete retrieval failure. |
| Automatic context resets | Measurements on the chosen workload show a benefit over explicit checkpoints. |
| Dashboard, hosted service, plugin registry, workflow language | The working file process has a demonstrated usability gap. |
| Cross-project lesson promotion | Multiple projects show the same pattern and a proposed change passes relevant evaluation. |
| Backup / retention tools | Manual retention of stopped run directories is insufficient in practice. |
| Verifier-independence measurement | Additional authority would depend on demonstrated independent judgement. |
| Windows support | An actual consumer needs a tested replacement for POSIX locking/process-group cleanup. |
