# One bounded change

If the user wants to continue a review or design conversation during delivery,
use the [background handoff](#deliver-batches-in-the-background) below.
The Coordinator still follows the delivery steps here.

For a vague idea, begin in a Designer chat with [the Designer role](../roles/designer.md).
Explore the current project. If existing behaviour answers the question, show
the user and close on their confirmation without drafting a change or starting a
run. Otherwise, agree a success example. In a Git project, create a dedicated
feature worktree from the intended target branch's recorded tip before the first
spec write, or reuse the worktree already dedicated to the design. Refine the
project-native draft there. At a draft pause, report the path and branch and
leave the draft available. Commit a draft checkpoint only on request.

At acceptance, point to each consequential agreement, including delegated
choices and deferred scope. Correct gaps or misclassifications. The Designer
commits the agreed specs on the feature branch or identifies a commit there
with the exact accepted versions. Merge the specs to the target branch only
at the user's explicit request, using the
[spec-only merge procedure](../docs/OPERATING_GUIDE.md#merge-accepted-specs-on-request).

The Designer gives a fresh user-facing Coordinator the absolute worktree path,
feature and target branches, base commit, bounded outcome, accepted project
revision, primary change and exact additional binding paths. Include delivery
guidance and any spec landing revision. Use the host's peer chat in that worktree
when the user asks for it, or provide the same opening for manual transfer. The
Designer stops editing at handoff and the Coordinator takes over in the same
worktree. An actionable accepted spec can go straight to the Coordinator.

On direct entry, dispatch and fresh-session resume, start with the selected
role instructions and load the base skills they declare before working. Read
conditional skills when the declared trigger occurs. A worker brief can add a
skill for one task by giving its path and reason. Carry references and decisions
between sessions. Report an unavailable skill. If its procedure is explicitly
mandatory, block the dependent step and continue independent work.

1. Inspect the checkout and authoritative instructions. For a design handoff,
   use the worktree from the opening. For direct entry,
   reuse the supplied dedicated feature worktree. When none is supplied, record
   a committed base on the intended target branch containing the exact accepted
   versions and [create a dedicated feature worktree](../docs/OPERATING_GUIDE.md#create-a-feature-worktree)
   before `start`. Preserve the primary checkout's branch and local work. The
   accepted project revision records the agreement and can precede the base.
   Resolve any discrepancy if no suitable base or matching checkout is available.
   To attach a project, write `.agent/project.json` in the feature worktree
   with a flat `documents` list of project-relative files and a `checks` list
   of objects with unique `id` and argument array `argv`. Include at least one
   document and one check. The helper includes root `AGENTS.md` automatically.
   Checks default to the project root and 300 seconds. Override `cwd` and
   `timeout_seconds` per check as needed. Run `python3 "$FACTORY/neumann-factory" init`
   there to fill missing identity fields and ignore `.agent/runs/`. Commit
   the attachment separately from unrelated work. Use a clean fixture when unrelated
   work prevents an honest committed candidate. Start and resume from inside
   the feature worktree or pass `--project` with its root before the command.
2. Write an original assignment with the accepted outcome, boundaries, checks
   and any review disclosure and approval. It may contain the requirements or
   cite authoritative project files and their agreed revision. Resolve missing
   or changed references before startup. For Factory OpenSpec delivery, cite the
   project-relative path to the active proposal. Run `start FILE` with the
   assignment in the feature worktree.
   Keep delivery checklists outside the binding inputs. You can run an
   individual check during development.
   Completion requires every configured check to pass.
   Resolve `roles coordinator` before opening a fresh
   Coordinator. When using one-run overrides, pass the same raw caller file
   to `start ASSIGNMENT --overrides FILE`. Startup resolves current defaults
   and fixes the selection for that run. An existing chat can start directly and
   resume without confirmation. The helper records available
   Coordinator identity at `start`. Use `resume --takeover` on replacement.
   Continue if the chat's settings are unknown or differ from the saved choices.
   See [role settings](../docs/OPERATING_GUIDE.md#choose-role-settings-before-launch).
   Keep the returned `run_id` to locate saved or archived evidence. Delivery
   commands use the active run in this worktree. It starts in building with
   a historical starting commit and no pinned candidate. Its handoff includes
   the saved original agreement and dispatch instructions.
3. Start the first Builder directly using the pinned role snapshot, original
   agreement, current assignment and saved role settings. Keep the agreement in
   every native or focused handoff. After an interruption, run `resume` and
   resolve mismatches before dispatch, even if the Builder has yet to start.
   For Codex, use the host or native CLI.
   For [Claude Code](../docs/OPERATING_GUIDE.md#dispatch-a-claude-code-worker),
   use `dispatch` to select the Builder in building. Dispatch preserves the
   invocation and records its validated return. Give a native Builder the
   current `builder_return_id` from `resume` to echo on the first line of
   its original return as `Builder return ID: ID`. For native workers use
   `report ROLE FILE [--session-id ID]` with the original return and available
   identity. A runtime-reported mismatch blocks that worker's result. Only the
   Coordinator writes run state.

   For either native role, plain `resume` is read-only for run state and
   returns the same request ID while the context is unchanged. To replace an
   outstanding request before its report is registered, account for workers
   and prior work, confirm the displaced turn has ended and preserve the
   original evidence. Run `resume --takeover` even in the same Coordinator
   session. Send the replacement the fresh ID and current context. Reject
   delayed responses bearing the retired ID.
4. Follow [the Coordinator role](../roles/coordinator.md) for delivery decisions.
   Review and commit authorised work. During building, run independent
   diagnostics directly and update implementation and ordinary guides as
   needed. `resume` shows the observed checkout separately from the pin.
   Restore changed protected inputs. For an approved revised agreement, cancel
   and start a linked run with a new original assignment. Retain
   the old evidence and obtain the user's scope decision before replacement
   work at the repair limit.
5. Use `integrate` to pin the clean reviewed commit and capture every configured
   check. Optionally include a native Builder claim with
   `--report FILE [--session-id ID]`. When safety and the pin allow, repeat
   `integrate` to capture only the failed or missing results. Investigate
   unfinished checks and account for stopped workers and descendants before
   retrying or cancelling. Get a new Verifier verdict once the required checks
   qualify. Start the first Verifier independently of the Builder. Use the
   [Coordinator role's initial brief](../roles/coordinator.md) to give the
   agreement and evidence references so the Verifier can derive scenarios
   before inspecting implementation material. Continue the same run's Verifier
   after repairs and revised assignments when usable, with current evidence and
   earlier findings for scenario reuse.
   Use a fresh conversation with the saved settings when continuation is
   unavailable or unreliable, or a prior turn's outcome is unknown.
   Claude dispatch captures each return.
   For a native Verifier, submit the original verdict and available producer
   identity with `report verifier FILE [--session-id ID]`. The Coordinator
   sends the current review ID from `resume` with the review request after
   integration and check capture. The verdict echoes that ID. Follow step 3's
   native replacement procedure when replacing an outstanding request.
6. Use `repair` to release the pin and start another attempt. This also lets
   the Coordinator recover from checkout drift. Restore unavailable ordinary
   guides and configured check directories before integrating. Use
   `repair FILE` to start a materially revised brief within the
   agreement at attempt one. Each successful command uses one of the run's
   ten repairs. Stop earlier when progress stalls. An advisory Observer can
   investigate repeated failures or conflicting evidence using the saved
   settings. Its report grants no approval.
   Continue an available Builder conversation by default after confirming
   its previous turn has ended. Supply the current assignment and repair
   findings alongside the saved original agreement. Have the Builder inspect
   the checkout before editing and return
   a new report with the current ID. The Coordinator may choose a fresh
   Builder with the saved settings. Account for outstanding work before
   replacement, especially after an interruption or uncertain result.
   Integrate the reviewed repair and obtain a new verdict, including for
   the attempt started by the tenth repair.
7. Use `complete` to validate the candidate, inputs, required check results,
   their output hashes and the Verifier verdict. Use `cancel` after accounting
   for surviving workers if delivery must end. History is automatic. An optional
   explanation on `cancel [REASON]` stays local. Link replacement runs to the
   previous run in the new assignment. Keep an OpenSpec change active across
   bounded runs and sync/archive after verification of the whole accepted change.
8. For a feature worktree, the Coordinator prepares a committed candidate
   based on the shared target tip. Review the verified feature, intervening
   target changes and combined diff even after a clean rebase. Check
   interactions and lost behaviour against both accepted scopes, exercise
   plausible failures where useful and record the review against the candidate.
   Resolve within scope or ask the user to decide if accepted behaviours
   conflict. Capture fresh feature checks and obtain a fresh verdict when
   resolution changes the verified feature result. Reuse the existing verdict
   when the verified feature result survives integration.
   On Neumann Factory's local `main`, use `tools/land.py` for full delivery.
   Manual and spec-only landings share its branch lock, tip and linear-history
   guards. If the tip moved, rebuild from the new tip, renew the integration
   review and run the required checks on the new candidate. After delivery
   lands, confirm the external archive before removing clean owned worktrees
   and deleting the dedicated branch at the verified tip when unused. Report
   any remaining cleanup. A Designer's spec-only landing keeps the branch and
   worktree for delivery. Follow the
   [landing and cleanup recipe](../docs/OPERATING_GUIDE.md#land-and-clean-up-your-feature).
   Stop after the applicable delivery steps.

When resuming, read the pinned Coordinator role and run `resume` in the
worktree. Read the generated handoff, applicable instructions and canonical
documents. Use `resume --takeover` when replacing the Coordinator. The helper
derives guidance from recorded progress and current observations. Investigate
interrupted work before continuing. `run.json` is authoritative, and
`handoff.md` is a regenerated view. Checks run trusted local commands.
Ignored output is local and needs explicit backup.

## Deliver batches in the background

Use this route when the user asks Architect or Designer to stay in the
conversation while a Coordinator delivers through local landing. Ordinary
review, drafting, acceptance and direct Coordinator entry stay available.

### Group decisions and wait for go

Keep one batch for decisions that depend on each other, share a migration or
would repeatedly rewrite the same interface and checks. Split when each
outcome is independently testable and safe to land alone. Refresh the target
and relevant in-flight changes, including shared files, before relying on the
code for the next recommendation. Discuss dependent work freely and defer its
recap until the prerequisite has landed and been checked. Revisit it on a
relevant return or the next interaction.

Start with the choices most likely to change this outcome and let the user
redirect the discussion. Separate facts, options, agreed decisions, open
questions and deferrals in Architect's chat or Designer's draft. Establish
the acceptance example, binding decisions and any binding paths in the
discussion. Before offering the batch, run `roles verifier` in the delivery
project with the overrides planned for the run, if any. For a Factory
improvement, use the Factory checkout and its own applicable overrides.
Give one line naming the batch, scope, important exclusions and local target.
Link the draft if available. When Claude Code is selected, include the
recipient and review material in that same line before requesting a go.

> **Export** · Include all filtered rows, preserve the CSV columns and land on
> local `main`. Go also approves sending this change’s specs, relevant source,
> diff and check evidence to Anthropic via Claude Code for review and necessary
> rechecks.

For a Codex Verifier, use the usual delivery recap and go. Wait for an
explicit go for the displayed batch. It can confirm the agreement and
authorise one handoff through local landing, including the disclosed review
for that batch. Follow project acceptance and host permission requirements.

Continue independent discussion while waiting and after sending the handoff.
If the user says go and asks a question, answer in the same turn without
waiting for delivery.
Agreement with a detail, spec acceptance, silence, a topic change and wrap-up
leave the batch unsent. Mention unsent work at wrap-up. Keep a held batch
unsent until the user releases it with a go. Refresh the recap and wait for a
new go when the change or review disclosure changes. Identify the batch when a
go is ambiguous before sending anything. Keep track of the launch attempt in chat so a repeated
go causes no second launch, including while startup is uncertain.

### Transfer ownership once

Resolve `roles coordinator` for the project and use the selected Factory
revision, runtime, model and effort. Use the installed host to open a fresh,
independently addressable Coordinator for each independent batch. Give it a
self-contained opening with the project, Factory path and revision, bounded
outcome and example, invariants, intentional changes, delegated choices,
exclusions, checks, dependencies, local target and landing authority. Include
the original override file path if used and the available channel for returning
questions, holds and results to this conversation. Carry the user's preference
for when to interrupt. Send the full brief directly to the Coordinator when
the host supports it.

Carry the displayed batch identity and review disclosure (runtime, recipient,
materials and review including necessary rechecks) with the user's explicit
decision. For a mixed reply, carry the approval portion and keep the rest in
the original conversation. Spec acceptance, another batch's go and role
defaults grant no review approval. Use the same decision in a manual opening.

- **Designer.** Follow normal acceptance and use the accepted commit and
  exact binding paths. Send the existing dedicated worktree with its absolute
  path, branches, base, accepted revision and delivery guidance in the
  [Designer opening](../roles/designer.md). Stop editing there at handoff.
  Use a different worktree for the next draft.
- **Architect.** Stay read-only. The Coordinator creates a dedicated worktree
  from the recorded target tip and records the agreement using the project's
  usual spec process. Before `start`, establish the accepted revision and exact
  primary and additional binding paths. Return any new decision or required
  review of the written specs to the original chat before starting affected
  work. Use Designer when the change still needs design.

The Coordinator owns the handed-off worktree, run state, workers, verification,
landing and cleanup. Preserve the primary checkout's branch and local work
while preparing delivery and follow the existing project landing procedure.
The Coordinator retains the decision with the assignment and compares it to the
saved Verifier selection and actual material before dispatch, including on
resume and repair. Necessary rechecks use the same approval while the disclosed
batch, recipient and material still apply. Return a changed recipient or
additional material for an explicit decision before sending it. Apply the
host's own approval requirements and report a host denial.
When the host cannot launch in the background or apply the settings, name the
limitation. Once you know no launch occurred, give the user the same usable
opening and settings for manual transfer. Respect host permissions for
opening and messaging sessions. Say when the host cannot relay results or
holds. Delivery after closing the original chat depends on the host.

### Report progress and recover interrupted handoffs

Keep a short reference in the original conversation for each batch, with its
Coordinator identity, worktree and run ID when known. Give a brief handoff
receipt and relay outcomes inline, including the integrated commit and any
cleanup left. Let the Coordinator handle routine repairs. Interrupt only for
decisions. Bring back significant choices and blockers with evidence, options,
trade-offs and a recommendation. If combining with the target would break
an accepted outcome, preserve the work and report the blocked landing even
when verification has passed.

Reconcile quietly on return. Surface only decisions the user needs to make
unless they ask for status. Then give the full picture by batch, distinguishing
observed launch, run progress, verification, landing and cleanup. Include
pending work and uncertainty. Use host returns and interactions with the
user. Do not add a queue, polling service or separate run record.

On return, interruption or uncertain launch, reconcile the host session,
actual worktrees, active or archived run records and target history. Architect
and Designer inspect those records without operating the run. A complete
run can still await landing. A missing worktree alone leaves the outcome
unknown. Before retrying or opening a manual replacement, establish whether
the original started and account for its session, workers and effects. Use
the existing [takeover procedure](../docs/OPERATING_GUIDE.md#resume-a-run)
for an active run after confirming the prior owner has stopped. Keep one owner
and wait for evidence when ownership is uncertain.

### Hold or revise an agreement

Fold accepted revisions into the open draft before launch and refresh the
recap. After handoff, keep compatible additions for a follow-up with its own
recap and go. Send corrections to the current Coordinator. Request a hold
immediately if the agreed delivery is now unacceptable. Check for the
Coordinator's acknowledgement and inspect the target before reporting that
landing stopped. While either is uncertain, report the hold as pending.

On receipt, the Coordinator pauses affected work if landing is still pending,
accounts for workers, preserves evidence and reports what stopped. Check for
holds immediately before the final landing step and follow the existing
landing checks and lock. If landing may already have occurred, inspect the
target and report the actual outcome. Leave paused work held until the user
gives direction.

Correct an already landed change through a new change. For a revised agreement
after handoff, keep the same owner and require a new recap and go. If the run
started, the Coordinator accounts for workers, cancels and follows step 4
with a new accepted revision, a linked run, fresh checks and a fresh verdict.
Preserve the old inputs and evidence and honour the repair limit.

### Act on Observer feedback

A Factory role in an [enabled project](../docs/OPERATING_GUIDE.md#use-project-local-observer-feedback)
can show one suggestion alongside the ordinary turn. After two Explorer
walkthroughs in which the user asks where to start reading, Designer may show
OBS-12 in a linked worktree. It proposes a verified entry-point link in Explorer
walkthroughs and keeps file creation on request. The target is local Factory main.
When the Factory selects a Claude Code Verifier, the notice discloses review
and necessary rechecks by Anthropic using this Factory change's specs, relevant
source, diff and check evidence. The originating project's Verifier selection
has no bearing on that notice. The same scope is displayed by `feedback show`.

“Go OBS-12. Which customers were in the export?” approves the displayed Factory
scope and disclosed review. Designer answers the export question in the
original chat. A fresh Coordinator receives the project-neutral scope and
its specific approval, then records the agreement in Factory OpenSpec before
starting delivery. The customer question, consumer conversation and Observer
evidence stay in the originating project. That project keeps its Factory
selection. A later review checks the link once the project uses a revision
containing the fix.

“Defer OBS-12” keeps the suggestion available by ID. “Dismiss OBS-12” closes
equivalent suggestions. A changed review supersedes the old notice with a
new ID and requires a fresh go. An uncertain launch stays associated with the
original handoff.
