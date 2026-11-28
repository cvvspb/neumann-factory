# Factory issue tracker

## Open issues

Add a checkbox with the next `NF-` number and a short description of the problem.
If an issue becomes an OpenSpec change, add its change ID here and track delivery
in that change's `tasks.md`. Tick the box when the issue is resolved.

- [ ] **NF-1 — Trim repeated interview instructions in the Designer role.**
  The rule about grouping independent questions appears in both the role and
  its base skill. The role also tells the Designer twice to look up project
  facts. Preserve the early-draft rule once the problem and one success
  example are clear. Tracked with NF-2 in [route-designer-lookups](openspec/changes/route-designer-lookups/proposal.md).
  [Designer role](roles/designer.md) · [Grilling skill](skills/grilling/SKILL.md)

- [ ] **NF-2 — Decide who looks up project facts during a Designer interview.**
  The Factory asks the Designer to investigate in the current chat. The
  grilling skill delegates the lookup to a fresh subagent and continues with
  independent questions. See [route-designer-lookups](openspec/changes/route-designer-lookups/proposal.md).

## Deferred work

These are triggers for reconsideration, not a roadmap to implement after v0.2.

| Addition | Reconsider only when |
| --- | --- |
| Scheduler, parallel builders, worktree management | Serial execution is a measured bottleneck and integration ownership is clear. |
| Database or remote run storage | Real transactional concurrency, cross-machine access or substantial queries are needed. |
| Full runtime hooks and transcript ingestion | Useful diagnoses repeatedly lack specific available evidence. |
| Continuous observer or automatic actions | Advisory findings are demonstrably accurate and allowed actions can be bounded. |
| Observer calibration / false positives / framing comparisons | The advisory observer is useful enough to consider broader authority. One demonstration is not calibration. |
| Automatic prompt/playbook optimisation | Recurring failure classes and representative independent evaluations exist. |
| Choose the model for each factory role | Shape this after the tracing boundary is agreed. A user should be able to switch the Builder's model while keeping the Verifier's choice and both roles' responsibilities intact. |
| Provider adapters or model routing | A second actual runtime is needed after the first route works. |
| Embeddings, context scoring, memory retrieval | Direct references cannot resolve a concrete retrieval failure. |
| Automatic context resets | Measurements on the chosen workload show a benefit over explicit checkpoints. |
| Dashboard, hosted service, plugin registry, workflow language | The working file process has a demonstrated usability gap. |
| Cross-project lesson promotion | Multiple projects show the same pattern and a proposed change passes relevant evaluation. |
| Backup / retention tools | Manual retention of stopped run directories is insufficient in practice. |
| Verifier-independence measurement | Additional authority would depend on demonstrated independent judgement. |
| Windows support | An actual consumer needs a tested replacement for POSIX locking/process-group cleanup. |
