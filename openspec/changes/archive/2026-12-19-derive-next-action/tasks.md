## 1. Derive guidance

- [x] 1.1 Integrate the dispatch changes. Remove the checkpoint input, migrate callers and update examples, instructions and workflow.
- [x] 1.2 Centralise next-action generation and preserve diagnostics, explicit decisions and evidence checks.
- [x] 1.3 Test a full handoff with no manual next action, interruptions, stale and failed evidence, blockers, repair, terminal runs and rejection without mutation.

## 2. Verify and integrate

- [x] 2.1 Run the unit suite, strict OpenSpec validation and whitespace checks.
- [x] 2.2 Obtain fresh independent verification and distinguish fixture checks from live sessions.

All 144 fixture tests, strict OpenSpec validation and the whitespace
check passed on the verified feature commit. The fixtures used temporary
Git repositories and simulated worker sessions.

A fresh Codex Builder implemented the change. A separate read-only Codex
Verifier passed the same candidate in a linked run after the host blocked
Claude Code verification before launch. No live Claude or LangSmith
session was used to verify this change.
