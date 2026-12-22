# One module

`neumann_factory/observer.py` owns the brief, the question, the answer and the
issue file. Callers know four functions.

| Function | Use |
| --- | --- |
| `prepare(run, outcome, commit)` | Save the brief of a finished run. Returns its ID, or nothing when the Observer is off. |
| `review(root, run_id)` | Ask the Observer about a saved brief and update the issues. Returns what to print. |
| `issues(root, issue_id=None)` | Describe the issues that are not closed, or one issue in full. |
| `decide(root, issue_id, decision, words, commit)` | Record the user's decision, or the commit that fixed the issue. |

`observer on` and `observer off` keep the existing local Git setting. `switch` sets it.

# Where it runs

`tools/land.py land` calls `prepare` after the fast-forward and before cleanup,
because cleanup removes the worktree. It calls `review` after cleanup.
`neumann-factory cancel` calls both once the cancellation is saved. Neither can
fail a landing or a cancellation: a problem is printed and the command keeps its
own result.

The command waits for the answer, at most five minutes. Reviews in the prototype
trial took 10 to 31 seconds. A background process would need a lock, a retry
rule and a second place to report failures, and it hides today's failures. There is no automatic
retry. `observer review RUN` repeats a review from its saved brief, and replaces
what the earlier attempt recorded for that run.

# The brief

Run, Evidence and Sessions keep ownership of their records. Evidence adds the
checks that did not pass to its summary, with their output files. The brief holds:

- the outcome, landed commit, Factory revision and repairs used
- the original agreement, revised assignments and amendments
- the timeline from the run history, with any cancellation reason
- each check that did not pass, its time limit and the end of its output
- each Builder and Verifier report in full

It is plain text, saved as it was sent. A part over 12,000 characters is cut
and says so. The 54 archived runs need a median of 11,000 characters for their
agreements and reports, and 55,000 at most.

# The answer

The Observer returns a note on the run and a list of issues. Each has an existing
ID or none, a title, what happened, the smallest suggestion that would help and
how a later run would show that it did. It can also say whether a fix worked.

The question asks for at most one new issue per run, the costliest. It says that
an ordinary repair is the process working, and that the Factory records facts and
lets agents decide. Without that last point the Observer mostly suggests new
rules for agents to follow. It asks for a suggestion that removes the cause or
shows an agent a fact it lacked. These are instructions to the Observer. The
Factory does not reject an answer that departs from them.

The raw answer is saved before it is read. The Factory uses what it can and
reports the rest:

- An answer that is not the expected JSON changes no issue and is shown as it is.
- An issue with a missing part is recorded with that part marked missing.
- An unknown ID is recorded as a new issue, with the unknown ID shown.

No text length is refused.

# Issues

```text
<git-common-dir>/neumann-factory/.agent/observer/
  issues.json
  reviews/<run-id>/brief.md
  reviews/<run-id>/answer.txt
```

An issue has an ID such as OBS-3, a title, a suggestion, its check, its
occurrences by run, its decisions and one state: `open`, `approved`, `dismissed`
or `fixed`. One occurrence per run keeps the count honest. A recurrence can
improve the suggestion while the issue is open. Once the user approves it, the
approved wording stays. A dismissed issue
collects new occurrences without being raised again. The brief marks each
`fixed` issue with its commit and whether this run's Factory contains it. A
recurrence with the fix in place makes the issue `open` again.

Every review sees all issues except the evidence of closed ones. There is no
search. The file is written under one lock, and a review rereads it after the
answer arrives, so two landings cannot overwrite each other.

# Raising a suggestion

The landing prints new, recurring and reopened issues with their IDs. The
Coordinator includes them in its landing message in one or two lines, and says
nothing when there are none. It does not argue with them or act on them. The
Observer judges the Coordinator too, so `observer issues` shows the user the
same list without it.

The user decides in their own words. The agent they are talking to records the
decision with those words. Approval authorises an ordinary Factory change with
its own OpenSpec agreement, verification and landing. The agreement names the
issue and leaves out details of the project where it was seen. When it lands,
its Coordinator records the issue as `fixed` with the commit.

# Data

The brief goes to the provider in the Observer's role settings, under the same
opt-in as today. It is off unless the project turns it on.

# Proof before use

A throwaway prototype reviewed eight archived runs with the current Observer
settings on 22 December 2026, and six of them again with the instructions above.
Every answer could be read. With those instructions, it linked unit check
timeouts across two runs and an incomplete review diff across two others, and
found nothing in an ordinary run. The review diff problem is real: in the four
most recent archived runs the diff starts at the run's first commit, so work
committed before `start` is missing from it.

That tested the question and the brief, not this module. Delivery repeats the
trial with the finished module, in order, with an empty issue list outside this
repository's live one. Two things decide whether to switch it on: the list has at least one suggestion that the
user would act on, and ordinary runs add nothing. Archived runs in the earlier
flat format are converted by a throwaway script, because no Factory code reads
that format.

## Result

The finished module reviewed saved runs on 22 December 2026 with the shipped
Observer settings. Every answer could be read, in 10 to 30 seconds.

A first pass over 17 runs raised useful issues, but also one about a limit that
had cost two ordinary runs nothing. The role now asks for a cost that the records
show. After that change:

- Ten ordinary runs, picked by their records before the pass, added nothing.
- Eight runs with known trouble gave four issues: unit check timeouts without
  timings in three runs, a Verifier that could not write its report, the
  incomplete review diff in two runs and a helper mismatch that failed a review.

The last two are problems that the user had already approved fixing, found again
from the records alone. Both conditions hold, so the Observer stays on in this
repository.
