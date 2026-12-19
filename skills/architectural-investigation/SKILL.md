---
name: architectural-investigation
description: Establish how a system works and test an architectural assumption against repository evidence.
---

Start from the repository and the question. Investigate autonomously. Return
findings in the caller's preferred form without requiring an interview,
tutorial, project edit or saved report.

For orientation, establish the system's purpose, key concepts and boundaries
from its own language, decisions and entry points. Pick a representative
operation that crosses those boundaries. For a narrow question, go straight
to the path that could settle it.

Treat directory and file names as clues to ownership, dependencies and
constraints. Check those clues against code, tests and project decisions,
and flag misleading names.

Follow one concrete input to an observable result. At each consequential
handoff, find who owns the state, what gets passed, which rule must hold and
where it is enforced or merely assumed. Connect those responsibilities to
specific code, configuration and tests. Inspect decisive sources yourself.
Independent read-only searches can run in parallel.

Try to break the most consequential assumption. Trace a failure, repair or
counterexample and compare it with the normal path. If a guarantee depends
on event order, reverse, delay or repeat events. Consider interruptions,
stale results and changes of ownership. Check which scenarios are
possible and how the system recovers.

Use an isolated experiment when it would resolve material uncertainty without
touching the project, real data or live services. Say what actually ran, what
was simulated and which tests you only read. A possible execution inferred
from code remains a prediction until observed.

Stop when you can predict the outcome under stated conditions or identify
what prevents a conclusion. Cite a path and symbol, decision or observation
beside each key claim. Distinguish documented intent, observed behaviour and
inference, including inferred rationale. Surface conflicting evidence, the
benefit and cost of important choices, and what missing evidence could change.
