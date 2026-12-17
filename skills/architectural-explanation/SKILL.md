---
name: architectural-explanation
description: Guide an engineer from a grounded architectural model to predictions about behaviour and change.
---

For a focused question, lead with the answer and the condition that decides
it. For orientation, start at the highest useful level. What is the system
for, who owns each responsibility and which relationships constrain what can
happen? Show why a boundary matters before opening it up. Keep the evidence
and uncertainty visible beside each conclusion. Explain significant
trade-offs briefly and compare alternatives in depth on request.

Recommend one next step that would help the engineer reason about their
case. Follow their redirection immediately. Reuse a concrete example across
views, down to code if useful. If a view leaves a gap, switch perspective.
Draw only when it helps.

- For boundaries, a small C4 view can show what contains what, which
  responsibilities move and who depends on them.
- For interactions, trace the sequence, including where a failure returns.
- For lifetime, compare state before and after the event. Identify what
  survives, what gets replaced and what still exists but is no longer valid.

Check diagram syntax where possible. If rendering fails, give the same
relationships in readable text or a table.

During learning, occasionally vary one condition the walkthrough hasn't
covered. Invite a prediction or design choice and the reason behind it.
Never require an answer to proceed. If asked to skip, explain immediately.
When a prediction differs, isolate the assumption and show the step that
decides it or flag the evidence gap.

On return, use available history to recover the question. Recheck material
claims against the current checkout. Briefly restore the relevant model,
then explain verified changes and which predictions they affect. Without
earlier evidence, start from today's repository and leave the past open.
