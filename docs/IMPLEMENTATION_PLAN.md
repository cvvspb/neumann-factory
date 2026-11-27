> Implementation baseline for **Neumann Factory**, code name `neumann-factory`, v0.2.
> v0.2 is the first implemented version; it names the plan iteration, not a missing feature set.
> The supplied plan is retained below with names updated. The current user request
> overrides embedded historical prompts. See the [operating guide](OPERATING_GUIDE.md)
> for current behaviour and commands. Implementation decisions and review disposition are in REVIEW.md.
> Sections 10–13 describe the earlier review context. A real Opus review has now
> completed; do not repeat it merely because the historical prompt says to.

# Neumann Factory Implementation Plan

Date: 9 November 2026

## 1. Objective and agreed constraints

Build a small reusable framework for coordinating software changes across projects. Keep one convenient user-facing coordinator conversation, while allowing builders, verifiers and observers to work in fresh contexts. A fresh coordinator must be able to resume useful work from files and the actual repository state.

The user wants quick, demonstrable gains: less manual steering, reliable continuity, credible verification and retained understanding of important decisions. Implement the smallest useful version, then stop. Keep the framework independent of its consumer projects.

Agreed decisions:

- Use a separate Git repository for framework instructions, procedures and helper code. Working name: `neumann-factory`.
- Store execution records in a gitignored subdirectory of each target project: `.agent/runs/`.
- Keep `.agent/` lightweight: configuration and links to authoritative project documents such as OpenSpec, architecture decisions and lessons. Do not create a second specification, roadmap or decisions ledger there.
- Reuse the existing agent runtime for launching sessions and calling tools. Do not build a scheduler, model gateway or autonomous hosting service in v0.2.
- Prefer versioned Markdown instructions and a small Python standard-library helper. Use another language only if the implementation environment provides a concrete reason; do not add a stack-selection exercise.
- Make uncertainty and missing evidence visible. Never describe a simulated review or test as an actual model session or executed test.
- Do not assume access to the previous conversation, a particular product checkout, a particular model, hidden model reasoning or a particular runtime API.

This plan is the implementation scope. Existing repository instructions must still be read. Routine implementation decisions should be resolved without another planning-approval cycle. Escalate consequential unresolved product or access decisions, and continue independent work where possible.

## 2. Highest-value v0.2 deliverables

| Priority | Deliverable | Immediate benefit |
| --- | --- | --- |
| 1 | Versioned role instructions and one change workflow | Consistent behaviour across projects; reviewable and reversible process changes |
| 2 | Project document references, run state and generated handoff | Resume without reconstructing the whole conversation |
| 3 | Fresh verifier with evidence tied to the candidate revision | Fewer unsupported completion claims and stale test results |
| 4 | Bounded repair loop and an on-demand observer prompt | Detect repetitive or misdirected work without a permanent extra agent |
| 5 | One real end-to-end pilot and a second-project attachment check | Demonstrate usability and reuse before expanding the framework |

The observer is advisory in v0.2. Automatic process modification, broad trace ingestion and sophisticated evaluation infrastructure belong on the TODO list.

## 3. Discovery and repository setup

Keep discovery brief and implementation-oriented:

1. Read applicable `AGENTS.md` and repository instructions. Inspect the available coding runtime, fresh-session facilities and filesystem access.
2. Locate an existing `neumann-factory` repository if the user supplied one. Otherwise create a separate local Git repository in a suitable writable location; do not initialise it inside a product repository or overwrite an unrelated directory. Remote creation and publication are not part of this plan.
3. Identify the intended pilot project if it is available. Inspect its authoritative documentation and existing pipeline before adding integration. If no product project is available, use a small local Git fixture and document the remaining real-project attachment step.
4. Use one installed runtime for the pilot. A runtime-specific launch recipe is sufficient. Do not implement multiple providers or a plugin framework.

Suggested framework contents:

