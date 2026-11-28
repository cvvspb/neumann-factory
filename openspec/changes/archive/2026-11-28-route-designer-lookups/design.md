# Design decisions

## Each interview instruction has one owner

At the point where the Designer loads `grilling`, scope it to conducting
interview rounds. The skill owns question grouping. The Designer role owns how
to investigate project facts and when to draft, close and hand off a change.
This lets the Designer draft once the problem and one success example are
clear, then continue the interview using that draft. User acceptance still
precedes the implementation handoff.

Read the role alongside both skills when editing it. Keep the trigger for
loading `domain-modeling` and the target project's conventions in the role.
Leave reusable glossary and ADR techniques in the skill. A reference or a
scoped exception is sufficient wherever two instructions would otherwise teach
the same procedure or prescribe different actions.

## The Designer chooses the route

Put the lookup rule in `roles/designer.md` and explicitly give it precedence
over the grilling skill's dispatch instruction. The trigger is whether a known
observation can settle the question. A large checkout can still have a cheap,
decisive test. A small checkout can have two conflicting implementations.

A delegated investigation is a read-only research task in the host runtime.
The Designer may supply the full design conversation when earlier nuance
matters, or a focused brief when the question stands alone. In either case,
name the decision and invite findings that challenge the brief. The Designer
may revisit a result with the same worker or read the cited evidence itself.
Reconsider a standing Researcher role if a second role needs this behaviour
or repeated failures reveal a need for standing worker instructions.

## How to judge the change

The Coordinator runs four fresh Designer sessions, one per instruction version
and case. A script supplies the user's opening and the replies appropriate to
the Designer's questions. Only the current reply is shown to the Designer.
Hold the model, settings, host capabilities, target checkout and reply script
fixed within each pair. Before either run, record the decisive facts and
expected outcomes separately from the Designer's brief.

| Case | Evidence of a good decision |
| --- | --- |
| Identify a failed check | Shows the check from the handoff and closes on confirmation. The candidate handles the lookup directly. |
| Invoice exports disagree on page two | Finds and substantiates both behaviours and asks which one the user wants. Once a scripted reply supplies a concrete success example, produces a draft while a secondary choice is still open. |

Judge the decisions first. Where both versions get them right, accept higher
total token use on the broad case if it materially reduces the research
content entering the Designer chat and the narrow case stays cheap. Record
Designer context, total agent usage and elapsed time separately. Where context
counts are unavailable, compare the volume of lookup results and worker
reports actually seen by the Designer and label that measure as a proxy.
The Verifier grades observable actions against the prepared expectations using
the transcript, tool calls and produced files. It also checks the candidate
role against both skill texts for duplicated rules and ambiguous precedence.
The Coordinator gives the user a short verdict with evidence and any limits.
If a pair is ambiguous, rerun that pair once and report any remaining
uncertainty. Both interviewing and grading are automated for this comparison.
