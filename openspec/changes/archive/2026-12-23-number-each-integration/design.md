# The number

Run saves the number of the last integration, starting at none. Pinning a
candidate raises it. Repeating `integrate` on the same pin does not. `Progress`
offers the number only while a candidate is pinned. Candidate, accepted inputs,
configuration and assignment attempt cannot change under a pin, so a matching
number stands for all of them, and a check does not save or compare them again.

`integrate` still compares the real checkout and inputs with the pin before every
check, a Verifier review and completion. The number replaces comparisons between
saved values. It does not replace looking at the checkout.

# What counts

- **Check.** The latest execution of a check ID under the pinned number counts if
  it passed, its capture was sound and its output files are intact. A check still
  saves what was observed while it ran: the checkout before and after, the command
  and, if its capture was unsound, the reason. That is a fact about the execution
  and never changes later.
- **Review.** The latest Verifier invocation of the run decides. It counts if it is
  settled with a registered report, was reserved under the pinned number for the
  check executions that are latest now, its report and capture are intact and the
  verdict is a pass without a blocking omission.

`integrate` runs again every required check that does not count. An altered
output therefore needs no step that withdraws it first. It still stops a Verifier
review and completion, as today.

# Owners

- **Run** owns the number, the pin and the sequence. It answers whether the run
  can complete, and which files that rests on.
- **Evidence** owns checks and the judgement of completion. Beyond loading and
  saving, aim for four operations: run a check, close interrupted checks,
  summarise, and explain what blocks completion. It gets the latest review from
  Sessions through Run and saves nothing about it.
- **Sessions** owns invocations with their reports. One operation takes a finished
  capture, validates it, including the form of a Verifier report, and settles it.
  `Producer`, `ReturnOutcome`, the report IDs and the comparison of producers at
  load have no purpose left.

Changes that no Builder report covers are recorded today by reading the wording
of history entries. Use saved values instead: the number and commit of the last
integration, and the number that a Builder's invocation carries. No integration can
happen while a Builder works, so its number is the same when it returns.

# Alternatives

Keeping the flags behind one tidier method shortens the interface and leaves
every update in place. Merging Evidence into Run removes the calls and makes the
largest module larger.

# Boundaries

The worker launch, its callbacks, the fresh retry, tracing and the replay of a
capture stay as they are. The review's changes 3 and 4 cover them.
The evaluator gets the smallest fix that keeps its reading of reports correct.