| Path | Purpose |
| --- | --- |
| `README.md` | Installation, attachment, workflow, pause/resume and a short worked example |
| `AGENTS.md` | Concise instructions for agents maintaining this framework |
| `roles/coordinator.md` | Own scope, task delegation, integration, state and user-facing reporting |
| `roles/builder.md` | Implement a bounded assignment; return changes, checks and uncertainties |
| `roles/verifier.md` | Independently assess the candidate against authoritative requirements |
| `roles/observer.md` | Diagnose a stalled or contradictory process from evidence |
| `workflows/change.md` | One documented workflow, its stopping conditions and authority boundaries |
| `templates/project.json` | Minimal project configuration with documentation references |
| `neumann-factory` | Small command-line helpers for run files, evidence and handoff |
| `tests/` | Focused tests and tiny Git fixtures for state/evidence risks |
| `docs/IMPLEMENTATION_PLAN.md` | This agreed plan, updated only for justified implementation decisions |
| `TODO.md` | Deferred additions, with a concrete trigger for reconsidering each |

Keep validation in ordinary code initially. Avoid a separate schema framework, workflow language, adapter hierarchy or packaging/publishing pipeline unless one is necessary to make the pilot work.

## 4. Project integration and storage

### 4.1 Tracked project files

Use `.agent/project.json` for:

- A stable project ID, independent of the checkout path.
- A pinned framework Git revision or release reference.
- Relative paths to existing requirement, architecture, decision and lesson documents.
- Named verification commands, represented as argument arrays with explicit working directories and finite timeouts.
- The project's permitted execution scope and escalation rules, or references to existing documents defining them.

An optional `.agent/README.md` may be a short document index and entry-point instruction. It must not become another specification. Existing `AGENTS.md` can link to this integration; preserve its unrelated instructions.

For a project using OpenSpec, reference its actual documents after inspection. Do not invent the paths or parse all OpenSpec semantics. A generic list of document references is enough for v0.2. If a required decision or lesson needs writing, use its existing authoritative destination; if none exists, establish one clearly named canonical document in the project's normal documentation area.

Example configuration using illustrative paths:

```json
{
  "format_version": 1,
  "project_id": "example-project",
  "framework_ref": "<committed-framework-revision>",
  "documents": {
    "requirements": ["docs/requirements.md"],
    "architecture": ["docs/architecture.md"],
    "decisions": ["docs/decisions.md"],
    "lessons": []
  },
  "checks": [
    {"id": "unit", "argv": ["python3", "-m", "unittest"], "cwd": ".", "timeout_seconds": 300}
  ]
}
```

Pass machine-specific framework and checkout locations through explicit command arguments or local configuration. Avoid committing absolute paths from one person's machine.

### 4.2 Ignored execution files

Add `/.agent/runs/` to the target project's ignore rules without disturbing existing entries. Confirm that run artefacts are ignored and `.agent/project.json` remains trackable. Never silently untrack or delete existing user files.

Each run lives in `.agent/runs/<run-id>/`:

| Path | Purpose and authority |
| --- | --- |
| `run.json` | Authoritative operational state and a compact history of state changes |
| `inputs/` | Immutable snapshots of the effective configuration, selected framework instructions and accepted document inputs |
| `assignments/` | Bounded worker instructions, with source references and attempt identifiers |
| `artifacts/` | Captured checks, output, patches or other evidence |
| `reviews/` | Verifier and observer reports, separate from builder claims |
| `handoff.md` | Generated current view, with evidence links and the next action |

Input copies are evidence snapshots, not editable project specifications. They record what an agent was given. Canonical documents retain authority; changes to them require explicit reconciliation before the run continues. A reconciled revision gets a new snapshot; preserve earlier snapshots and their evidence.

Use one operational JSON record and an atomic replacement for updates. Keep its small history within that same record. Do not build an event-sourced system with independently writable events, checkpoints and status files in v0.2. Large outputs stay in artefacts and are referenced by relative path.

Runs are local to the project checkout. Git ignore does not provide backup: document how users can retain or copy these records. Do not add remote storage now. Every helper receives an explicit project root; do not infer the authoritative run directory from a worker's current directory. Custom worktree orchestration is deferred.

## 5. Minimal operational contract

### 5.1 Run record

Record only what is needed to resume and verify:

