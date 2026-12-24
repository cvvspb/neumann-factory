# One bounded change

These are the steps from an accepted change to its landing. The
[Coordinator](../roles/coordinator.md) takes them, and its role says how to decide.
A vague idea starts with the [Designer](../roles/designer.md). An actionable accepted
spec or assignment goes straight to the Coordinator.

Links here and in the roles lead to the Factory checkout, also when you work in another
project. Run each command in the feature worktree as
`python3 "$FACTORY/neumann-factory" COMMAND`, or
[name the project](../docs/OPERATING_GUIDE.md#choose-a-project) from elsewhere.

## Deliver an accepted change

1. **Get the worktree.** Inspect the checkout first. After a design handoff, take over the
   worktree at the absolute path in the opening. Confirm the feature branch, and use the
   recorded target branch and base commit. Otherwise, reuse the dedicated feature worktree
   you were given. Without one,
   [create it](../docs/OPERATING_GUIDE.md#create-a-feature-worktree) before `start`. Its base
   is a recorded commit on the intended target branch that contains the exact accepted
   versions of the files the agreement cites. A self-contained assignment can use the
   current tip. The accepted revision of the files can precede the base.

   Record the full base commit, both branches and the absolute path once. Do the run's
   startup, integration and cleanup in this worktree, and leave the primary checkout's
   branch and local work as they are. A new project first needs its
   `.agent/project.json`, [attached with `init`](../docs/OPERATING_GUIDE.md#attach-a-project)
   and committed separately. Use a clean fixture when unrelated work prevents an honest
   committed candidate.
2. **Write the assignment and start.** The original assignment is the agreement. State
   the outcome, scope, invariants, exclusions, acceptance and required checks, with any
   review disclosure and the user's decision on it. Include the requirements, or cite the
   project's files and their agreed revision. To deliver a change to the Factory, cite the
   exact project-relative path of its active proposal, because the landing finds the change
   by it. Keep checklists such as `tasks.md` out of the agreement, so that they stay
   editable. The assignment of a run that replaces an earlier one names the earlier run ID.
   When you switch checkouts, start a new run whose assignment names the earlier run ID and
   the reason for switching.

   Before `start`, compare the cited files with their agreed revision. Resolve any
   difference with the user, also when no base or checkout has the accepted versions.
   Then run `start FILE [--overrides FILE]`, with the user's
   [settings for this run](../docs/OPERATING_GUIDE.md#choose-role-settings-before-launch) if
   there are any. An open chat starts or resumes without confirming its own settings, even
   if they are unknown or differ from the saved ones, and leaves the saved ones as they are.
   Keep the returned `run_id` to find the evidence later.
3. **Build.** Read the handoff and run `dispatch [--brief FILE]`. In building, it selects
   the Builder. In verifying, it selects the Verifier. Add
   `--role builder` or `--role verifier` to start a fresh conversation. See the
   [dispatch options](../docs/OPERATING_GUIDE.md#worker-sessions-in-the-installed-runtime).
   The Builder makes [every project change](../roles/coordinator.md#leave-project-changes-to-the-builder).
   During building, run single checks and diagnostics directly. They do not count for
   completion.
4. **Integrate.** Wait until any Builder has stopped. Review and commit its work, then use
   `integrate`. It pins the clean reviewed commit as the candidate and captures every
   configured check. You can integrate reviewed work after a failed Builder handoff, and
   the failure stays visible.

   Inspect a failed or interrupted check, including its side effects. Then decide: you can
   repeat `integrate` on the same clean pin if that is safe, repair, request a review or
   cancel.
5. **Review.** Check that the user
   [approved this review](../roles/coordinator.md#send-only-what-the-user-approved), then
   run `dispatch [--brief FILE]` for the Verifier,
   [independently of the Builder](../roles/coordinator.md#brief-the-workers).
   You may request a review while a check fails, but completion needs every check to pass.
   After any check runs again, get a new review.
6. **Repair.** `repair` releases the pin and starts another attempt of the same assignment.
   Earlier verification stops counting, and the history stays. `repair FILE` starts a
   [revised brief](../docs/OPERATING_GUIDE.md#repair-or-restore-a-drifted-checkout) within the
   agreement. The number of repairs
   [is limited](../roles/coordinator.md#work-within-the-agreement).

   If [the checkout drifted](../docs/OPERATING_GUIDE.md#repair-or-restore-a-drifted-checkout),
   restore the pinned state, or return to building with `repair`. Restore an altered
   agreement or a changed project identity first. Have the known problems resolved before you
   integrate again. The Builder restores missing guides and check directories. If configured
   checks must change, use `repair`, have the Builder change them, then commit and integrate.
   Integrate each reviewed repair and get a new verdict.
7. **Complete or cancel.** Use `complete` once every check has passed and a review of those
   results is a pass. Then [report](../roles/coordinator.md#report-to-the-user). An OpenSpec
   change can span several runs. Keep it active meanwhile, verify against its active files,
   and follow the project's sync and archive procedure once the whole change is accepted.

   If delivery must end early, use
   [`cancel [REASON]`](../docs/OPERATING_GUIDE.md#repair-or-restore-a-drifted-checkout) after
   accounting for surviving workers. Stop any worker that still runs.
8. **Land.** A completed run that is not the last leaves the feature branch and worktree
   for the remaining delivery. After the last one,
   [check the combined candidate](../roles/coordinator.md#check-what-you-land), land it and
   clean up. Neumann Factory uses
   [its landing script](../docs/OPERATING_GUIDE.md#land-and-clean-up-your-feature), and other
   projects [their own way](../docs/OPERATING_GUIDE.md#update-a-shared-branch-in-another-project).
   Update a shared branch only while you hold a lock that all its updaters share, and only if
   it is still at the tip on which you checked the candidate. Never force the update. If the
   branch moved, leave that update in place and check a new candidate. Stop after the
   applicable delivery steps.

## Return to a run

Whoever opens a new Coordinator chat for an existing run first takes the saved settings and
Factory revision [from `resume`](../docs/OPERATING_GUIDE.md#choose-role-settings-before-launch).
`roles coordinator` is for a new run. A chat that is already open continues without
confirming its settings.

When you return to a run, also after an interruption or in a fresh session, read its pinned
Coordinator role and run `resume` in the worktree. Read the handoff, the applicable
instructions and the project's canonical documents. Consider any mismatch before you
dispatch. Look at what interrupted work left behind before you continue it or replace a
worker. The Factory
[records a worker that ended](../docs/OPERATING_GUIDE.md#after-an-interrupted-invocation)
with one of your next commands.

When you replace another Coordinator, or return after being replaced, use
`resume --takeover` before any other delivery command.

## Deliver batches in the background

Use this route when the user asks Architect or Designer to stay in the conversation while a
Coordinator delivers through local landing. Decide for yourself how to group decisions, what
else to put in the brief and when to report. These rules hold:

- **Wait for go.** Show one line naming the batch, scope, important exclusions and local
  target, and wait for the user's explicit go for that batch. Agreeing with a detail,
  accepting specs, silence or a change of topic is no go. A changed scope needs a new line
  and a new go. One go starts one delivery. A batch that depends on another waits until that
  one has landed and is checked.
- **Say who reviews.** Run `roles verifier` in the delivery project with any overrides
  planned for the run, and name the reviewer in the same line. For Claude Code, also name the
  recipient, the review material and necessary rechecks, as below.
- **One owner per delivery.** Open one fresh Coordinator for each batch with the settings
  from `roles coordinator`, a self-contained brief and the user's go. Only it changes the run
  and dispatches work in the worktree, through verification, landing and cleanup. If a launch
  is uncertain, find out what started before you try again. A new chat for a run that has
  already started [takes its settings from that run](#return-to-a-run).
- **Stop on hold.** Pass a hold or a correction to the Coordinator at once. It pauses, checks
  for holds right before landing and reports what stopped. Look at the target before you say
  that a landing stopped. Paused work waits for the user.

> **Export** · Include all filtered rows, preserve the CSV columns and land on
> local `main`. Go also approves sending this change’s specs, relevant source,
> diff and check evidence to Anthropic via Claude Code for review and necessary
> rechecks.

Designer hands over the accepted commit and its worktree and stops editing there. Architect
stays read-only. The Coordinator creates a dedicated worktree and, before `start`, records the
agreement where the project keeps its requirements, with its accepted revision and the exact
binding paths. If the host cannot open a background Coordinator, say so and give the user the
same brief to open by hand. Correct a landed change through a new change, and a running one
with an [amendment](../roles/coordinator.md#work-within-the-agreement).

### Act on Observer issues

[The Observer](../docs/OPERATING_GUIDE.md#review-finished-runs-with-the-observer) can add to a
project's list of Factory issues. For example, OBS-1 says that the unit check ran out of time
in three runs and suggests splitting it.

Only the user approves or dismisses an issue, in any chat and in their own words. Record the
decision with those words:

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" observer decide OBS-1 approved --words "Go on OBS-1"
```

An approved issue becomes an ordinary change to Neumann Factory, with its own agreement,
verification and landing. Name the issue in the agreement and leave out details of the project
where it was seen. After it lands, its Coordinator records the fix on the list that holds the
issue. A later run shows if it held.

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" observer decide OBS-1 fixed --commit "$COMMIT"
```
