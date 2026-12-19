## 1. Delegate permissions

- [x] 1.1 Simplify dispatch arguments for every role and preserve existing capture, review and tracing behaviour.
- [x] 1.2 Update affected role instructions, workflows, docs and fixtures. Keep duties distinct from runtime access.
- [x] 1.3 Cover each delivery role, default selection, rejected flags, unattended handling, unchanged tracing and evidence checks.

## 2. Verify and integrate

- [x] 2.1 Run the full unit suite, strict OpenSpec validation and whitespace checks.
- [x] 2.2 Obtain a fresh independent review and distinguish live checks from fixtures.

The dispatch fixtures exercised the candidate's launch arguments for all
delivery roles. A fresh Claude Opus 5.5 Verifier reviewed the committed
candidate and captured checks through the pinned pre-change helper.
A separate Codex Observer confirmed explicit Verifier fixture coverage.
