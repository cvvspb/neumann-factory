# Local v0.2 demonstration

On 9 November 2026 the framework was exercised in a separate local Git fixture.

## Actual routes exercised

All four pilot roles use actual native Codex fresh sessions with
`fork_turns: "none"`, not model mocks or prompt-only recipes. Exact Codex model
identities were not exposed and are recorded as `unknown`.

| Role | Observed work |
| --- | --- |
| Builder | Changed only the assigned function and tests; returned a labelled diagnostic report. |
| Observer | Investigated the refused check from requirements, history, Git and original outputs before reading builder claims; identified stale candidate evidence. |
| Fresh coordinator resume | Reconstructed the bounded task from root/run pointers, accepted explicit reconciliation, preserved old evidence and captured the required fresh check. |
| Verifier | Established expected evidence first, inspected R1–R3, actual code/tests and original captured hashes; returned pass without reading builder/observer conclusions. |

The fixture's canonical `docs/requirements.md` defines R1–R3: lowercase and
normalize whitespace, handle empty input and preserve punctuation. The builder
implemented the one-function change and expanded the unit suite from one to
eight tests. The parent coordinator committed only the assigned files.

The initial captured pass belongs to the pilot baseline.
After the implementation commit, `resume` reported candidate drift and
`check` refused with exit 2 before rerunning anything. The observer recommended
explicit reconciliation followed by fresh checks and verification. It did not
change code, requirements or policy. One known-case finding is not calibration.

The fresh coordinator used the reviewed recovery fix, invalidated the old pass,
retained its outputs and captured a new check. Eight tests passed on the same
clean committed candidate before and after execution.

The verifier reported `pass` with no blocking omissions. Its one nonblocking
omission states that it inspected the required captured checks rather than asking
for an additional command, and did not certify the whole framework. The parent
imported its original bytes and invoked `complete`.
The gate returned `phase: complete`; a subsequent `resume` reported no mismatches,
unfinished checks or blockers. No further pilot work remains.

## Evidence locations

The fixture's ignored `.agent/runs/live-demo/` contains:

- `run.json`: operational state, sessions, required checks and compact history.
- `inputs/` and `assignments/`: pinned instructions, configuration, canonical input
  snapshots and the bounded assignment.
- `artifacts/`: actual stdout/stderr, stale-check refusal, builder claim and fresh
  coordinator reconstruction.
- `reviews/`: advisory observer return and fresh verifier report.
- `handoff.md`: generated current view and next action.

The framework's ignored `.agent/runs/implementation/` holds bootstrap review and
test artifacts. Those implementation review records are distinct from the
helper-managed live pilot. The Opus review disposition and code-review correction
are documented in [REVIEW.md](REVIEW.md).

## Automated checks and remaining attachment

The focused temporary-Git suite exercises two independent project attachments,
idempotent init, document/config preservation, single-run isolation, reconstructed
handoffs, readonly resume, changed inputs, required-check selection, modified
outputs/reports, failed/missing/inconclusive evidence, dirty checks, earlier
candidates, timeout descendant cleanup, actual coordinator death, cancellation
safety and bounded repairs. These are executed fixture checks, not agent sessions.
The suite contains 15 tests. The final release-commit capture, exit status,
before/after Git identity and output hash are in the framework's ignored
`.agent/runs/implementation/artifacts/final-verification.json` and `unit-tests.log`.

At the time of the demonstration, the README included a separate Codex CLI launch
recipe, checked against installed help. That recipe is now in the
[operating guide](OPERATING_GUIDE.md#worker-sessions-in-the-installed-runtime).
The demonstration itself used native fresh sessions.

To attach a real product: choose a clean authorized checkout, populate the template
with that project's actual canonical requirement/decision/lesson/instruction files
and appropriate checks, run `init`, inspect and commit only the attachment files,
then start a new bounded run. Do not copy fixture requirements or invent OpenSpec
paths.

This demonstration establishes a usable local workflow and evidence consistency.
It does not establish broad observer reliability, verifier independence, security
against malicious local edits, environment reproducibility or remote persistence.

## Follow-up exercise with continued Codex sessions

On 19 December 2026, a separate temporary Git project used two live Codex
CLI threads, one Builder and one read-only Verifier. The task was to return
all strictly positive balances in input order, including duplicates.
Integration deliberately introduced a two-result cap after the Builder
returned. The single configured check passed because its input contained
only one positive balance. The Verifier caught the missing third result in
the accepted example and returned `fail`. The helper refused completion.

After repair began, the original Builder inspected the integrated checkout,
reproduced the truncation and removed just the cap. The original Verifier
reviewed the new commit and new check evidence and returned `pass`.
The helper completed the run. Both roles retained their respective thread
IDs. Each turn had its own return ID and all four original reports were
preserved byte for byte. Earlier returns were refused after repair. Importing
the final review twice returned the same report ID.

The CLI was asked for `gpt-6.2-sol` at high effort. The returned events
identified the threads and did not establish the exact model used.
Automated tests exercised Claude Code continuation and fallback with a
simulated executable. This exercise used no live Claude Code session.
