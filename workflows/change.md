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
   Resolve `roles coordinator` before opening a fresh
   Coordinator. When using one-run overrides, pass the same raw caller file
   to `start --overrides FILE`. Startup resolves current defaults and fixes
   the selection for that run. An existing chat can start directly and
   resume without confirmation. The helper records available
   Coordinator identity at `start`. Use `resume --takeover` on replacement.
   Continue if the chat's settings are unknown or differ from the saved choices.
   See [role settings](../docs/OPERATING_GUIDE.md#choose-role-settings-before-launch).
   Keep the returned `run_id` to locate saved or archived evidence. Delivery
   commands use the active run in this worktree. It starts in building with
   a historical starting commit and no pinned candidate. Its handoff includes
   the saved assignment and dispatch instructions.
3. Start the first Builder directly using the pinned role snapshot, assignment
   and saved role settings. After an interruption, run `resume` and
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
   and start a linked run with the new accepted project revision. Retain
   the old evidence and obtain the user's scope decision before replacement
   work at the repair limit.
5. Use `integrate` to pin the clean reviewed commit and capture every configured
   check. Optionally include a native Builder claim with
   `--report FILE [--session-id ID]`. When safety and the pin allow, repeat
   `integrate` to capture only the failed or missing results. Investigate
   unfinished checks and account for stopped workers and descendants before
   retrying or cancelling. Get a new Verifier verdict once the required checks
   qualify. Start the first Verifier independently of the Builder. Continue the
   same run's Verifier after repairs and revised assignments when usable.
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
   `repair --assignment FILE` to start a materially revised brief within the
   agreement at attempt one. Each successful command uses one of the run's
   ten repairs. Stop earlier when progress stalls. An advisory Observer can
   investigate repeated failures or conflicting evidence using the saved
   settings. Its report grants no approval.
   Continue an available Builder conversation by default after confirming
   its previous turn has ended. Supply the current assignment and repair
   findings. Have the Builder inspect the checkout before editing and return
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

When resuming, read the pinned Coordinator role and run `resume` in the
worktree. Read the generated handoff, applicable instructions and canonical
documents. Use `resume --takeover` when replacing the Coordinator. The helper
derives guidance from recorded progress and current observations. Investigate
interrupted work before continuing. `run.json` is authoritative, and
`handoff.md` is a regenerated view. Checks run trusted local commands.
Ignored output is local and needs explicit backup.
