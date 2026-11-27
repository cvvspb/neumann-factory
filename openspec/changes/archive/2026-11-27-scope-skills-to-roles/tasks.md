## 1. Integrate the agreed loading rules

- [x] Move the existing installs to a shared Factory location and preserve the upstream revision and licence.
- [x] Declare the Designer's base and conditional skills and have each fresh agent load its own role defaults.
- [x] Support assignment-specific skill references and document the missing-skill behaviour.

## 2. Verify

- [x] Check startup through direct entry, dispatch and fresh-session resume, including the missing-skill scenarios.
- [x] Exercise a task-specific project skill and check that subsequent assignments retain their defaults.
- [x] Inspect supplied prompts and observed file reads during routine direct-to-Coordinator delivery. Record actual sessions separately from fixture checks.
- [x] Validate the delivered change in strict mode.

## Verification record

### Live sessions

Fresh Codex sessions exercised the role instructions in a disposable consumer project. The observed openings and file reads showed the following behaviour.

| Scenario | Observed result |
| --- | --- |
| Direct and dispatched Designer | Read the role, then `grilling`, before inspecting the project. Consulted the glossary for settled terms. |
| Designer resuming a domain question in a fresh session | Read `grilling`, then `domain-modeling` to clarify the relationship between a payment and a waiting ticket. |
| Designer with the interview skill removed | Reported the missing skill and continued the interview from its role instructions. |
| Builder assigned the project's trace-analysis procedure | Opened that skill and identified the wait stage as 15 ms. A later routine assignment in the same checkout used the Builder's empty defaults. |
| Accepted change delivered directly to a Coordinator | The Coordinator, fresh Builder and fresh Verifier completed a queue-label change. Their supplied prompts and observed file reads contained zero Designer skill bodies. |
| Verifier assigned a missing mandatory release procedure | Verified the label independently, recorded the release step as a blocking omission and returned `inconclusive`. |

The run retains the supplied prompts, file-read logs, the consumer run and both review outcomes under `artifacts/role-sessions/`. The live sessions used Codex. Observation covered file contents brought into those sessions through the recording reader.

A fresh Codex Verifier also received the exact default Claude prompt captured by a recording executable. In a saved assignment naming both roles, it opened only the Verifier’s mandatory procedure, reported its absence, and completed the independent review.

### Automated checks

The Factory captured all 32 unit tests and strict OpenSpec validation on repaired implementation commit `3546175`. The Claude launcher tests used a recording executable to check the bytes delivered to the worker, the selected pinned role, preservation of a saved mandatory review procedure, replacement by an explicit per-dispatch brief, and altered-snapshot refusal. All eight files from the previous installation, including the lock and licence, matched the shared installation byte for byte.
