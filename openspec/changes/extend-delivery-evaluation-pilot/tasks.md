## 1. Register and replay

- [x] 1.1 Materialise the six pinned candidates as existing case registrations. Verify artifact bytes, images, base revisions and grader identities. Keep slugify as an unscored smoke check and preserve old submissions' regrading.
- [x] 1.2 Add the two thin upstream grading recipes. Exercise the existing public-check relay and retain raw and named grader results. Verify that missing required tests withhold a pass even on a zero exit.

## 2. Admit and freeze

- [x] 2.1 Run the slugify smoke and probe the runtime export, omitted Git blobs, private paths and public-check environment for standalone, Coordinator and native workers. Demonstrate the session inventory, applied model and effort, and whole-attempt accounting on the pinned runtime version.
- [x] 2.2 Run reference and empty-patch admission for all candidates on the intended runtime. Retain named results, setup and grading durations, and rejection records. Replace defective cases under the accepted-input process before freezing.
- [x] 2.3 Freeze all six eligible cases. Verify that missing admission, asset drift or an excluded case blocks scored dispatch before either solver starts, while ordinary case comparisons still work.

## 3. Compare and report

- [x] 3.1 Document and exercise the model-free runner path, freeze receipt and repeat invocation. Verify timeout handling, unmatched accounting and infrastructure classification with focused fixture checks. Exercise matching settings, an unaccounted session, missing or mismatched effort, and a runtime version change.
- [x] 3.2 Run the first authorized live comparison as one paired round of 12 attempts against the freeze. Report correctness, timing and usage/cost, with completeness, coupling and file counts in separate fields. Retain live and fixture evidence separately under `evaluation/results/`.
- [x] 3.3 Run `python3 -m unittest discover -s tests -v` and strict OpenSpec validation for the delivered change.

### Locale replacement

The pinned Ansible locale empty-patch replay executed six of eleven required
tests. Five locale checks stopped at collection when the released test module
imported `ansible.module_utils.common.locale` from the accepted base. The
reference passed all eleven. The Coordinator recorded the rejection in the
local admission evidence. The user agreed to the unchanged Pro V2 Ansible
sysctl case as the replacement if it passes admission. The sysctl reference
passed all nine required checks. The empty replay ran all nine, with four
expected failures and five preserved passes. The manifest now pins that case.

### Live preflight

All six admitted cases froze with the evaluated Factory revision
`feb140447a8b803834d407a19192d5e5adfb17a1`. The runtime probe observed
`gpt-6.2-sol` at high effort across the standalone session, Coordinator, two
Builders, Verifier and Observer, with whole-attempt usage. The saved runtime
receipt failed because the collector could not verify the installed Codex
tool's structured shell results and process-poll links. The authorized transport repair qualified
the same six native launch paths on the repeated live preflight.

### Scored round

The repaired runner froze the same six admitted cases. The first scored
round retained 12 independently graded attempts, each with a 30-minute
solve window. All 12 matched the frozen settings and have whole-attempt
usage. Standalone won one pair and five pairs tied. The report and per-attempt
records are under `evaluation/results/scored-pilot-round-1/`. A model-free
repeat produced the same freeze receipt, and reuse of the existing results
directory was refused.
