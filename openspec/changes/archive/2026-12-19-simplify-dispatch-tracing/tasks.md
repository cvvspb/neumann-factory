## 1. Simplify dispatch tracing

- [x] 1.1 Integrate previous runtime startup changes. Remove four CLI inputs and their plumbing. Preserve repository opt-ins and existing off behaviour.
- [x] 1.2 Keep both saved operations usable without destination overrides. Test missing settings, receipt identity and destination handling.
- [x] 1.3 Migrate callers, guidance, examples and fixtures. Cover removed inputs before side effects, plugin selection, tracing failures and worker outcomes.

## 2. Verify and integrate

- [x] 2.1 Run all unit tests, strict OpenSpec validation and whitespace checks.
- [x] 2.2 Obtain independent review, separating live verification from fixture tracing.
