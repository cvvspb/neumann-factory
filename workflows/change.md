# One bounded change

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
2. `start` a run with the `--assignment` brief, including exclusions. List the
   primary change first and each additional binding path once in a single
   `--change PATH [PATH ...]`. Supply the accepted project commit via
   `--accepted-revision`. It is required for multiple files and optional for one.
   The helper checks the selected files before creating the run. Identify any
   missing or changed file and resolve it with the user before startup.
   Keep delivery checklists outside the binding inputs. You can run an
   individual check during development.
   Completion requires every configured check to pass.
   Resolve `role-settings --role coordinator` before opening a fresh
   Coordinator and pass its output file to `start --role-settings`. An
   existing chat can start with current defaults or a resolved selection
   and can resume without confirmation. The helper records available
   Coordinator identity at `start`. Record observations on return through
   `checkpoint --session-role coordinator`.
   Continue if the chat's settings are unknown or differ from the saved choices.
   See [role settings](../docs/OPERATING_GUIDE.md#choose-role-settings-before-launch).
   Keep the returned `run_id` for evidence and explicit inspection. Delivery
   commands use the active run in this worktree. It starts in building with
   a historical starting commit and no pinned candidate. Its handoff includes
   the saved assignment and dispatch instructions.
3. Dispatch a fresh Builder directly using the pinned role snapshot, assignment
   and saved role settings. After an interruption, run `resume` and
   resolve protected input and evidence mismatches before dispatch. In building,
   restoring an unavailable check directory can be part of the assignment.
   For Codex, use the host or native CLI.
   For [Claude Code](../docs/OPERATING_GUIDE.md#dispatch-a-claude-code-worker),
   use `dispatch` to select the Builder in building
   and import the finished capture with `checkpoint --session-capture FILE`
   or with `integrate --session-capture FILE` for the Builder.
   Record the return as a claim. Only the Coordinator writes run state. Record
   available runtime observations separately from the launch settings. The
   runtime controls available tools and permissions. Respect access denials,
   report how they affect the assignment and continue independent work within
   the runtime's current permissions. A runtime-reported worker mismatch
   blocks that worker's result.
4. Follow [the Coordinator role](../roles/coordinator.md) for delivery decisions.
   Raise non-urgent alternatives at handoff. If acceptance falls outside scope or
   waiting would cause substantial avoidable rework, pause the dependent work,
   raise the decision promptly and continue independent work where possible.
   Review and commit the authorised work. During building, ordinary file,
   commit and guide changes can proceed between checkpoints and checks.
   `resume` reports the observed checkout separately from the candidate pin.
   Lifecycle commands and checkpoints generate history. Add context with
   `--reason` when needed. Valid role-default edits apply to future runs.
   Restore other changes to the project configuration or start a new run.
   For a changed agreement, agree and commit the revisions
   first, then run `checkpoint --accepted-revision COMMIT`. This preserves
   the prior agreement and invalidates earlier checks and approval.
   Confirm unfinished check processes and descendants have stopped before
   recording `checkpoint --ack-stopped`.
5. Resolve and clear outstanding blockers, then use `integrate` in building
   to pin the clean committed candidate and start verification. Optionally
   include the Builder claim with `--report FILE` and its session evidence.
   Capture every outstanding required check. A clean development check can
   count if its inputs, checkout, command, attempt and evidence match. Once the
   current required results are ready for the integrated candidate, give a
   fresh Verifier its pinned role, saved launch settings, review task, candidate
   and authoritative inputs. In verifying, `dispatch` selects the
   Claude Code Verifier when that is the saved runtime and supplies the local
   review diff. The Verifier may diagnose with available runtime tools while
   preserving the candidate, accepted inputs, shared run state and evidence.
   Only checks captured by the Coordinator count towards completion.
   Save the Verifier's JSON through
   `checkpoint --report-kind verifier --report ...` with its session evidence.
   For a native Verifier, the Coordinator is responsible for obtaining that
   fresh review against the integrated commit and current evidence, including
   when recording its observed identity with the completed report.
6. On failure or inconclusive evidence, `repair` starts the next attempt of
   the current assignment. If the checkout drifts during verification, restore
   the pin and guides or release the pin through a bounded repair or materially
   new assignment. An unavailable guide or check directory permits the same
   bounded recovery. Restore guides and safe directories at the original check
   paths before integrating again. Available development checks can still run
   in building.
   By default, each assignment allows two repairs. Each run allows four,
   including revised assignments. Repeated failure/conflicting evidence can
   trigger the advisory observer. Give it its own pinned role and bounded
   question. Use `dispatch --role observer` if the saved Observer
   runtime is Claude Code. A fresh Claude dispatch from a blocked run requires
   an explicit delivery role. At either limit, continue verification if possible.
   If further implementation is needed, stop and obtain the user's scope decision.
   A materially revised assignment can use any remaining run budget. At the
   run-wide limit, further implementation requires a replacement run.
   Observer advice leaves both limits in force. After returning to building,
   integrate the reviewed commit, recheck and obtain a new Verifier.
7. `complete` validates candidate, inputs, required checks, output/report hashes
   and the verifier verdict. Outstanding blockers prevent completion. Preserve
   the evidence, inspect the recorded blockers and guidance, and clear the list
   after resolution. Use `cancel` to stop delivery. If checks are unfinished,
   confirm their processes and descendants stopped before `cancel --ack-stopped`.
   Account for any surviving worker before replacement work. Include the old run
   ID and reason for replacement in the new run's assignment. For changed
   role choices, resolve a new selection and pass it to `start --role-settings`.
   Keep an OpenSpec change active across bounded runs and sync/archive only
   after verification of the whole accepted change.
8. For a feature worktree, the Coordinator prepares and checks a committed
   candidate based on the shared target tip. On Neumann Factory's `main`,
   prepare it by rebasing in a detached worktree. On that branch, both roles
   use the shared lock to check the tip and reject new merge commits before
   fast-forwarding to the checked candidate. If the tip moved, release the
   lock, rebuild from the new tip and rerun the required checks.
   After delivery lands, record the source and integrated commits, confirm the
   external archive and remove the clean feature worktree. Then delete only
   its dedicated local branch if unused and still at the verified tip. Report
   any remaining cleanup. A Designer's spec-only landing keeps both the branch
   and worktree for delivery. Follow the
   [landing and cleanup recipe](../docs/OPERATING_GUIDE.md#land-and-clean-up-your-feature).
   Stop after the applicable delivery steps.

When pausing a run, checkpoint completed work and set the current list with
repeated `--blocker` flags. `--clear-blockers` is a separate operation. Pausing
and clearing alone preserve the current phase, attempt, repair counts and
evidence. A fresh Coordinator reads its pinned role, runs `resume` in the worktree, and reads the
handoff, applicable instructions and canonical documents. The helper derives
the next action from recorded progress and observations. Register a takeover
from another chat with `checkpoint --session-role coordinator`.
The Coordinator must not automatically replay commands or trust stale
completion. `run.json` is the sole operational authority. `handoff.md` is a
regenerated view. Checks are trusted local commands, not a security sandbox.
Ignored output is local and needs explicit backup.
