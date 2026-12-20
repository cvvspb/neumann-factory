# Neumann Factory

Neumann Factory is a local framework for taking a software change from an idea
to working code with the coding agent you already use. You agree what success
looks like. A Coordinator manages implementation, review and repairs, so you
can step away without having to pass instructions between agents.

If you're still figuring out how the system works, [open Explorer directly](docs/OPERATING_GUIDE.md#explore-an-existing-project).
It traces behaviour through the project and helps you predict what a change
would affect. You can start without attaching the project or proposing a change.

If you're deciding what to refactor, [ask Architect to review the design](docs/OPERATING_GUIDE.md#review-modules-and-interfaces).
It shows where callers need to know too much, compares alternative interfaces
and suggests how to check whether the next change gets easier.

## Economy of attention

You often see the next change most clearly while you're thinking through the
first. You jot it down, then implement, verify and merge the first change.
When you come back, the note reminds you what you wanted to do. You may
still have to reconstruct the understanding that made it seem obvious.

With [background delivery](docs/OPERATING_GUIDE.md#keep-the-conversation-open-during-delivery),
you can follow that thought while it's fresh. When the Designer sums up
which invoices the CSV should include, you can reply, “Go. Should the
filename tell me which filters I used?” The Coordinator takes the agreed
change through to a local merge while you explore that question with the
Designer in the same conversation.

## Why give coding agents constraints?

A coding agent can make a reasonable guess about an ambiguous request, write a
test around that guess and report that everything passes. If the detail that
would have caught the mistake is buried in yesterday's chat, you end up doing
the review from memory.

Directory structure is a form of context. A path like `src/generated/invoice.ts`
prompts a fresh agent to check whether the change belongs in the generator.

A few deterministic rules help agents do better work. The Builder gets a
specific assignment and the version of the brief you agreed. The Verifier
starts from that agreement and pre-change behaviour, forming its own review
scenarios before reading the implementation or the Builder's account.
The Factory records which checks ran on which commit. Each agent can exercise
judgement within its role, and a new session can pick up from the saved record.

## What does “export the current view” mean?

Imagine you filter an invoice table to show overdue invoices, choose Export
and get a CSV full of paid invoices too. You'd like the file to match the
table. An optional **Designer** looks at how the export works today and asks
what should happen when the filtered results span two pages. You agree on an
example together. If 25 overdue invoices match, the CSV should contain all 25
and no paid invoices, even when only 20 fit on screen. The existing CSV columns
should stay the same.

The Designer writes that example into your project's usual change document in
a dedicated Git worktree. You can pause with the draft there and request a draft
checkpoint. Once you accept it, the Designer records the agreed specs in a commit
on the feature branch. The Designer merges them to the shared branch only if you
explicitly ask. [Spec-only merge procedure](docs/OPERATING_GUIDE.md#merge-accepted-specs-on-request)

A fresh **Coordinator** takes over the same worktree with the agreed scope,
exact spec paths and accepted Git revision. The Coordinator checks those files
and cites them in the original assignment before starting the run. You can close
the design chat after an ordinary handoff or keep discussing the next change
there with
[background delivery](docs/OPERATING_GUIDE.md#keep-the-conversation-open-during-delivery).

If you already have an accepted spec, you can go straight to the Coordinator.
Supply the accepted revision, exact spec paths and a dedicated feature worktree
if you have one. Otherwise, the Coordinator records a committed base on the
intended target branch with those exact spec versions and creates a dedicated
feature worktree before starting the run. Your primary checkout and local work
stay intact. You can also give the Coordinator a self-contained accepted
assignment. [Worktree setup](docs/OPERATING_GUIDE.md#create-a-feature-worktree)

The run starts in building with the saved assignment and no pinned candidate.
The Coordinator can immediately ask a **Builder** to update the export and
its tests. The Builder can choose how to reuse the filter. Changing which invoices qualify
as overdue falls outside the assignment. That boundary leaves implementation
decisions with the Builder and keeps a product decision in your hands.

Suppose the Builder's test passes with three overdue invoices. The Coordinator
integrates the reviewed commit, pinning it and capturing every configured check.
A fresh **Verifier** starts with your 25-invoice example and expects all 25
overdue rows in the CSV. The captured check covers three rows. Inspecting the
committed export code, the Verifier finds that the CSV would stop at row 20.
The Coordinator sends that finding back to the Builder in the same
conversation when available. The Builder checks the current checkout
before editing and returns a new report. The Coordinator integrates the
repaired commit and requests a new verdict on its captured checks.
The Verifier can continue the same conversation and revisit the 25-invoice
scenario alongside cases prompted by the repair.
To complete the run, every configured check and the review must pass on the same clean commit and
accepted inputs.

Each new run allows ten repairs across all assignments. If progress stalls,
delivery requires changing what you agreed or replacement work is needed after
the allowance is used, the Coordinator brings you the evidence and the
decision to make.

In the [recorded local demonstration](docs/DEMONSTRATION.md), a fresh
Coordinator picked up from the saved files and reran a check whose previous
pass belonged to an older commit.

## Try it on your project

You'll need local Git checkouts of Neumann Factory and your project, Python
3.10 or later on macOS or Linux, and a coding agent that can start fresh
sessions. For example, you can [start an Explorer chat](docs/OPERATING_GUIDE.md#explore-an-existing-project)
with a question about the existing export.

> Use the Explorer role from Neumann Factory at [Factory path]. Where does
> the invoice export get its filters, and does it share the table's page limit?

Set `FACTORY` to the path of the Factory checkout. From anywhere in your
project's Git worktree, look up the Explorer settings with
`python3 "$FACTORY/neumann-factory" roles explorer`.
To [target another checkout](docs/OPERATING_GUIDE.md#choose-a-project),
put `--project` and its root path before the command.

For delivery, [attach your project](docs/OPERATING_GUIDE.md#attach-a-project)
and name its documents and checks. To design a change, resolve the Designer's
launch settings and open that agent in your project.
Substitute the path to your Factory checkout and describe the problem as you
would to a colleague. [Choose role settings before launch](docs/OPERATING_GUIDE.md#choose-role-settings-before-launch)

> Use the Designer role from Neumann Factory at [Factory path]. When I filter
> the invoice table, the CSV still includes paid invoices. Look at how export
> works today and help me pin down what the file should contain.

To keep the conversation open during delivery, add this request when opening
Designer or Architect, or use it during an existing conversation.

> Stay in this role. Group related decisions and show me one line per ready
> batch. Wait for my “go” on each recap, then ask a background Coordinator to
> implement, verify and land that batch on local `main`. Only interrupt for
> decisions. Show the full picture when I ask.

When the batch uses Claude Code for verification, the recap also says what
the Verifier will send to Anthropic. Your go covers that batch and its
necessary rechecks within the stated scope.

Use the manual opening if your host cannot start a background Coordinator.
The [operating guide](docs/OPERATING_GUIDE.md#keep-the-conversation-open-during-delivery)
shows the exchange and how to recover an uncertain handoff.

For independent accepted changes in one project, use
[parallel runs in separate Git worktrees](docs/OPERATING_GUIDE.md#run-independent-changes-in-parallel).
Each feature's Coordinator checks and lands its own change on the shared local
branch, then archives the run record and removes its worktree and local
feature branch.

Enable [project-local Observer feedback](docs/OPERATING_GUIDE.md#use-project-local-observer-feedback)
to review occasional interactions, including conversations without a run.
A pending suggestion can appear in the next Factory terminal chat in the
same project. “Go OBS-12. Should the CSV include hidden columns?” approves the
stated Factory change and any disclosed Factory review for separate local
delivery, then continues your conversation.

## Compare deliveries

The [evaluation pilot](evaluation/README.md) compares standalone Codex with a
selected Factory revision on the same accepted Django change. It saves each
submission and grades it independently in Docker.
