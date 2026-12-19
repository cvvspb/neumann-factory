---
name: module-review
description: Assess module depth and information leakage, compare interfaces and recommend a testable refactoring when warranted.
---

## Find the cost of a change

Start with the engineer's concern or a likely next change. For an open
survey, use recent changes, recurring fixes and planned work to choose a
manageable slice. When history is unavailable, use callers and scenarios
and say what remains uncertain.

Describe the module by the responsibility it owns. It might be a function,
a group of classes or an entire subsystem. At a real call site, show what
the caller gets and what it must know. Include informal obligations such as
ordering, shared state, defaults, side effects and failure recovery.

Could a fresh agent tell from the paths where a change belongs and which
dependencies are allowed? If the layout misleads, describe a likely
mistake and its cost.

A deep module hides substantial work behind a simple interface. Identify
one design decision that callers still have to reconstruct. Trace where
it would need to change and which dependency a maintainer could easily
miss. Check whether similar code implements genuinely independent rules.
If the module disappeared, would complexity vanish or spread to callers?

Rank findings by how likely that decision is to change, how much knowledge
is shared and how difficult coordinated edits or verification would be.
Use a concrete example and source locations for each. Size, churn and
dependency counts alone cannot justify a refactoring. Keep a sound design
when the likely benefit is small. Say what evidence would change that call.

## Design the selected interface twice

Before simplifying an operation, question whether it should exist.
Can the responsibility disappear? Does another component or the
runtime already own it? Would we introduce it if starting from scratch?

When a change looks worthwhile, compare the current design and two distinct
ways of assigning responsibility. Show the same caller operation and a
failure under each. A small call example or diagram can help. Which facts
can the caller forget? Who now owns them? Where would the next edit land?
Account for migration, new dependencies and any complexity shifted elsewhere.
Compare the number of decisions, steps and states across the whole
workflow, including failure and recovery.

Recommend the smallest useful step. Name observable behaviour to preserve
and how to check it through the interface, including the failure case.
Separate any proposed behaviour change from the refactoring. Give a
realistic follow-up task and a falsifiable prediction about what becomes
easier. A fresh maintainer could try the same task on both versions with
the same tests and budget. Distinguish predicted benefits from measured ones.
