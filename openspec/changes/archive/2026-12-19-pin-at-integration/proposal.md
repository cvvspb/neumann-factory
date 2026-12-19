## Why

Editing files, committing work and incorporating another Coordinator's changes
are normal during building. A starting commit is useful history, but there is
no reviewed implementation to protect until the Coordinator integrates one.
A generic checkpoint flag currently mixes adopting a checkout with revising
the agreement and acknowledging interrupted checks.

## What Changes

- **BREAKING** Remove `checkpoint --reconcile` without a replacement switch.
  Keep the starting commit as history. Pin the clean candidate only at
  `integrate`, release it when building resumes, and protect it in verification.
- Let ordinary project files, commits and guides evolve during building.
  Preserve the accepted agreement, project identity, full configured checks,
  Factory revision, role selections, recorded assignments and evidence protections.
- Use `checkpoint --accepted-revision COMMIT` and `checkpoint --ack-stopped`
  directly for their respective decisions. Neither can adopt an implementation.
- Retain development checks and existing exact-match evidence reuse. Keep
  landing on the shared target independent of the feature's candidate.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` covers the timing of candidate selection, recovery and verification.
- `role-model-selection` preserves existing launch and revision choices through integration.

## Impact

Update CLI, helpers, recovery and handoff guidance, affected dispatch,
tracing, tests, fixtures, current specs, documentation and role workflows.
This change follows separate-run-commands. A potential landing command and
any restriction of checks to verification are separate decisions.