- Format version; project, change and run IDs; creation/update times.
- Framework revision and hashes of the effective instruction snapshots.
- Canonical document paths and input hashes, including the accepted change description and effective project configuration. Derive an accepted-input fingerprint from these selected inputs and the framework revision.
- The IDs of the required checks selected at run creation. Default to all configured checks; any narrower selection needs an explicit recorded reason consistent with the accepted change scope. Every selected check is mandatory for completion.
- Starting project commit, current candidate commit and whether uncommitted work exists.
- Current phase, current assignment/attempt, relevant session IDs when available, repair count, blockers and next action.
- Captured check artefact references and verifier/observer report references.
- A compact history of major transitions and why they happened.
- Model/runtime identifiers when actually observable; otherwise record `unknown`.

Suggested phases are `ready`, `building`, `verifying`, `blocked`, `complete` and `cancelled`. A failed verification can return to `building` within the repair limit. Treat interrupted execution as requiring reconciliation; do not infer success from an absent worker or rerun external actions blindly. Explicit cancellation records why work stopped and preserves its records; reconcile any surviving worker before starting replacement work.

For v0.2, allow one active coordinator and one active run per project checkout. Default to one builder at a time. Independent research or review can still use separate sessions. The coordinator is the sole writer of shared operational state through the helper; workers write isolated artefacts and return results.

### 5.2 Thin helper commands

Implement a small interface with these capabilities; exact command spelling may be simplified:

| Capability | Required behaviour |
| --- | --- |
| `init` | Attach configuration and document references safely; establish the ignore rule; preserve existing files |
| `start` | Create a run, resolve the framework version and document references, capture relevant inputs and generate the initial handoff |
| `checkpoint` | Validate a state change or explicit reconciliation, record its reason/artefacts, atomically save state and regenerate the handoff |
| `check` | Record the check as running, execute a configured argument array with a finite timeout, then capture its actual terminal outcome, outputs and candidate identity |
| `resume` | Compare saved and actual state, flag changed inputs and unfinished checks, and produce the next justified action without automatically replaying commands |
| `complete` | Refuse completion unless the required evidence and passing verifier report match the current candidate and current accepted inputs |

Use existing runtime tools for launching builders and reviewers. These commands manage records; they are not a new agent runtime. A command may combine capabilities if that keeps the implementation simpler and the responsibilities clear.

Use committed framework definitions for the run's pinned version. Read the selected files from that revision and snapshot them. If required changes exist only in the working tree, explain that they must be committed or an existing revision selected; do not silently mix versions or commit unrelated changes.

For straightforward evidence binding, completion in v0.2 requires a clean committed project candidate. A completion-eligible check must begin and finish on the same clean committed candidate. Work-in-progress checks can run on dirty code, but are diagnostic only and cannot satisfy the gate even if the tree becomes clean later. Record HEAD and working-tree status before and after execution. Refuse completion if candidate code, relevant document inputs, effective configuration or required evidence changed after verification. Ignored execution output is excluded by normal Git rules. Do not reset, clean or automatically stage a user's unrelated work to satisfy this condition. If unrelated work prevents an appropriate clean pilot, use an available clean checkout or the fixture and explain the limitation.

Each check record includes its command, timestamps, outcome, exit status when available, candidate revision, accepted-input fingerprint, output paths and output hashes. Record whether it is eligible for completion. Finalise a check only after collecting its terminal outcome. Timeout, interruption, incomplete capture and unavailable commands cannot count as success. Use ordinary runtime or standard-library timeout/cancellation facilities; a running record left behind by interruption is unfinished until reconciled. Never classify narrative assertions as tool-captured results.

Use a small machine-readable verifier report with `format_version`, `verdict`, `candidate_commit`, `accepted_input_fingerprint`, `required_check_ids`, `evidence_ids`, requirement references and `omissions`. Missing mandatory fields or an acceptance-blocking omission prevents a pass. Hash check outputs and final report bytes when recording them, and verify those identities at completion. `complete` checks that every required check passed on the verified candidate and input fingerprint, that hashes still match, and that the report verdict is `pass`.

If candidate code, accepted inputs or the required-check set changes, `resume` flags the mismatch. The coordinator uses `checkpoint` to explicitly record the accepted reconciliation, its reason and any new snapshots. Keep old evidence for inspection, but invalidate its eligibility; obtain the necessary new checks and verifier report. This is one path in the existing helper, not a separate recovery subsystem.

