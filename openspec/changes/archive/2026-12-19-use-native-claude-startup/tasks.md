## 1. Use native startup

- [x] 1.1 Integrate the runtime permission change and update default and metadata-only startup, including failure fallback.
- [x] 1.2 Preserve the explicit native plugin route and recording behaviour. Explain unattended trust and Factory-only tracing controls.
- [x] 1.3 Test ordinary and explicit startup, inherited choice, empty and malformed adapter responses, and failed preparation.

## 2. Verification

- [x] 2.1 Run the full unit suite, strict OpenSpec validation and whitespace checks.
- [x] 2.2 Obtain fresh independent verification. Distinguish live sessions from fixtures.

Fixtures exercised ordinary startup, metadata and native tracing, failure
fallback and the inherited safe-mode choice. A fresh Claude Code Verifier
reviewed the candidate and captured checks through the pinned pre-change
helper with Factory tracing disabled. No live dispatch used the changed
startup code or connected to LangSmith.
