## 1. Recaps and handoffs

- [x] 1.1 Update the shared workflow and delivery examples. Exercise Designer and Architect recaps with Claude Code selected, with a Codex override and with two pending batches. Check that only the named batch receives the user's go.
- [x] 1.2 Carry the decision into the Coordinator opening and review instructions. Exercise a repair, changed recipient, additional data and host denial, checking when a new decision is required.

## 2. Observer notices

- [x] 2.1 After the Observer feedback loop lands, apply the same disclosure to actionable suggestions and their handoffs. Test the Factory selection independently of the consumer and verify that no consumer conversation or evidence enters the review.
- [ ] 2.2 Exercise the documented examples in disposable projects and distinguish fixtures from live sessions. Run all configured checks and strict OpenSpec validation before landing.

Designer and Architect role lookups ran in a disposable Git checkout with
default and Codex override settings. The two-batch recap and decision were
walked through against the shared instructions. Observer tests use temporary
consumer and Factory checkouts and native hook fixtures. A disposable
Verifier fixture exercised scope-preserving repair and a simulated runtime
denial. These exercises did not launch live Designer, Architect, Observer
or Verifier chats.
