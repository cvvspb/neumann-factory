## Diagnostic ownership

The Verifier chooses, prepares and runs focused diagnostics where practical.
It can select an existing test, write a temporary test or use a substitute
that still exercises the behavior at issue. It works against the exact pinned
candidate, using temporary files or an isolated copy when needed to preserve
the checkout and shared evidence. It records what ran, what the result means
and any limits on what it demonstrates.

A failed test launch is evidence about that route. The Verifier follows a
practical alternative when one is available within the review's authority and
constraints. When a dependency, access boundary or unavailable environment
blocks further meaningful work, the Verifier records what it tried, the
observed blocker and the smallest prerequisite needed to proceed. Escalation
asks for help with that prerequisite. The Coordinator can arrange authorized
access or a project decision, and the Verifier resumes or rechecks the
diagnostic and owns the verdict. Any change to configured checks uses the
existing agreement and integration procedure.

## Verdicts use evidence for the agreed outcome

A requirement is core to the delivery when leaving it unconfirmed prevents
establishing the accepted outcome. This includes relevant behavior that the
agreement requires preserving. The Verifier ties that judgment to the
accepted inputs or relevant pre-change behavior.

A focused execution is preferable where practical. Inspection can establish
a scenario when it follows the applicable path from inputs and state to the
observable result and explains the assumptions and failure paths that matter.
Compilation, an unrelated passing check or the presence of a plausible code
change can establish narrower facts. The findings say what each result
supports and what remains unresolved.

Use the existing `findings` and `omissions`. An unresolved core requirement
has a blocking omission and warrants `inconclusive` when no demonstrated
acceptance failure determines the verdict. If evidence demonstrates an
acceptance failure, report `fail` and retain any unresolved omissions.
Uncertainty about optional coverage can be non-blocking.

Diagnostic work informs Verifier judgment. The configured checks still run
under Coordinator integration and completion still requires eligible captured
results and a qualifying current verdict. The helper validates the existing
report and evidence contract. The Verifier judges what the evidence covers.

## Review example

A CSV export must include all 25 matching rows, even though the page shows
only 20. A green export test with three rows gives no evidence about that
boundary. If the Verifier cannot launch a 25-row test, it looks for another
way to exercise the boundary or traces the export from the active filter
through data retrieval and CSV generation. A trace showing an unconditional
20-row limit supports `fail`. If the trace depends on data retrieval behavior
that the Verifier cannot confirm, the 25-row requirement remains unresolved
and the verdict is `inconclusive`. When the missing prerequisite is a project
test container, the Coordinator handles access and the Verifier runs the
25-row diagnostic once access is available.
