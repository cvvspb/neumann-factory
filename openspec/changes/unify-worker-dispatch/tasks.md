## 1. Shared dispatch and report lifecycle

- [ ] 1.1 Implement worker-only dispatch and thin CLI launchers for Codex and
  Claude Code. Preserve saved settings, role instructions, continuation,
  capture, locks and startup and return revalidation.
- [ ] 1.2 Collect the worker-written JSON file at its assigned invocation path
  and register it in place. Keep captured checks, worker claims and runtime
  observations distinct.
- [ ] 1.3 Implement recovery and abandonment by exact invocation ID and the
  settled Builder check at initial integration.
- [ ] 1.4 Remove native Codex delivery dispatch, manual report import and
  replaced CLI arguments. Update affected callers, role instructions, docs
  and tests. Keep project feedback and existing tracing policies.
- [ ] 1.5 Include runtime sources in revision checks, input snapshots and the
  isolated evaluator export.

## 2. Verify the cutover

- [ ] 2.1 Exercise both launcher fixtures for fresh launch, continuation,
  failed and malformed reports, stale context, delayed returns and exact
  recovery. Cover stopped, active and abandoned Builders at integration.
  Exercise an interrupted registration of a failed return, stale settlement
  after takeover, and takeover while a newer Verifier review is pending on
  the same candidate and checks. Check detection of edited and deleted report
  files with no backup or reconstructed report.
- [ ] 2.2 Record actual Codex and Claude CLI sessions covering fresh launch,
  continuation after repair, and interruption and recovery. Keep fixture
  results separate from live session evidence. Exercise the Codex child
  launch from a Codex Coordinator and induce the interrupted registration
  externally, for example by holding the checkout lock after launch.
- [ ] 2.3 Qualify the shared Codex worker route inside the isolated evaluator.
  Compare Django 11400 at Luna medium with the pinned native baseline under
  the same case and settings. Report fidelity and recovery separately from
  grader success.
- [ ] 2.4 Run the full helper unit suite, strict OpenSpec validation and
  applicable repository checks before landing.
