# Evidence validation boundary

## Two read-only operations

Two functions in the helper can share a private lookup for the active
Verifier report. Both take the existing run directory and loaded state.
Delivery can choose the exact names and Python representation.

- `find_integrity_problems(run, state) -> list[str]` returns all evidence diagnostics
  in order. Inspect every recorded output of every check marked eligible,
  including earlier passes and optional checks, then the active Verifier
  report if present. An absent approval is normal during a run.
- `validate_for_completion(run, state) -> None` requires an active report.
  Check its linked session when present, recheck its hash and validate its
  shape, verdict, omissions, Candidate, accepted inputs, required set and references.
  Select the last recorded result per required check before testing eligibility.
  Preserve the order of missing checks, exact evidence IDs, then each result’s
  success, freshness and output checks. Return on success or raise `Refused`
  at the first rule violation.

Keep active report lookup inside Evidence. Reuse the existing session,
report shape and artefact helpers. Preserve repeated reads and exception
types. Caching the integrity scan would change what completion can detect.

## Call sites

`mismatches()` appends the integrity findings after input, checkout,
snapshot and assignment problems. `gate()` still rejects the combined
mismatches first, then checks Coordinator settings, checkout cleanliness
and unfinished work before asking Evidence to validate completion.

`complete()` retains phase checks and recovery. A refusal during verification
blocks the run. Rechecking a completed run still validates evidence without
rewriting the record. Locking, persistence and tracing stay with the callers.

## Review criterion

Trace how a superseded citation is detected. If either caller must locate
the active report, select results for comparison, interpret report fields
or sequence individual evidence rules, the extraction is incomplete.
