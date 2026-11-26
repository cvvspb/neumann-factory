# One bounded change · v0.2

1. Inspect the checkout and authoritative instructions. Attach project config
   with document references and named argument-array checks with finite timeouts.
   Commit the attachment separately from unrelated work. Use a clean fixture when
   unrelated work prevents an honest committed candidate.
2. `start` a run with an accepted change document, assignment, exclusions and next
   action. All configured checks are mandatory unless a narrower set has a
   recorded scope-based reason. Snapshots are execution evidence, not new specs.
3. `checkpoint --phase building`; launch a fresh builder using the pinned role
   snapshot and assignment. Record its return as a claim. Only the coordinator
   writes run state. Preserve identifiable session metadata; otherwise unknown.
4. Integrate and commit. `resume` compares the actual checkout with the run.
   `checkpoint --reconcile` explicitly accepts changed candidate/inputs with a
   reason, preserves old evidence and invalidates its eligibility. Diagnose any
   unfinished check and confirm its process has stopped before acknowledging it.
5. `checkpoint --phase verifying`, run all required `check` commands, and launch
   a fresh verifier against the candidate and authoritative inputs. Save its JSON
   through `checkpoint --report-kind verifier --report ...`.
6. On failure/inconclusive evidence, `checkpoint --repair` starts a repair cycle.
   Default budget: two per assignment and four per run including revised
   assignments. The run ceiling cannot be reset; reaching it needs a human scope
   decision. Repeated failure/conflicting evidence can
   trigger the advisory observer. At the limit, stop blocked. A materially changed
   assignment requires an explicit recorded reason to reset the budget. Observer
   advice never resets it. Repair, reconcile, recheck and obtain a new verifier.
7. `complete` validates candidate, inputs, required checks, output/report hashes
   and the verifier verdict. Stop after acceptance. If blocked, save evidence,
   blocker and next action. `checkpoint --phase cancelled` records cancellation;
   reconcile any surviving worker before replacement work.

At any pause, checkpoint completed work and next action. A fresh coordinator reads
`resume`, handoff, applicable instructions and canonical documents. It must not
automatically replay commands or trust stale completion. `run.json` is the sole
operational authority; `handoff.md` is a regenerated view. Checks are trusted local
commands, not a security sandbox. Ignored output is local and needs explicit backup.
