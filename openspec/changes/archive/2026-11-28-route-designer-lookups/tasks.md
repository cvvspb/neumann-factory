## 1. Update the Designer instructions

- [x] 1.1 Replace the contradictory lookup guidance with the routing rule, the worker brief and the expected research return. Preserve the existing interview and handoff behaviour.
- [x] 1.2 Read the candidate role alongside both skills. Remove the repeated question-grouping and fact-finding instructions, scope skill use explicitly and preserve the early-draft trigger.

## 2. Verify

- [x] 2.1 Prepare both cases, scripted replies and expected outcomes, including an open secondary choice in the export case. Use the pre-change Designer as the baseline and the proposed instructions as the candidate.
- [x] 2.2 Run both versions with the scripted user. Record decisions, draft timing, dispatches and context measurements from the actual sessions, alongside total usage and elapsed time where available.
- [x] 2.3 Have the Verifier grade the evidence against `design.md`, report the paired verdict and its limits, and strictly validate the change. Close NF-1 and NF-2 once delivery is verified.

## Verification record

A fresh Verifier passed the delivered instructions on candidate `bcc1719`. On the failed-check case, both Designers went directly to the handoff, identified `ledger-balance` and closed after confirmation. Neither dispatched a worker. On the first export pair, both delegated, raised the independent filename question, established that the table exported one filtered page while scheduled delivery followed all cursors, and asked the user which behaviour they wanted. Both drafted the 25-overdue-invoice example before the next reply and respected the user’s pause. The candidate recorded the filename as an open choice. The baseline described it as undecided but deferred outside the change.

The original export pair showed no saving in research output entering the candidate Designer chat. On the single repeat, the script mistook a baseline filename question mentioning two CSV names for a question about which rows to export. It gave the success example early and paused before the worker returned. The candidate repeat drafted with the filename open. The unequal reply sequence prevents a comparison of efficiency or decision quality on the repeat. These sessions verify the routing and drafting behaviour. A cost or speed advantage remains unestablished.

The Verifier also inspected the fallback for hosts without a worker and the follow-up rule for incomplete evidence. Neither condition occurred in the live cases.

| Interview | Designer research bytes | Worker research bytes | Designer role and skill bytes | Elapsed |
| --- | ---: | ---: | ---: | ---: |
| Failed check, baseline | 4,256 | 0 | 6,577 | 44.5 s |
| Failed check, candidate | 4,235 | 0 | 7,738 | 32.7 s |
| Exports, baseline | 2,357 | 4,392 | 9,923 | 95.3 s |
| Exports, candidate | 2,586 | 3,836 | 7,738 | 96.9 s |
| Exports repeat, baseline | 3,165 | 3,739 | 6,577 | 45.5 s |
| Exports repeat, candidate | 3,078 | 3,767 | 7,738 | 88.1 s |

The research columns count recorded shell output through interview closure, excluding draft output. The Designer column includes worker reports delivered into the interview. The worker column counts output from the worker’s own investigation. Skill and role reads are shown separately. The host did not expose exact context counts or total model tokens. Elapsed time runs from the opening to closure and includes worker waits.

The interviews used fresh Codex sessions, the same host settings, identical target fixtures within each pair and a fixed current-reply script. The repeat reversed the order. The local run retains the expectations, transcript, commands and outputs, worker returns, draft snapshots and measurements under `.agent/runs/route-designer-lookups/artifacts/designer-comparison/`.

The Factory completed the independent review and captured 32 passing unit tests plus strict validation of all six active OpenSpec items on candidate `bcc1719`.
