# Keep one conversation open

## Example

> Stay in Architect. Group related decisions. Show me one line per batch
> and wait for my “go” before a background Coordinator implements, verifies
> and lands it on local main. Keep me here for decisions.

| Conversation | What happens |
| --- | --- |
| “Could we remove `--run` from `roles`?” | Compare the options. No work starts. |
| “Yes, remove it. How would we get the saved settings?” | Keep the change open. The replacement lookup is unsettled. |
| “Use `resume` for the saved settings and revision. Let's discuss the repair budget next.” | Show the lookup recap and discuss the repair budget. No launch yet. |
| “Go. Why do we need a per-assignment limit?” | Send the lookup batch once. Answer the repair question in the same turn. |
| “Could we also rename a field in the output?” | Explore it. If accepted and safe to land later, put it in the next batch. |
| “An existing client depends on that flag. Hold the lookup change.” | Contact that Coordinator immediately. Confirm what has actually stopped or landed before reporting back. |

Designer uses the same approach. For example, settle which invoices and
columns an export includes in one draft. An independent change to the
invoice editor can proceed while the export is being verified.

## Choose a boundary by behaviour

Use one change for decisions that need each other to work, share a
migration, or would repeatedly rewrite the same interface and tests. Ask
whether this result could safely land if the next idea never shipped.
Split when both outcomes can stand alone. Inspect shared files for
conflicts. Two unrelated changes can often touch the same guide safely.

Lead with the questions most likely to change this outcome. For example,
settle where callers get the saved settings before reviewing an unrelated
flag. Let the user redirect the discussion freely. Carry forward what they
already agreed and surface just the decision still needed.

Keep an open batch inexpensive. Designer updates the project draft in its
worktree. Architect summarises settled choices in chat. Facts, alternatives,
open questions and deferrals stay distinct from decisions. No Coordinator,
Builder or run per answer. Avoid timeouts, batch sizes and an idle-time
trigger. A pause can mean the user is thinking.

## One decision to release each batch

When the outcome can stand alone, offer one line naming the batch, scope,
important exclusions and local target. Link the draft if available.
Use the acceptance discussion to establish the details and binding paths.
“Go” can confirm the presented agreement and authorise background delivery
through landing in one reply. Do not ask again for launch or routine
landing. The host and project still govern access and required approvals.

> **Lookup** · Remove `roles --run`, return saved settings and revision from `resume`, keep history file-based. Say “go” to deliver to local `main`.

Only an explicit go for the current recap releases work. Agreement with a
design detail, silence, a topic change or accepting the specs alone never
does. Continue independent discussion while waiting. Revise the recap when
the outcome changes. Clarify an ambiguous go if several batches are ready.
Do not repeat a launch on a duplicate reply. At wrap-up, mention unsent
work. A request to hold a batch keeps it unsent.

## Transfer once

- **Designer** uses normal acceptance, including the example, binding paths,
  delegated choices and exclusions. Commit the selected specs and send the
  existing worktree and revision-bound opening. Give the next design a
  different worktree. Leave the primary checkout available for landing.
- **Architect** stays read-only. Send the agreed outcome, invariants,
  intentional behaviour changes, example, exclusions and checks. In a
  dedicated worktree the Coordinator records the agreed scope using the
  project's normal spec process before starting the run. If recording it
  requires a new decision or the project requires review of the files, bring
  that point back to the conversation. Preserve the route through Designer
  when the change still needs design.

Use the installed host to open a fresh, independently addressable
Coordinator with the resolved settings and a self-contained brief. Include
the project, Factory revision, target, dependencies, local landing authority
and how to return questions and results. A host can require explicit
permission to open or message chats. Use the existing manual opening when
background launch is unavailable. Name the limitation. Never claim that an
unobserved launch succeeded or will survive closing the chat.

## Keep delivery stable

The Coordinator alone owns edits after handoff, run state, workers,
verification and the project's landing and cleanup procedure. Refresh the
target and relevant in-flight changes before relying on the code for the
next recommendation. If a change depends on an unlanded result, continue
discussing it and defer the recap until the result is present and checked.
Revisit dependencies on a relevant return or the next interaction. No polling
service or separate queue.

Keep compatible additions in a follow-up with its own recap and go.
Before launch, fold accepted revisions into the open draft. After handoff
send corrections to the same owner. Request a hold immediately if the
current delivery is unacceptable. A sent message alone cannot stop a landing.
Check for acknowledgement and inspect the target. If already landed, use
a new change. If still pending, the Coordinator stops affected work and
preserves evidence. A revised agreement after startup needs a new accepted
revision, a fresh recap and go, and a linked run with fresh checks and a
fresh verdict. Never revise accepted inputs inside a run or use replacement
to evade repair limits.

## Make progress visible

Keep a short reference in the conversation for each batch, its owner,
worktree and run ID when known. Give the user updates on handoff, a
decision, blockage and landing. Include the integrated commit and any
cleanup left. Surface significant decisions with evidence, trade-offs and
a recommendation. Handle routine repairs within the Coordinator.

On return or an uncertain launch, reconcile the host session, worktrees,
active or archived run records and target history before retrying. A run
can be complete without a landing. A missing worktree alone proves neither
success nor failure. Do not start a second owner for an uncertain handoff.
Use the existing takeover procedure when replacing one. No new source of
run state or project requirements.
