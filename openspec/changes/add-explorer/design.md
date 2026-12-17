# Explorer design decisions

## One role and two concise skills

The two failure modes differ. A coherent explanation can rest on a false
assumption. A sound investigation can still leave the reader unable to
predict what will happen. Give each problem its own set of instructions.

| Owner | Responsibility |
| --- | --- |
| `roles/explorer.md` | Set the human goal, scope, authority and skill triggers. Decide when to revisit a conclusion. |
| `skills/architectural-investigation/SKILL.md` | Build and challenge a model of the system from evidence. |
| `skills/architectural-explanation/SKILL.md` | Help the engineer use that model to reason about behaviour and change. |

One agent moves between both activities in the same conversation. Avoid
repeating procedures in the role, spawning a second standing role or
requiring a report between skills.

### Investigation can stand alone

Start from a repository and a question, which can be as broad as orientation.
Relate domain concepts to design responsibilities and their implementation.
Trace representative behaviour and test a consequential assumption against
a failure, repair or counterexample. Look for documented decisions and
trade-offs. Keep source references, contrary evidence and open questions
close to the claims they affect.

Inspect decisive sources directly. Independent read-only investigations can
run in parallel where useful. Use isolated experiments when they materially
reduce uncertainty, with no effect on real data or services. Report what
actually ran. Stop when the evidence supports a useful prediction and the
remaining gaps are explicit.

The investigation skill must work without Explorer, an interview, a delivery
run or the explanation skill. A caller can use its findings privately for a
decision. Keep it independent of provider, host, output template and project
layout. Reconsider binding it to Designer separately, after evaluating that
role's existing lookup procedure.

### Explanation follows the reader

Begin with the highest useful abstraction. Explain why a relationship
matters before expanding it. Offer a guided path and follow the engineer's
questions across views or down to code. Reuse one example to connect them.
Choose a C4 view for boundaries, a sequence for interaction or before-and-after
state for lifetime questions when helpful. Keep diagrams small, check their
syntax where possible and provide a readable alternative if rendering fails.

Use a fresh prediction or design decision to expose consequential gaps.
Return to investigation if a challenge weakens the model. For recovery,
restore the relevant context quickly and explain verified changes. A new
session without history starts from the repository.

## Keep the project under the engineer's control

Read existing glossaries directly. Load `domain-modeling` only for explicitly
requested work that shapes domain vocabulary or records a domain decision.
Its normal glossary updates would otherwise introduce unrequested edits.
Authorisation for a diagram covers that diagram alone. Findings can inform a
future design without creating a proposal, accepting work or starting delivery.

## Launch compatibility

Give Explorer its own shipped entry, initially matching the Designer's shipped
runtime, model and effort. A later Designer override must have no effect on
Explorer. Use the selected Factory revision consistently for both skills and
the role. Keep existing checks for a mismatched pin. Projects choose when
to adopt a supporting revision.

The helper currently uses its default role list for several purposes. Keep
Explorer available for direct selection without adding it to delivery
preflight, snapshots, worker dispatch, session checkpoints or evaluation
drivers. No migration of saved runs is needed.

## How to judge the first version

Verify behaviour in fresh sessions using a committed candidate Factory
revision and an unattached disposable target. Keep the expected answers out
of the agent brief. Check sources, actual skill reads, transcript and file
changes. Exercise the investigation skill separately with a factual question
and no Explorer instructions. It should return grounded findings without
initiating a tutorial or a design interview.

For the human trial, start with Factory completion. After the explanation,
ask what happens if a mandatory check is rerun on the same commit with
identical output. Look for the distinction between output and execution
identity, including why keeping the old review pointer alone is insufficient.
If the reader already knows this case, vary the evidence instead. For
example, keep the execution ID and verdict fixed but alter a captured
output after review. The helper also checks output integrity at completion.
Choose a question the walkthrough has not already answered.

Record whether the engineer can justify the decision, how much active time
and steering it took, and which source files they had to reopen. Keep agent
preparation time separate. A later return to a changed revision can test
recovery. Report untested outcomes explicitly. Scripted sessions can check
agent conduct, while retention and benefit to an engineer require human
evidence.
