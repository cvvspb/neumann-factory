# Design decisions

## The agent loads its own skills

Every fresh agent starts from its role instructions, whether the user opens it
directly, the Coordinator dispatches it, or it resumes a run in a fresh context.
It reads its base skills before starting the role's work. It reads a conditional
skill when the trigger in its role instructions occurs. Each Factory skill has
one shared installation outside automatic discovery. Different roles may refer
to that copy for different reasons. The directory layout is delegated to delivery.

| Role | Base skills | Conditional skills |
| --- | --- | --- |
| Designer | `grilling` | `domain-modeling` when shaping terminology, clarifying a domain relationship or recording an architectural decision |
| Current delivery roles | None | None assigned by this change |

The Designer uses the target project's glossary directly for settled terms and
drafts once the problem and one concrete success example are clear.

## The assignment can extend the role for one task

The Coordinator can name an additional skill, including a target-project skill,
and explain why the task needs it. The worker reads it when needed. Handoffs
carry decisions and references. A runtime may list skill names. To check context
use, inspect the prompts supplied to the agents and the files they actually read.

## Required procedures

Base and conditional describe *when* to load a skill. If a skill is unavailable,
the agent reports that and continues within its role. When the role or assignment
explicitly makes the procedure mandatory, the agent blocks the dependent step
and can continue independent work.