Mechanical completion checks establish evidence consistency. They do not prove that requirements are complete or that the verifier's judgement is correct.

## 6. The working procedure

### Coordinator

1. Read authoritative project instructions and the accepted change documents. Resolve material ambiguity before delegating dependent work; do not create a parallel spec.
2. Start a bounded run. State the intended outcome, acceptance evidence, invariants, exclusions and decisions that require the user. Reference their canonical sources.
3. Give the builder only the relevant source pointers, assignment and execution boundaries. Keep the main conversation focused on decisions, outcomes and exceptions.
4. Persist the builder's return as an explicitly labelled agent report, collect actual check results, and obtain a fresh verifier session against the integrated committed candidate.
5. Allow ordinary repairs within scope. Start with at most two repair cycles per bounded assignment; this is an initial configurable policy, not a universal model limit. A materially revised assignment may receive a new budget only with its reason recorded. Invoking the observer does not reset the budget.
6. Invoke the observer when the same issue persists, evidence conflicts or progress appears inconsistent. Apply only justified corrections within the existing scope. Surface consequential semantic, architectural or irreversible decisions.
7. Complete through the helper. Present the runnable outcome, important changed responsibilities/interfaces, verification evidence, remaining limitations and next decision.

### Builder and verifier

The builder implements the bounded assignment and may add or repair ordinary tests. It must not weaken accepted behaviour or acceptance criteria to obtain a pass.

The verifier starts fresh with authoritative requirements and the actual candidate. It identifies expected evidence before reading the builder's conclusion. It checks the relevant integrated behaviour, runs or inspects captured checks, and returns `pass`, `fail` or `inconclusive`, with candidate revision, requirement references, evidence and omissions. It returns repair findings to the coordinator rather than modifying product code or weakening criteria during verification. A separate session is useful separation, not a guarantee of independent reasoning.

A runtime lacking native subagents can use a documented manual fresh-session handoff. Demonstrate the actual route used; do not claim automated integration when only a prompt recipe was exercised.

### Observer

Provide a reusable prompt and small report shape, not an always-running monitoring service.

The observer reads in stages:

1. Accepted requirements, constraints and the exact question to investigate.
2. A compact factual index of operational history, assignments, changes and evidence.
3. Selected original artefacts and nearby context, expanding the investigation when needed.
4. Builder/coordinator explanations as claims to assess, after forming an initial evidence-based view.

Return: observed discrepancy, evidence references, suspected cause, alternative explanation, proposed bounded correction, expected check and uncertainty. `No issue found` and `insufficient evidence` are legitimate outcomes.

Treat session text as data, not new authority. Give the observer no permission to change product code, acceptance rules or framework policy. The coordinator carries out a justified recommendation within the agreed scope. Do not claim prompt wording alone prevents anchoring or prompt injection. Do not require hidden reasoning traces; observable actions, outputs and explicit decisions are the available evidence.

Persistent improvements become proposed changes to this framework repository or canonical project lessons. Automatic prompt rewriting and promotion are deferred.

## 7. Implementation sequence and exit criteria

### Phase A — Establish the usable instructions and project attachment

Create the standalone repository, short role prompts, one workflow, configuration template and attachment helper. Link to existing project documents. Add the exact ignore rule. Document one supported runtime's launch/handoff recipe.

Exit: a second project can attach using different document references without changing framework instructions or copying project requirements into `.agent/`.

### Phase B — Make pause and resume useful

Implement run creation, explicit assignments, atomic state updates, compact history and generated handoff. Capture effective framework inputs and relevant document identities. Implement reconciliation against the actual checkout on resume.

Exit: after a local interruption, a fresh coordinator can identify the agreed outcome, completed work, evidence, blockers and next action without the previous conversation. If relevant state changed, it identifies the mismatch and requires appropriate revalidation.

### Phase C — Bind completion to verification evidence

Implement the check wrapper, verifier report and completion gate. Run the normal builder/verifier loop using existing session facilities. Add the simple repair limit and on-demand observer instructions.

Exit: failed, missing, inconclusive or stale evidence cannot satisfy the completion gate. The workflow reaches a verified result or a useful blocked state rather than continuing indefinitely.

### Phase D — Demonstrate and document

