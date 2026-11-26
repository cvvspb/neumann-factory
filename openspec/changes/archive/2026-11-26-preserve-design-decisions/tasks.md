## 1. Extend the existing instructions

- [x] 1.1 Integrate decision accounting and the confirmed no-change exit into Designer acceptance and the change workflow.
- [x] 1.2 Clarify the Coordinator's delivery and escalation instructions. Preserve delegated choices and independent work.

## 2. Verify delivery

- [x] 2.1 Strictly validate the OpenSpec change and check the prior change for drift.
- [x] 2.2 Have a fresh Verifier exercise the scenarios against the original decisions, including a resulting handoff and the existing failed-check diagnostic. Report the evidence and its limits.

## Delivery evidence

The three binding files were strictly validated and committed at `d2866f1` before dispatch. A fresh Builder delivered the role and workflow edits at `7ce44a0`. The factory verified the result in an attached checkout whose sole additional file was its local project configuration.

- **Design handoff.** In a plain Markdown project, a Designer found that the draft omitted the agreed live-update deferral and corrected it before the scripted user accepted. Given only the opening and its revision-bound document, the fresh Verifier recovered the required browser dashboard, delegated layout and deferred live updates. It then compared its answer with the original brief.
- **Solved question.** A second Designer demonstrated the existing `resume` handoff on an actual failed check, `response-contract`, and ended the conversation when the scripted user confirmed. The project revision, working tree, run list and run state matched their pre-conversation values.
- **Delivery decisions.** The Verifier exercised a cheaper alternative to a required dashboard, a delegated interface, an out-of-scope migration and an in-scope cutover that would cause avoidable rework. It produced handoff or escalation messages for each. These were tabletop decisions. The product conversations used scripted replies.

All five captured checks passed, including 24 helper tests, strict OpenSpec validation, the comparison with the earlier change, the delivery tree comparison and the existing-run diagnostic. The factory completed run `preserve-design-decisions` with a passing verifier report. The run's local evidence includes the actual handoff, blind readback and Verifier report.
