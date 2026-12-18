# Boundaries

- Run owns the checkout lock, run state, checkpoint ordering, persistence, recovery and
  completion. It prepares a validated dispatch so launchers can work without the run dictionary.
- Role resolves settings, applies runtime constraints and supplies pinned role instructions.
- Session records observed launches and attributes reports to their producing sessions.
  The Claude adapter executes the existing capture protocol and returns isolated artefacts.
- Evidence records captured checks and agent claims separately. It owns approval,
  invalidation, eligibility, integrity and the evidence required for completion.

Keep both executable files as command-line entry points. Preserve the existing order of
refusals, including recorded blockers and session failures. A checkpoint still saves once
on the normal path. Check execution persists the running record before process launch, the
PID after launch and the final result on return.

Include the executable and runtime package in the helper identity and input snapshots.
Export only the runtime allowlist and its Git objects during evaluation. Exercise the same
source set during the private-material scan and isolation probe. Avoid new third-party
dependencies, new commands, workflow changes or migrations.
