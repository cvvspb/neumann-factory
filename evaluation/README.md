# Accepted delivery evaluation

An evaluation compares how solvers deliver the same accepted change. The
current runner executes one case and its solvers sequentially. The case shipped
with the pilot is the Django slugify change from SWE-bench Lite.
[Registered case](cases/django__django-12983/case.json) ·
[Evaluation requirements](../openspec/specs/delivery-evaluation/spec.md)

## How an evaluation works

1. Pick a case and the solvers to compare. The case pins the brief, starting
   revision and Docker image. A selected Factory revision supplies the workflow
   and roles.
2. The runner checks that the private grading material is outside solver
   access and calibrates the grader. The untouched target must fail the expected
   check, and the reference fix must pass.
3. Each solver gets its own fresh checkout, the same brief and public checks,
   and up to 30 minutes to solve. Codex runs on the host. Docker provides the
   pinned environment for setup, public checks and grading.
4. The runner freezes the submitted patch, grades it in a fresh environment,
   and saves the evidence. Primary success means passing all required checks
   without human rescue. The report also shows elapsed time, usage and any
   available cost.

## Where the data lives

| Data | Location | Retention |
| --- | --- | --- |
| Case definitions, briefs and grading inputs | `evaluation/cases/<case-id>/` | Versioned in Git |
| Prepared target source | `evaluation/cases/<case-id>/source/` | Ignored by Git and reused across runs |
| Pinned images | Local Docker daemon storage, inside the Docker VM when using Colima | Reused for future runs and regrades |
| Solver checkouts, driver scratch and grader staging | Temporary directories within the run directory in the current pilot | Removed during normal teardown |
| Setup, test and grading containers | Local Docker daemon storage | Temporary containers created by the host runner or its driver |
| Saved submissions, reports and logs | `evaluation/results/<run-id>/` | Kept locally and ignored by Git |
| Calibration, regrade and fixture output | `evaluation/results/checks/` | Kept locally and ignored by Git |

Start with `comparison.md` for the results. The solver subdirectories contain
`attempt.json`, grading evidence and the frozen `submission.patch`. The runner
copies the Factory attempt's `.agent/runs/` records into its evidence. If the
runner cannot freeze a submitted patch, it can retain the checkout as
`uncaptured-workspace/` and note it in `attempt.json`.

## Parallel batch defaults and cleanup

The parallel runner described in the [accepted batch design](../openspec/changes/parallelize-delivery-evaluations/design.md)
will start with **two jobs** across all selected cases and solvers. A slot can
hold case calibration or one solver attempt through grading. Both solvers can
therefore run on the same case, or the slots can serve different cases.
`--jobs N` will override the configurable default for one run, and `--jobs 1`
will run sequentially.

Prepare each case's pinned image and source before running the batch. Setup,
public checks, calibration and grading run offline inside the case's image.
Cases that need a separate service container or a live API are future work.
The host's Codex CLI still connects to its model service.

For the first runs on the 16 GB development laptop, use the existing 4 GiB
Colima memory allocation. Docker reports about 82 MB for the pinned local
Django image. Cases with more dependencies can use substantially larger
images. Each case pins the image its dependencies require. Image size is a
storage figure. The Colima allocation controls runtime memory.

Batch scratch will live in `evaluation/results/<batch-id>/.scratch/`. The
runner will label its Docker containers by batch, stop any remaining workers
on exit, remove the batch's containers and then remove scratch. The reports
and frozen submissions will stay in the batch directory. If a forced kill,
reboot or Docker outage leaves temporary resources behind, the batch's cleanup
operation will let the operator retry once the batch has stopped. Pinned
images and prepared sources remain available for the next run.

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

The **driver** is the executable passed to `--driver`. The evaluation runner
gives it the fresh checkout, accepted brief and solver mode. The bundled
[Codex driver](codex_solver.py) launches Codex CLI in that checkout, makes the
public check available and reports attempt details such as session ID, usage
and the agent's completion claim. After a successful driver exit, the
evaluation runner freezes the workspace changes as a patch and sends the patch
to the independent grader.

Check the default Codex login and select the requested model and effort for the
two outer sessions when known. The driver uses an isolated configuration for
tools and auth from the installed CLI. Both modes use the fixed offline test
command in the pinned Python environment. The CLI's local editing tools work on
the prepared target checkout. Docker access stays with the host runner and
driver. The Factory mode also gets the selected helper, workflow and role definitions from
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

The machine-readable equivalent of `comparison.md` is `comparison.json`.
Use the case manifest and the recorded timing basis when comparing runs.
Backfilled live runs keep their original comparison JSON and evidence archive.

Open `attempt.json` for the requested and observed runtime details and the
completion claim. `grade.json` maps the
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

### Record human rescue

The supplied Codex driver is noninteractive and records `rescue: false`. If the
evaluation allows human intervention, use a custom driver that can observe it.
A custom driver runs on the host. The runner relies on it to keep solver access
isolated and report intervention accurately.

The driver writes a JSON object to the `--result` path supplied by the runner.
It owns this file and records `"rescue": true` when a person steers the solver
or repairs the delivery after the attempt starts. It records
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
