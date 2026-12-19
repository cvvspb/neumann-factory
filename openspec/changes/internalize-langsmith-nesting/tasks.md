## 1. Retire public tracing retries

- [x] 1.1 Integrate the repository tracing settings change. Remove both flags, obsolete paths and manual retry plumbing.
- [x] 1.2 Keep automatic bounded nesting entirely in the LangSmith integration. Preserve validation, locking, receipts, and opt-in and off semantics.
- [x] 1.3 Update affected callers, examples, docs and tests. Cover rejected inputs before side effects, delayed, disabled, ineligible, duplicate, stale and failed jobs.

## 2. Verification

- [ ] 2.1 Run the full unit suite, strict OpenSpec validation and whitespace checks.
- [ ] 2.2 Obtain independent verification, distinguishing live worker evidence from simulated tracing.
