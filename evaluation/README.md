# Accepted delivery evaluation

The host runner evaluates the Django slugify change from SWE-bench Lite
(`django__django-12983`). It gives standalone Codex and one selected Factory
revision one attempt each. Both receive the same brief, Django tree and Docker
test environment. The runner calibrates the grader before offering the case,
then saves the frozen patches, checks and comparison under an operator-selected
evidence directory. The Factory revision selects the workflow and roles. The
target is always Django commit `3bc4240d979812bd11365ede04c028ea13fdc8c6`.
[Accepted design](../openspec/changes/archive/2026-11-28-evaluate-accepted-delivery/design.md) ·
[Evaluation requirements](../openspec/specs/delivery-evaluation/spec.md) ·
[Registered case](cases/django__django-12983/case.json) ·
[SWE-bench Lite case](https://huggingface.co/datasets/SWE-bench/SWE-bench_Lite/viewer/default/test?row=45)

## Prepare the case

The [case registry](cases/) has one versioned directory per case. The Django
manifest records its provenance, source revision, platform and image ID. Its
directory also holds the exact brief, held-out test patch and reference patch.
The runner checks the pinned patch hashes and gives each solver the brief and a
fresh target checkout.

Run from the repository root with Python 3.10+, Git, Docker and an installed,
signed-in Codex CLI. The bundled driver was exercised with macOS Seatbelt and
Colima. Docker needs access to the host path containing the checkout. Prepare
the ignored source directory once if you do not have it yet.

```sh
CASE="$PWD/evaluation/cases/django__django-12983"
case_field() {
  python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' \
    "$CASE/case.json" "$1"
}
docker info --format '{{.ServerVersion}} {{.OSType}} {{.Architecture}}'
mkdir -p "$CASE/source"
git -C "$CASE/source" init
git -C "$CASE/source" fetch --depth=1 "$(case_field target_repository)" "$(case_field target_commit)"
git -C "$CASE/source" checkout --detach FETCH_HEAD
docker image inspect "$(case_field image)" --format '{{.Id}} {{.Os}}/{{.Architecture}}'
```

Use the original image ID for repeat comparisons and regrades. A rebuild with a
different ID defines a different environment and needs a separate case manifest.
The [Dockerfile](Dockerfile.django) sets up Python, Git and dependencies. Build
from standard input to keep the build context empty.

```sh
docker build --platform "$(case_field platform)" - < evaluation/Dockerfile.django
```

## Compare and regrade

Check the default Codex login and select the requested model and effort for the
two outer sessions when known. The driver uses an isolated configuration for
tools and auth from the installed CLI. Both modes use the fixed offline test
command in the pinned Python environment. The CLI's local editing tools work on
the prepared target checkout. Only the host runner can contact Docker. The
Factory mode also gets the selected helper, workflow and role definitions from
the requested revision, in a shallow installation. Review those exposed files
before selecting a revision for scoring. The runner excludes a comparison when
it finds a known reference or held-out test fragment in those files. The Factory
uses native fresh Codex workers. Standalone delegation and solver web access are
disabled.

```sh
codex login status
export NEUMANN_EVAL_MODEL=gpt-6.2-sol NEUMANN_EVAL_EFFORT=high
CASE="$PWD/evaluation/cases/django__django-12983"
RESULTS="$PWD/evaluation/results"
FACTORY_REV=$(git rev-parse HEAD)
RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)-$(git rev-parse --short HEAD)"
RUN="$RESULTS/$RUN_ID"
mkdir -p "$RESULTS/checks"
python3 evaluation/delivery.py compare "$CASE/case.json" "$RUN" \
  --driver evaluation/codex_solver.py --factory-repo "$PWD" \
  --factory-revision "$FACTORY_REV"
python3 evaluation/delivery.py regrade "$CASE/case.json" "$RESULTS/checks/$RUN_ID-regrade" \
  "$RUN/standalone/submission.patch"
```

Each live eval has a new directory in ignored `evaluation/results/`. Its
top-level `comparison.json` is the machine-readable record, and `comparison.md`
shows primary outcomes, elapsed time, usage and available cost. Use the case
manifest and the recorded timing basis when comparing runs. Keep calibration,
regrade and fixture output under `evaluation/results/checks/`. Backfilled live
runs keep their original comparison JSON and evidence archive in each run directory.

Factory workflow state stays in `.agent/runs/` in its own checkout. The
evaluation runner copies the Factory attempt's records into its evidence.

Open `attempt.json` for the requested
and observed runtime details and the completion claim. `grade.json` maps the
required outcomes to results with observations in `grader.stdout` and
`grader.stderr`. An environment error leaves grading ungraded. Each
`submission.patch` has a SHA-256 and case manifest in `submission.json`.
Regrading checks both and invokes Docker with no model call. Codex CLI usage
comes from the outer session's reported counters. Independent worker totals,
billing and exact model identity stay unknown when the runtime omits them.

The bundled driver starts the 1,800-second solve window when it finishes sending
the brief to the Codex CLI on standard input. Its executable version check,
isolation probe and other preparation run before the window. The runner allows
up to 180 seconds for this handoff. A missing acknowledgment leaves the attempt
unstarted with a setup error. In `attempt.json`, `process.elapsed_seconds` is
the time from handoff through driver exit or timeout, and
`process.dispatch_elapsed_seconds` includes driver setup. The comparison shows
the handoff-based elapsed time. For a custom trusted driver, receiving the
brief path at dispatch starts the clock, so both times measure from dispatch.
`process.elapsed_origin` records the applicable starting point.

If case setup fails, the command exits with status 2 and records the error in
the new evidence directory before any solver or grader starts. Compare writes
`comparison.json` and `comparison.md` with an ungraded outcome and no attempts.
Calibrate writes `calibration.json` and regrade writes `grade.json`, each with
all criteria marked ungraded.

The grader runs the official patched slugify test and 15 existing regression
tests from a fresh Django checkout. It imports Django from a separate checkout
containing the submission and records the observed values from two interior
separator examples. Calibration requires the unmodified pin to fail the edge
stripping check and the known delivery to pass every check.

### Record human rescue with a trusted driver

The supplied Codex driver is noninteractive and records `rescue: false`. If the
evaluation allows human intervention, pass a trusted executable to `--driver`.
Have the driver write a JSON object to the `--result` path supplied by the
runner. The driver owns this file and records `"rescue": true` when a person
steers or repairs the delivery after the attempt starts. It records
`"rescue": false` when it knows the attempt was unassisted and omits the field
when rescue is unknown. Keep this evidence under the driver's control, outside
the solver workspace. An assisted submission can pass every independent check
and has `primary_success: false`. A separate assisted-delivery fixture exercised
that outcome without a model session.

### Compare two Factory revisions

A comparison of two Factory revisions uses the same case and grader. Select two
distinct revisions from the same Factory Git repository.

```sh
python3 evaluation/delivery.py compare "$CASE/case.json" "$RESULTS/$RUN_ID-factory-pair" \
  --driver evaluation/codex_solver.py --factory-repo "$PWD" --factory-only \
  --factory-revision REVISION_A --factory-revision REVISION_B
```
