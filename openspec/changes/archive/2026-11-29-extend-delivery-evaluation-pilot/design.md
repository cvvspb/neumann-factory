## Fixture manifest

[fixtures.json](fixtures.json) identifies the six preselected candidates and the unscored smoke check. The source pins select the upstream briefs, reference patches, graders, grading tests and expected test lists byte for byte. The Django task versions are separate from the SWE-bench harness pin. The Ansible pins come from the published Pro V2 task tree and the task images at that release. All six scored images use Linux amd64. Verify the repository base and effective image on the runtime used for the pilot.

Classify each case before any scored attempt. **Completeness** describes the spread of required behaviours: focused, several distinct obligations, or broad coverage across cases and paths. **Coupling** describes what must work together: local behaviour, a shared contract or dependency between components, or integration across execution paths. The manifest records the reason for both labels. Reference file count is the number of distinct paths changed by the upstream reference patch, including any changelog. Record the same count for each frozen submission. Keep both counts separate from the two labels and from the grade.

## Reuse the runner and upstream graders

Register the fixtures through the existing `evaluation/cases/` interface. Resolve the selected case files from their pinned revisions and hash all bytes used by registration, including the public check, private assets, adapter and upstream grader. Reuse `delivery.py` for isolation, submission capture, batch resources and reports. Keep task-specific commands in case-local recipes and dispatch by registered case data. The existing smoke recipe and grading identity continue to support smoke checks and legacy regrades.

For each grade, use a fresh instance of the pinned image at its native workspace, `/testbed` for Django and `/app` for Ansible. Verify the base and apply the frozen patch through the upstream replay procedure. Keep candidate changes uncommitted in the grader so upstream test-file restoration still uses the base. The recipes only stage inputs, invoke upstream code, capture evidence and translate its results to the existing per-check observation format.

The existing grader applies a patch at `/workspace` before running a recipe. A recipe that owns native replay receives the frozen patch in the pristine image without that preliminary apply. Use one opt-in case setting if this needs a shared runner change. Preserve the existing observations contract and legacy regrade path. Keep grading time limits separate from the solve budget and allow the upstream verifier's configured interval where specified.

- **Django.** Run the case's byte-identical `eval.sh` with its embedded test patch, capture combined test output and invoke the pinned SWE-bench harness's Django parser and `pass_and_fail` resolution. Use `tests.json` as the source of exact test IDs, including any docstring labels. Retain the upstream report and raw output.
- **Ansible.** Stage the published `tests/` bundle as `/tests` and invoke its `test.sh` on the pristine image with the replayed diff. Preserve the upstream verifier result, `output.json` and the raw runner logs under `/logs/verifier`. Read the fail-to-pass and pass-to-pass lists from the pinned config in their published format. No Harbor agent is needed for evaluation. The local pilot uses the upstream verifier with its own 30-minute solve window.

Grade each submitted patch once with the same path used in admission. Require upstream full resolution and observed passes for every required test in both lists. Passes require named results with evidence of execution. A missing, skipped or unparseable required result cannot become a pass. Preserve the upstream verdict and distinguish candidate test failures or rejected submissions from infrastructure errors such as an unavailable image, broken grader execution or incomplete evidence. Preserve the raw diagnostics so a missing result caused by the candidate can be distinguished from one caused by the runtime. A local checkout or container path adaptation must preserve the original assets, environment and semantics.

### Keep the registry outside solver access

The runner reads the full maintainer checkout. The Factory solver receives the existing read-only, allowlisted export of the pinned helper, workflow and roles. Its Git metadata preserves the pinned revision and the exported definitions. There is no origin remote, shared object store or access to the maintainer checkout. Stage reference patches, held-out tests, grader files and related evidence exclusively on the runner and grader side.

Give both solvers the exact brief, shallow base checkout, ordinary tools and the same offline public check through the current relay. The relay runs only public base-tree checks. Treat its container filesystem and returned output as solver-accessible because the check can execute candidate code. Keep general network access and benchmark lookup tools disabled. Factory owns Builder and Verifier dispatch, any advisory Observer, repairs, checks and completion. Its verdict is recorded as a claim alongside the independent evaluation.

Before scored dispatch, probe the actual standalone and Coordinator environments and native worker permissions. Use harmless canaries to verify that maintainer and grader files are unreadable, that Git cannot retrieve an omitted private blob even with its object ID, and that private assets are absent from the public-check environment. Verify that the expected pinned Factory definitions and public check still work. Keep the existing check for private material embedded in exported files. Block scored dispatch if a probe exposes private material.

## Admit and freeze before paid execution

