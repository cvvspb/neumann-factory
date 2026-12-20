## Module boundaries

| Module | Responsibility |
| --- | --- |
| `role.py` | Resolve saved runtime, model and effort and supply pinned role instructions. |
| `run.py` | Own reservation, checkout and Builder locking, continuation, replacement, settlement and registration. |
| `session.py` | Build the pinned opening, run and capture the local process, and persist the invocation outcome and artifact hashes. |
| `codex.py` and `claude.py` | Build the installed CLI command and interpret its terminal outcome, session identity and available settings observations. |
| `evidence.py` | Validate role reports and captured checks and determine whether the current report and evidence qualify for completion. |

Run reserves the invocation, calls capture without holding the checkout lock
for the worker's lifetime, and reconciles against the originating run under the
lock. Preserve the Builder lock while the Builder can still write to the
checkout. Keep startup and return revalidation. The launchers receive the
prepared opening, checkout, saved settings and an optional exact conversation
ID. The shared lifecycle owns state transitions and fallback decisions. Keep
the runtime selection concrete for the two installed CLIs. Keep the helper and
modules standard-library only.

A known successful terminal turn can leave a missing or invalid report. Report
validation and the eligibility of the conversation for follow-up are separate
decisions. A focused correction may continue a known conversation after its
latest turn has a trustworthy terminal outcome. An unresolved or abandoned
turn prevents reuse of that conversation. Keep the Builder lock and the
durable unsettled invocation record so a launcher interruption cannot make the
checkout eligible for integration ahead of settlement.

A definite refusal to resume before a turn starts is recorded on that
invocation. Fallback uses the saved settings and a new invocation ID, opening
and report path. An explicit Builder or Verifier role requests a fresh
conversation. Each fresh Verifier receives the initial review opening.
An advisory Observer starts fresh for each question.

## File ownership

~~~text
.agent/runs/<run-id>/
├── run.json
├── handoff.md
├── inputs/
├── assignments/
├── artifacts/
│   ├── builder-<invocation-id>/
│   │   ├── prompt.md
│   │   ├── invocation.json
│   │   ├── stdout.jsonl
│   │   ├── stderr.log
│   │   └── report.json
│   └── verifier-<invocation-id>/      same per-invocation files
└── checks/
    └── check-<execution-id>/
        ├── stdout
        └── stderr
~~~

An Observer uses `artifacts/observer-<invocation-id>/`. Retain other applicable
capture files, including the local review diff and lifecycle events. The
Coordinator owns shared run state through the helper. Factory allocates the
invocation directory, prepares the opening and assigns the report path.
The worker creates and writes the report at that path. It can revise the content
before the turn ends. Factory registers the original bytes at that same path,
with an integrity hash and a reference to the invocation. Every subsequent
invocation has its own path. The assigned file is the sole stored report.
Factory detects a changed or missing report using its recorded identity and
hash. It keeps the invocation record and available evidence without creating
a backup copy or reconstructing lost bytes. Runtime output remains available
as diagnostics and launch evidence. Chat text and stdout do not substitute
for the report file.

The Builder report is one JSON object with `invocation_id` and a summary of the
work, changes, checks performed, requirement references and unresolved issues.
Use the role's existing reporting duties when specifying those fields. The
Verifier retains its existing JSON verdict fields, including `review_id` and
the current check evidence IDs, and follows its existing findings guidance.
The advisory Observer adds `invocation_id` to its existing diagnostic content.
A worker's report remains a claim. Only `integrate` captures authoritative
configured checks for the pinned candidate. The Verifier opening maps the
configured check names to their latest execution IDs and output paths.

Runtime permissions and host approvals govern the assigned path and any other
access. The role constrains which files the worker is authorised to change.
Assignment of an output path supplies no OS-level write guarantee. Preserve
ordinary Claude Code startup, the existing review consent rules and optional
tracing. Recovery and abandonment are local operations on delivery records.

## Terminal outcome and settlement

A terminal capture records the launch context, process outcome, available
runtime identity and observations, and report identity when present before
registration. A valid report requires a successful outcome attributable to
its invocation, the current run context and no runtime-reported settings mismatch.
Missing settings observations stay unknown.
Keep missing, malformed, failed, mismatched and stale results inspectable.
A newer pending review makes any earlier pass ineligible for completion.
Coordinator takeover changes ownership and leaves the newer review pending.
The new Coordinator must reconcile that invocation before proceeding with
verification. The earlier pass stays ineligible during reconciliation.
An invalid or abandoned review leaves the earlier pass ineligible, even for
the same candidate and check executions. Completion checks the registered
report hash before using the verdict.

Recover by exact invocation ID. Reread the finished capture and check the
original report bytes and current ownership before first registration.
Recovery settles a trustworthy terminal capture by registering an eligible
report or recording a failed handoff. A current Coordinator can settle a
stale capture after takeover while preserving the subsequent decision.
Repeated recovery returns the recorded outcome without duplicating
registration or changing a later decision. A report file by itself supplies
no terminal evidence. When no trustworthy terminal outcome is recoverable,
abandonment records the Coordinator's confirmation that the worker has
stopped and its effects have been accounted for. A late return stays
ineligible.

An unresolved Builder prevents candidate adoption. A recorded terminal failure,
including a missing or invalid report, or an explicit abandonment settles the
Builder once the worker can no longer edit. The Coordinator may integrate
reviewed committed work in that state. Record the failed handoff with the
integration. Direct Coordinator work needs no Builder report. Retries on the
existing clean verification pin need no new Builder turn.

## Cutover example and evidence

The Coordinator dispatches B1, integrates its reviewed work and captures C1.
V1 reports a failure against C1. After repair, B2 continues the Builder
conversation and writes a new report. The Coordinator integrates the repair,
captures C2 and obtains a new verdict from V2. Registration is interrupted
after the terminal capture lands on disk. Recovery registers V2's existing
report, which cites C2. Completion checks C2 and V2. B1, V1 and B2 remain in
the run with their original evidence.

Use Factory revision `740742755ec69a6d1bb3ee5b7986a2594e794dfd` as the pinned
native Codex baseline for Django 11400. Run both arms at `gpt-5.6-luna` medium
with the same qualified Codex CLI and frozen case. Keep the current evaluator's
independent checks for worker settings, deadline accounting, isolation and
grading. Record report fidelity, recovery and grade outcomes separately.
