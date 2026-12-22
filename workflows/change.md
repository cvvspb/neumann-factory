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
   and saves the selection as that run's default. An existing chat can start directly and
   resume without confirmation. The helper records available
   Coordinator identity at `start`. Use `resume --takeover` on replacement.
   Continue if the chat's settings are unknown or differ from the saved choices.
   See [role settings](../docs/OPERATING_GUIDE.md#choose-role-settings-before-launch).
   Keep the returned `run_id` to locate saved or archived evidence. Delivery
   commands use the active run in this worktree. It starts in building with
   a historical starting commit and no pinned candidate. Its handoff includes
   the saved original agreement and dispatch instructions.
3. Use [worker dispatch](../docs/OPERATING_GUIDE.md#worker-sessions-in-the-installed-runtime)
   to launch the Builder with its settings and pinned opening. Choose others for
   one turn with `--model`, `--effort` or `--runtime`.
   Each worker writes a report at its invocation's assigned path. Only the
   Coordinator writes run state. After interruption, run `resume` and consider
   any mismatches. The next delivery command records a worker that ended
   without its launcher recording it.
4. Follow [the Coordinator role](../roles/coordinator.md) for delivery decisions.
   Review and commit authorised work. During building, run independent
   diagnostics directly and update implementation and ordinary guides as
   needed. `resume` shows the observed checkout separately from the pin.
   Restore an altered agreement. When the user changes the agreement, use
   `amend FILE --approval TEXT` with their words. The original stays as it is
   and earlier checks and reviews stop counting.
5. After any Builder has stopped, use
   `integrate` to pin the clean reviewed commit and capture every configured
   check. It adopts committed changes to guides and configuration and shows each
   configuration change. Reviewed direct Coordinator work and work with a failed
   Builder handoff can both be integrated. When safety and the pin allow,
   repeat `integrate` to capture only the failed, missing or altered results. The
   Factory records an interrupted check itself and refuses while it still runs.
   Dispatch a Verifier for the pinned candidate. The first review
   derives scenarios independently before inspecting the implementation.
   Continue a usable Verifier conversation for repairs and revised assignments.
   A fresh Verifier uses the initial review procedure. Each review uses
   current evidence and its own report path.
   If a Verifier diagnostic reaches a concrete blocker, the Coordinator handles
   the access, environment or project decision it needs. When the prerequisite
   is available, request a new review on the current candidate and evidence.
   The Verifier resumes or rechecks the diagnostic and owns the verdict. Commit
   any change to configured checks and integrate it after a `repair`.
6. Use `repair` to release the pin and start another attempt. This also lets
   the Coordinator recover from checkout drift. It and Builder dispatch go
   ahead and list the known problems. Restore unavailable ordinary
   guides and configured check directories before integrating. Use
   `repair FILE` to start a revised brief within the
   agreement at attempt one. Each successful command uses one of the run's
   ten repairs. Stop earlier when progress stalls. Only the user can allow more
   in the same run. Quote their words with `repair --approval TEXT`.
   An advisory Observer can investigate repeated failures or conflicting evidence using the saved
   settings. Its report grants no approval.
   Continue an available Builder conversation by default after confirming
   its previous turn has ended. Supply the current assignment and repair
   findings alongside the saved original agreement. Have the Builder inspect
   the checkout before editing and return
   a new report. The Coordinator may choose a fresh
   Builder. Look at what an interrupted worker left before you replace it.
   Integrate the reviewed repair and obtain a new verdict, including for
   the attempt started by the tenth repair.
7. Use `complete` to validate the candidate, inputs, required check results,
   their output hashes and the Verifier verdict. Tell the user of the amendments
   and configuration changes it lists and which model verified the work. Use `cancel` after accounting
   for surviving workers if delivery must end. History is automatic. An optional
   explanation on `cancel [REASON]` stays local. Link replacement runs to the
   previous run in the new assignment. Keep an OpenSpec change active across
   bounded runs and sync/archive after verification of the whole accepted change.
8. For a feature worktree, the Coordinator prepares a committed candidate
   based on the shared target tip and checks exactly that candidate, even after a
   clean rebase. Look at the verified feature, what changed on the target since
   and the combined diff, and try plausible failures where useful.
   Resolve within scope or ask the user to decide if accepted behaviours
   conflict. Capture fresh feature checks and obtain a fresh verdict when
   resolution changes the verified feature result. Reuse the existing verdict
   when the verified feature result survives integration.
   On Neumann Factory's local `main`, use `tools/land.py` for full delivery.
   Manual and spec-only landings share its branch lock, tip and linear-history
   guards. If the tip moved, rebuild from the new tip and run the required checks
   on the new candidate. After delivery
   lands, confirm the external archive before removing clean owned worktrees
   and deleting the dedicated branch at the verified tip when unused. Report
   any remaining cleanup. A Designer's spec-only landing keeps the branch and
   worktree for delivery. Follow the
   [landing and cleanup recipe](../docs/OPERATING_GUIDE.md#land-and-clean-up-your-feature).
   Stop after the applicable delivery steps.

When resuming, read the pinned Coordinator role and run `resume` in the
worktree. Read the generated handoff, applicable instructions and canonical
documents. Use `resume --takeover` when replacing the Coordinator. The helper
reports recorded progress and current observations, and you decide what to do
next. Investigate
interrupted work before continuing. `run.json` is authoritative, and
`handoff.md` is a regenerated view. Checks run trusted local commands.
Ignored output is local and needs explicit backup.

## Deliver batches in the background

Use this route when the user asks Architect or Designer to stay in the
conversation while a Coordinator delivers through local landing. Decide for
yourself how to group decisions, what else to put in the brief and when to
report. These rules hold:

- **Wait for go.** Show one line naming the batch, scope, important exclusions
  and local target, and wait for the user's explicit go for that batch. Agreeing
  with a detail, accepting specs, silence or a change of topic is no go. A
  changed scope needs a new line and a new go. One go starts one delivery.
- **Say who reviews.** Run `roles verifier` in the delivery project with any
  overrides planned for the run and name the reviewer in the same line. For
  Claude Code, also name the recipient and the review material, as below. The Coordinator asks again
  before it sends more material or uses another recipient.
- **One owner per delivery.** Open one fresh Coordinator for each batch with the
  settings from `roles coordinator`, a self-contained brief and the user's go.
  Only it changes the worktree and the run, through verification, landing and
  cleanup. If a launch is uncertain, find out what started before you try again.
- **Stop on hold.** Pass a hold or a correction to the Coordinator at once. It
  pauses, checks for holds right before landing and reports what stopped. Look
  at the target before you say that a landing stopped. Paused work waits for the
  user.

> **Export** · Include all filtered rows, preserve the CSV columns and land on
> local `main`. Go also approves sending this change’s specs, relevant source,
> diff and check evidence to Anthropic via Claude Code for review and necessary
> rechecks.

Designer hands over the accepted commit and its worktree and stops editing
there. Architect stays read-only, and the Coordinator creates the worktree and
records the agreement before `start`. If the host cannot open a background
Coordinator, say so and give the user the same brief to open by hand. Correct a
landed change through a new change, and a running one with an
[amendment](../docs/OPERATING_GUIDE.md#amend-the-agreement).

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