1. Fetch artifacts and images by pin. Record artifact hashes, the effective platform, base, image digest and ID, grader and adapter identities, and Docker/runtime versions. Prepare both solver checkouts and test the public relay on the intended host. Confirm that the isolated verifier can use the published dependencies offline.
2. Use the existing calibration path to replay the upstream reference and empty patch in separate fresh instances of that same image. Record setup through workspace readiness and grading from replay through verdict as separate durations for each replay. Retain patch hashes, commands, upstream reports, raw logs and named status results.
3. Admit only when the reference resolves with every expected fail-to-pass and pass-to-pass test observed passing. Confirm that the empty patch runs those same named tests, stays unresolved because at least one fail-to-pass test exposes the stated defect, and preserves the expected pass-to-pass checks. Verify the actual failures against the brief and pin the resulting baseline vector. An import, patching, collection, skip, or environment failure does not establish this baseline. Retain the exact upstream test IDs and lists.
4. Record a transient runtime failure as infrastructure and allow a logged repeat with identical pins. If qualifying a case requires editing its brief, tests, reference solution or environment, reject it. Before freezing, record the reason and select an unchanged upstream replacement with comparable completeness and coupling. Apply the same admission procedure to it and agree any manifest revision through the accepted-input process.
5. Freeze the ordered six admitted case IDs, pins and admission evidence identities as one suite before launching either solver on any scored case. Bind the comparison invocation to this frozen selection and refuse a missing, stale or incomplete admission. Use the existing job limit and a suite-wide preflight ahead of paid dispatch. Retain the per-case checks and ordinary per-case scheduling for ad hoc comparisons. Save the freeze receipt with evaluation evidence. A later runtime failure stays visible on the frozen suite and cannot trigger a substitution.

The original locale candidate failed admission. Its released test patch imported the new helper during collection, so five of the eleven required tests could not execute on the empty patch. The reference passed all eleven. The recorded baseline rejected the case despite reproducing four named packaging failures. The agreed unchanged Pro V2 replacement is the Ansible sysctl multiline-parsing case. Its empty patch reproduced all four named defects and preserved all five regression checks. Its reference passed all nine checks. [Pinned locale test patch](https://github.com/scaleapi/SWE-bench_Pro-os/blob/66f92766bba642462d4bbe5479e83f91f9211862/v2/tasks/instance_ansible__ansible-415e08c2970757472314e515cb63a51ad825c45e-v7eee2454f617569fd6889f2211f75bc02a35f9f8/tests/test_patch.patch) · [Upstream release gate](https://github.com/scaleapi/SWE-bench_Pro-os/blob/66f92766bba642462d4bbe5479e83f91f9211862/v2/GATE.md)

## Run and read the paired pilot

### Establish model matching

Freeze the runtime version, concrete model ID, reasoning effort and rate
basis in the evaluation manifest. Explicitly request the comparison settings
for standalone, Coordinator and all worker roles the eval can use. A Codex-only
comparison explicitly selects Codex for the Verifier. Use the runtime's
supported native launch controls and demonstrate on those paths before
scored dispatch that the driver can identify each session and recover its
applied model and effort. An updated runtime version requires fresh preflight.

The driver enumerates solver sessions from attempt-scoped, driver-private
runtime records. Link the standalone and Coordinator sessions and each
worker by runtime session ID, including repairs, nested workers and any
Observer. Record requests separately from applied settings. Use runtime
evidence of applied settings for the comparison. If the runtime reports a
different spelling for a concrete model, accept it only when runtime
evidence establishes that both names identify the same model.

A pair is matched when all its sessions match the frozen settings. A known
difference makes an attempt mismatched. Missing settings, an incomplete
session inventory or a runtime version outside the preflight make it
unverified. Keep mismatched and unverified pairs out of the model-matched
comparison and retain their available patches, grades and diagnostics.

### Run and report attempts

Use one paired round initially, giving 12 scored attempt records. Give both methods equivalent resource limits and start their 1,800 seconds at ready-brief handoff. Include all work, public checks and repairs in that clock. Setup, queue time and independent grading stay outside it. Preserve runner ownership of timeout and cleanup and freeze only eligible submitted patches. Any late patch is diagnostic. Run the smoke fixture separately without a model using the existing fixture driver or calibration command.

Use the same attempt-scoped runtime session records for usage accounting. Preflight that the runtime exposes usage for those sessions. Use whole-attempt totals if provided. Otherwise sum disjoint session totals once, accounting for cumulative events. Use runtime-reported cost or a pinned rate calculation when available. Report known partial usage and mark unavailable totals or cost unknown, including on interrupted attempts.

For every attempt retain solve elapsed time, total elapsed time, component timings, usage and cost coverage, grading result, and final status. Count agent failures and solve timeouts as unsuccessful deliveries. Report infrastructure failures separately as ungraded or incomplete pairs. Summarise Factory wins, standalone wins, ties and incomplete pairs in manifest order, with the completeness and coupling labels and file counts. Show the number of checks passed in each upstream test group as diagnostics, with the full pass requirement for scoring. Frame the results as exploratory across two projects. Public tasks may be familiar to models, and one pair per case cannot establish a causal or repeatable performance difference. Repeat a paired round with the same freeze receipt and recorded settings in a new results directory, preserving the original attempts.
