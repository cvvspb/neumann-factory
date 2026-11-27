# Review and implementation decisions

The independent pre-implementation review completed in Claude Code 2.1.246 in a fresh
session. Runtime usage metadata identifies
the reviewing model as `claude-opus-5`; the reviewer itself said its exact model
was unknown. The runtime also reports a small Haiku auxiliary call. This is a
real Opus review, not the earlier substitute review in the supplied plan.

Only the original constraints, latest naming correction and plan sections 1–12
were supplied. Section 13 (previous review/author response) and this conversation
were withheld. Tools and persisted session history were disabled. Initial attempts
could not access macOS credentials; normal credential access resolved that. One
authenticated attempt returned a tool-shaped fragment, not a review; the successful
retry used an explicit review-only system prompt. Raw local records are retained
under `.agent/runs/implementation/reviews/` and are not published.

Must-fix disposition:

| Finding | Minimal resolution |
| --- | --- |
| Ambiguous check ownership | Coordinator alone invokes state-changing helper commands, including `check`; verifier inspects captured results or asks coordinator for another check. A checkout-wide OS lock serializes helper writes. Multiwriter/CAS is unnecessary under this explicit single-coordinator contract. |
| Test byproducts make candidate dirty | Normal Git ignores apply. Unignored byproducts make checks diagnostic; report paths, fix project ignore rules deliberately, commit and recheck. Never ignore arbitrary files automatically. |
| Candidate commit policy | Coordinator commits only assignment files; never stages unrelated work. A dirty checkout blocks completion; use a new run in a clean checkout/fixture when needed. |
| Undefined fingerprint | SHA-256 of canonical UTF-8 JSON (`sort_keys=True`, compact separators, ASCII escaping) containing pinned framework revision and sorted `[role, relative_path, sha256(bytes)]` entries. Required-check selection is compared separately. |
| Budget reset loophole | Two repairs per assignment by default; four per run maximum. A distinct, materially revised assignment needs a recorded reason; it cannot reset the run ceiling. Reaching it stops blocked for a human scope decision. |
| Resume mutability | `resume` never writes run.json; it only reports current facts and regenerates the derived handoff. |
| Checkout-local records | Switching checkout means a new run; record the previous run as a reference. No automatic migration/lookup. |
| Git fixture identity | Explicit local identity and main branch; no global Git config or network needed. |
| Uncheckable demonstrations | Fresh resume must return outcome, completed work, check outcome/eligibility, blockers and next action. Demo records distinguish live sessions from automated fixtures. |

Accepted simplifications: flat standard-library helper; runtime launch recipes in
Markdown; explicit run ID; generated handoff warning; idempotent exact ignore rule;
process-group termination on timeout; observer reads existing history and named
artifacts, with no indexing service or schema framework.

Retained deliberately: explicit `cancelled` phase from the agreed plan; snapshot
hashes to detect altered evidence; the baseline plan outside `.agent/`. At the time of
review, the README held operating instructions and the project documents held
the requirements. Those instructions now live in the
[operating guide](OPERATING_GUIDE.md). Observer reports are opaque advisory artifacts, never mechanically promoted into policy.

The gate establishes evidence consistency, not requirement completeness, verifier
judgement quality, model independence or resistance to adversarial local edits.

## Fresh implementation verification

A separate fresh Codex verifier inspected the helper and risk tests without the
author conversation. It reproduced one blocking recovery bug: after a coordinator
was killed, cancellation could leave a live check marked `running` while allowing
a replacement run. The correction requires explicit confirmation that workers and
descendants stopped before such cancellation, records the outcome as interrupted,
and refuses replacement while any previous check is still running. The verifier
reproduced the corrected refusal and acknowledgment paths in a temporary fixture,
including unrelated document drift; no additional must-fix issue was established.

The full risk suite also exercises actual coordinator death, refusal to cancel
or replace prematurely, explicit reconciliation and eventual replacement. Raw
findings and the targeted recheck are retained in the ignored implementation
review record. This was implementation verification, not a repeat design review.
Exact Codex model identity is unknown. An inconsistent old terminal record that
still says `running` requires explicit inspection; no legacy migration tool ships.
