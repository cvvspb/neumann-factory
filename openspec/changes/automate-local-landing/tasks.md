## 1. Implement and document

- [x] 1.1 Implement the local script with a concise interface and an explicit Coordinator review boundary. Preserve recoverability and separate landing success from cleanup.
- [x] 1.2 Update Coordinator instructions, the shared landing guide and affected workflow references. Keep the policy for manual and spec-only landings consistent.

## 2. Verify

- [x] 2.1 Exercise temporary Git repositories with isolated archives, including success, target races, locks, conflicts, changed source and candidate, failed checks, linked runs, retried cleanup and unrelated work.
- [ ] 2.2 Run the full unit suite, strict OpenSpec validation, whitespace checks and independent feature verification. Keep fixtures separate from actual delivery evidence.