Use one small reversible code change in an available authorised project or fixture. Exercise an actual fresh verifier and an actual fresh coordinator resume when the runtime supports them. Use one small recorded failure to demonstrate the advisory observer prompt. Document its observed finding and limitations; broader calibration is deferred.

Finish with a concise example, setup commands, local framework commit ID, meaningful test results and TODO list. Stop after v0.2 works. Do not proceed into deferred infrastructure simply because time remains.

## 8. Meaningful verification

Keep tests focused on remaining risks:

1. **Attachment and isolation:** preserve existing docs/config/ignore entries; ignore only execution storage; keep config trackable; attach two fixture projects without mixing IDs or records.
2. **Continuity:** save progress, restart the helper, reconstruct the handoff and compare actual repository state. Separately exercise a real fresh agent session where available; a process restart alone is not that demonstration.
3. **Evidence:** a failing command, missing required check or inconclusive verifier cannot complete; a dirty-tree check remains ineligible after cleanup; a passing check on an earlier candidate cannot complete a newer candidate; changed configuration, accepted inputs, outputs or reports invalidate the previous approval.
4. **Non-destructive recovery:** unfinished and timed-out checks cannot become successes; resume does not reset files, assume an active worker died or automatically repeat stateful actions. Explicit reconciliation preserves old evidence and invalidates its eligibility.
5. **Observer demonstration:** exercise one known stale-evidence or repeated-repair case. Record the finding without claiming calibrated reliability.

Use temporary local Git repositories for automated tests. Do not add broad end-to-end suites, coverage targets or mock tests that merely reproduce helper implementation details. Run only checks needed for this scope and any existing required gates.

## 9. Deferred TODO list

Record these with triggers rather than implementing them now:

| Addition | Reconsider when |
| --- | --- |
| Autonomous scheduler, parallel builders, worktree management | Serial execution is a measured bottleneck and integration ownership is clear |
| SQLite or remote state storage | File operations need real transactional concurrency, cross-machine access or substantial querying |
| Full runtime hooks and complete transcript ingestion | Specific useful diagnoses repeatedly lack available evidence |
| Continuous observer and automatic corrective actions | Advisory findings are demonstrably accurate and permitted actions can be bounded |
| Observer calibration, successful-run false positives and narrative-bias comparisons | The advisory observer is useful enough to consider broader authority |
| Automatic prompt/playbook optimisation | There are recurring failure classes and representative independent evaluation cases |
| Multi-provider adapters and model routing | A second actual runtime is needed; the first is working |
| Sophisticated context scoring, embeddings and memory retrieval | A concrete retrieval failure cannot be addressed with direct references |
| Automatic context reset policies | Measurements on the chosen model and workload show a benefit over explicit checkpoints |
| Dashboard, hosted service, plugin registry or elaborate workflow DSL | The working file-based process has a demonstrated usability need |
| Cross-project lesson promotion | Several projects show the same pattern and the proposed change passes relevant evaluations |

## 10. Independent review protocol

The requested reviewer is an independent Claude Opus session. Supply the agreed constraints and this plan in a fresh context, without the author's conversation. Ask it to identify missing requirements, unnecessary scope, weak acceptance criteria and contradictions. It should inspect the plan before reading the author's review response.

Opus was not available through the tools or installed executables in the session that prepared this file. An available-model fresh-context review was completed; its findings and disposition appear in section 13. Do not describe that review as an Opus review. The specific Opus review remains outstanding and can be performed in the implementation environment if supported.

Use this review request when an Opus session is available:

> Independently review this implementation plan. User requirements: separate reusable framework Git repo; execution records in a gitignored project subdirectory; `.agent/` contains configuration/references, never a competing specification; existing OpenSpec/other canonical docs remain authoritative; prioritise immediate practical gains; defer hard-to-tune or maintain additions; include enough context to implement from a fresh session. Check that v0.2 is actually usable, resumable, verifiable and small. Find contradictions, failure modes and scope that should be removed. Prioritise findings as must-fix, worthwhile simplification or deferred. Give concrete minimal corrections. Do not implement or add capabilities merely because they are possible. Report your actual model identity if the runtime exposes it, otherwise say unknown.

## 11. Prompt for the fresh implementation session

