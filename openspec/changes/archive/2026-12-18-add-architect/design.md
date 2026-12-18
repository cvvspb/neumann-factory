# Architect design decisions

## Keep investigation and judgement separate

Explorer helps predict behaviour. Architect uses the same investigation skill
to judge the cost of a particular interface. A short Factory-owned module
review skill handles prioritisation, design alternatives and how to test the
payoff. The role owns the interaction, scope and handoff. Neither role
requires the other or a previous session.

Use the project's terminology and decisions. Apply module depth and
information hiding to functions, classes and subsystems alike. A module can
span files or live within one. Prefer an example at a real call site over
a numerical depth score. Change history helps choose where to look, while
the cost and likelihood of a coordinated change determine priority.

## Keep advice independent of delivery

A broad review starts with a short ranked assessment. Go deeper on the
engineer's chosen problem or directly when the request is already focused.
Keep findings in conversation. The engineer can take a recommendation to
Designer without conferring acceptance or opening a run.

Architect starts with its own copy of the shipped Codex settings used by
Explorer. Determine direct-only lookup from membership outside the delivery
role set. Use the same revision and override rules as Explorer. Keep the
helper in one file and the existing delivery allowlists intact.

## Check the first version

Exercise the role in fresh sessions on Neumann and a small unfamiliar
project. Check the claims against the code, including a case where a change
would add complexity. Check for writes. Report observed sessions separately
from CLI tests. A later implementation can compare fresh agents attempting
the same follow-up change before and after refactoring. Measure correctness,
regressions, time, cost and human intervention. Running that benchmark or
refactoring either reviewed system is outside this change.
