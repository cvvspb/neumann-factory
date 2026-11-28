## 1. Prepare one case

Use the Django `slugify` issue in SWE-bench Lite (`django__django-12983`, target commit `3bc4240d979812bd11365ede04c028ea13fdc8c6`). Leading and trailing dashes and underscores should be stripped, while separators inside a slug keep their existing behaviour. Use the issue as the delivery brief and reuse its existing acceptance and regression tests. The scope is the stated behaviour. [Dataset case](https://huggingface.co/datasets/SWE-bench/SWE-bench_Lite/viewer/default/test?row=68)

Before either attempt, confirm the grader detects the bug on the starting revision and passes the known fix. Map each required outcome to a check. A brief that also requires changes to instructions or documentation needs checks for those outcomes before it can be scored in full.

## 2. Give each solver a fresh attempt

The operator invokes a small evaluation runner on the host. It uses Docker to prepare a fresh workspace for each solver from the same target commit, accepted documents, image digest and platform. The host Docker socket stays with the runner. The Factory revision used to perform the work is a separate pin from the target commit being changed.

Use standalone Codex in one session with its ordinary coding tools and delegation disabled. For the Factory attempt, its Coordinator receives the same brief and directs its Builder and Verifier as usual. Both solvers may inspect, test and repair their work. Record the runtime and requested and observed model settings where available. Per-role model selection (NF-3) can support a later comparison that holds models constant.

The runner gives each solver one attempt with a 30-minute wall-clock limit, starting when the solver receives the brief in its ready workspace. All roles, checks and repairs share that window. The runner freezes the submitted change when the solver finishes or records a timeout if the deadline passes without a submission. A solver's failure or timeout stays in the comparison.

## 3. Grade and compare

For each submission, the runner starts a clean container from the same image, applies the change to the pinned target and invokes the independent grader. The grader uses deterministic code to turn the frozen test results into a verdict. The runner preserves the submission, evidence for each result and the solver's completion claim. A saved submission can be regraded without a model call or human scoring.

The primary result is whether all required checks passed without human rescue. Rescue means a person had to steer or repair the delivery after the attempt began. Record it separately from the checks so a correct assisted delivery remains visible. Flag a false completion when the solver claims success and a required check fails. A missing result prevents an overall pass.

Show the primary result, elapsed time and cost for each solver. Include available usage and mark unavailable figures as unknown. If both deliver correctly without rescue, they tie on the primary result.

Compare two Factory revisions by repeating the procedure on the same external case. Give solvers access to the starting checkout and brief, keeping later target history, the reference patch and held-out checks out of their accessible files and tools, including their Factory installation. A historical Factory case whose solution ships in a solver can illustrate grading but cannot establish which solver delivered better. A public benchmark case may also be familiar to the models. One case establishes that the comparison works.