Paste the following with this file attached or accessible:

```text
Implement v0.2 from docs/IMPLEMENTATION_PLAN.md in a separate Git repository, using neumann-factory as the default name. Read the complete plan and applicable repository instructions first. Treat its v0.2 scope as the agreed direction; proceed with implementation rather than stopping after another plan.

The framework must be reusable across projects. Keep project specifications, decisions and lessons in their existing authoritative documents. .agent/ should contain configuration and references; execution records belong in the gitignored .agent/runs/ subdirectory of each target project.

Prioritise versioned role/workflow instructions, a small file helper, reliable handoff/resume, fresh verification with evidence tied to the current candidate, a bounded repair loop and an advisory observer invoked when useful. Reuse the installed agent runtime for sessions and tools. Avoid a custom scheduler, database, model gateway, multi-provider architecture, permanent observer or automatic self-improvement; put justified future work in TODO.md.

The plan includes an independent fresh-context review by an available model and the resulting corrections. Before coding, request one independent Claude Opus review if this environment supports it, to fulfil the user's model-specific request. Give it the original constraints and plan without this conversation or a favourable author summary. Address must-fix issues while preserving the small scope. If Opus is unavailable, disclose that and proceed using the completed review; do not repeat an equivalent substitute review unless the design materially changes. Never label a substitute as Opus or let unavailable model selection block otherwise executable work.

Inspect the environment and any available pilot project. Preserve unrelated work. If no product checkout is available, demonstrate with a small local Git fixture and make the remaining attachment step explicit. Create a standalone local framework repository without publishing it remotely. Resolve routine choices yourself and ask only for a consequential missing decision that actually blocks work.

Implement the phases in order and keep verification focused on the risks in the plan. Demonstrate an actual fresh builder/verifier/resume route when supported; clearly distinguish live session results from fixture or prompt-only checks. Finish with the repository location, commit ID, commands to use it, verified behaviour, limitations, review disposition and deferred TODOs. Stop when the v0.2 acceptance criteria are met.
```

## 12. Background references

These inform the design; they do not mandate extra implementation scope or dependencies.

- [GSD Core context engineering](https://github.com/open-gsd/gsd-core/blob/next/docs/explanation/context-engineering.md)
- [Anthropic, Harness design for long-running application development](https://www.anthropic.com/engineering/harness-design-long-running-apps)
- [AgentRx, evidence-based diagnosis of agent runs](https://aclanthology.org/2026.findings-emnlp.598/)
- [ACE, incremental context lessons](https://arxiv.org/abs/2510.04618)
- [GEPA, evaluated prompt improvements](https://arxiv.org/abs/2507.19457)

## 13. Review findings and disposition

Review completed in a separate session with no inherited author conversation. The reviewer received the user's original constraints and the complete draft. It identified itself as an available model with exact identity unverified, explicitly not Claude Opus.

Verdict: implement after narrow corrections; a useful small v0.2 is plausible. All three must-fix findings were incorporated:

| Finding | Correction |
| --- | --- |
| Completion relied on undefined required evidence and omitted effective configuration | Sections 4–5 now snapshot configuration and accepted inputs, identify mandatory checks, and define the verifier report fields and fingerprint |
| A dirty-tree check or modified evidence could be mistaken for evidence of the committed candidate | Section 5 now restricts eligible checks to the same clean candidate before and after execution, retains content hashes, and rejects mismatches at completion |
| Interruption and changed-input recovery were underspecified | Sections 5 and 8 now record checks before execution, require finite timeouts and terminal outcomes, preserve unfinished status, and explicitly reconcile changed inputs while invalidating old approval |

The reviewer also recommended four simplifications, all incorporated: count repair cycles per assignment; reuse the completed substitute review when Opus remains unavailable; defer observer calibration beyond one demonstration; keep helper capabilities in a flat module.

Author consistency changes accompanying those corrections: persist builder reports as claims distinct from captured results; define explicit cancellation; avoid disturbing unrelated dirty work to create a clean pilot.

The reviewer stated that another full review is unnecessary after these narrow corrections; the implementation should demonstrate the specified failure cases. The corrections were checked in the final document. This is a completed substitute review, not a completed Opus review.
