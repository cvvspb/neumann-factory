# Accepted delivery evaluation

Compare standalone Codex and one Factory revision, or compare two Factory
revisions, against the same accepted delivery brief. Each selected case supplies
its own target, offline environment, public check and independent grading recipe.
The [slugify case](cases/django__django-12983/case.json) is an unscored
smoke check from SWE-bench Lite. The [line-count case](cases/fixture-linecount/case.json)
is a synthetic integration fixture. The active OpenSpec
[fixture manifest](../openspec/changes/archive/2026-11-29-extend-delivery-evaluation-pilot/fixtures.json)
pins the public Django and Ansible candidates for the six-case scored pilot.

## Prepare the environments

Use Python 3.10+, Git and a running Docker daemon. For a live comparison, the
bundled driver also needs an installed, signed-in Codex CLI. The driver was
exercised on macOS using Seatbelt and Colima. The prepared Git source and
evidence paths need to be visible to Docker. Each case uses its declared image
ID or repository digest, platform and exact target commit.

Prepare the Django Git cache once from the repository root.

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

If the original image ID is unavailable, load that image from your local
archive. [Dockerfile.django](Dockerfile.django) shows how the environment was
built. A rebuild with a different ID defines a different grading environment
and needs a separate case manifest. The fixture source is generated from the
tracked synthetic target without a network connection. Its pinned image is
from `node:24.21.0-bookworm` for linux/arm64.

```sh
evaluation/cases/fixture-linecount/prepare-source.sh
docker image inspect sha256:64af3819f9275802414d7cdc38c27e9d82bd564dec4d4da87d008255d36c63b4
```

The runner uses the Docker allocation already available. The initial Colima
allocation on the 16 GB development laptop was 4 GiB. Image size is a storage
figure. To tune the job limit for a different workload, measure peak memory,
wall time and grading outcomes at the candidate limits.

## Admit and compare the scored suite

Prepare the six registrations in the order in the accepted fixture manifest.
For each scored case, pull its registered digest with `docker pull --platform
linux/amd64 IMAGE` and fetch its exact `target_commit` into the ignored
`source/` using the shallow fetch above. The image includes the upstream
grading dependencies. The native grader starts a fresh container for each
replay, with the network disabled and the published verifier unchanged.

`calibrate` runs the reference and empty patch without a model. `admit` adds
the prepared solver checkouts, allowlisted Factory export and public relay
probes. For every admitted case, review the empty-patch failures against its
brief. Save a JSON object mapping each case ID to an object whose keys are
the exact failed test IDs and whose values explain why those failures
reproduce the brief's defect. Keep that file with the model-free evidence.

```sh
RESULTS="$PWD/evaluation/results"
FACTORY_REV=$(git rev-parse HEAD)
python3 evaluation/delivery.py admit CASE "$RESULTS/checks/CASE" \
  --factory-repo "$PWD" --factory-revision "$FACTORY_REV"
```

To renew the model-free solver probes, run `admit` with a fresh output directory
and `--replays ORIGINAL_ADMISSION`. The original capture must have completed
calibration on the current evaluation runtime. Admission revalidates the
registered case, both captured upstream replays and their timings, then runs new
solver probes against the requested Factory revision. The new directory contains
the replay evidence and the fresh probe results alongside the original capture.

Create a settings file containing the exact `codex --version` output in
`runtime`, the concrete `model`, the `effort`, and a `rate_basis` description.
For an available pinned token rate, add a `rates` object with `currency`,
`input_per_million`, `cached_input_per_million` and `output_per_million`.
Usage and cost coverage reflect the records actually available. On a Factory
revision with role settings, the bundled driver passes the frozen Codex
selection to the Coordinator, Builder, Verifier and Observer. Native agent
definitions and the private runtime evidence still apply. Explicit caller
overrides for those roles must agree with the frozen settings.

```sh
python3 evaluation/delivery.py freeze "$RESULTS/checks/scored-freeze" \
  --factory-repo "$PWD" --factory-revision "$FACTORY_REV" \
  --admission "$RESULTS/checks/CASE1" --admission "$RESULTS/checks/CASE2" \
  --admission "$RESULTS/checks/CASE3" --admission "$RESULTS/checks/CASE4" \
  --admission "$RESULTS/checks/CASE5" --admission "$RESULTS/checks/CASE6" \
  --baseline-review "$RESULTS/checks/baseline-review.json" \
  --settings "$RESULTS/checks/scored-settings.json"
```

After freezing, run the live runtime preflight. It exercises the standalone
session and the Coordinator's native workers, including a repair probe. It
captures the per-session model, effort, isolation and usage required to qualify
the runtime. Keep its evidence separate from the scored round.

```sh
SUITE="$RESULTS/checks/scored-freeze/freeze.json"
PREFLIGHT="$RESULTS/runtime-preflight"
python3 evaluation/delivery.py probe-runtime "$PREFLIGHT" --suite "$SUITE" \
  --factory-repo "$PWD" --factory-revision "$FACTORY_REV"
python3 evaluation/delivery.py compare "$RESULTS/scored-round-1" --suite "$SUITE" \
  --runtime-preflight "$PREFLIGHT/runtime-preflight.json" \
  --driver evaluation/codex_solver.py --factory-repo "$PWD" \
  --factory-revision "$FACTORY_REV"
```

A round starts a pair per admitted case. Both attempts get one 30-minute solve
window. A rejected case prevents a freeze. Asset drift or failed preflight
blocks scored dispatch. For a repeat, use the same freeze and runtime evidence
with a new output directory. The report records scores, groups of upstream
checks, timings, usage coverage, and the completeness, coupling and changed-file
counts. Treat the results as exploratory across two projects. Public tasks may
be familiar to models, and a single pair per case cannot establish a causal or
repeatable advantage.

## Compare solvers on an individual case

The shipped [configuration](config.json) allows five simultaneous jobs across
the selected cases. Each job can hold case exclusion and calibration or one
attempt from fresh checkout through grading. A case becomes eligible after its
own gates pass. Use `--jobs N` to change the limit for one batch or
`--jobs 1` to run sequentially. To set a local default, pass
`--config PATH` for a JSON file containing a positive integer `jobs`.

```sh
codex login status
export NEUMANN_EVAL_MODEL=gpt-6.2-sol NEUMANN_EVAL_EFFORT=high
export NEUMANN_EVAL_ROLE_OVERRIDES_FILE="$(mktemp)"
cat > "$NEUMANN_EVAL_ROLE_OVERRIDES_FILE" <<'JSON'
{
  "roles": {
    "builder": {"runtime": "codex", "model": "gpt-6.2-sol", "effort": "high"},
    "verifier": {"runtime": "codex", "model": "gpt-6.2-sol", "effort": "high"},
    "observer": {"runtime": "codex", "model": "gpt-6.2-sol", "effort": "high"}
  }
}
JSON
RESULTS="$PWD/evaluation/results"
mkdir -p "$RESULTS/checks"
FACTORY_REV=$(git rev-parse HEAD)
BATCH="$RESULTS/$(date -u +%Y%m%dT%H%M%SZ)-$(git rev-parse --short HEAD)"
python3 evaluation/delivery.py compare "$BATCH" --case django__django-12983 \
  --driver evaluation/codex_solver.py --factory-repo "$PWD" \
  --factory-revision "$FACTORY_REV"
```

The bundled driver resolves role settings before opening the Coordinator.
The launcher uses the lookup result to open Codex. The Coordinator receives
the same raw `overrides.json` used for lookup and passes it to
`start ASSIGNMENT --overrides FILE`. Both lookup and startup use
the attempt's scratch directory as `HOME`, so your personal Factory role
defaults stay out of the evaluation. Codex still uses your sign-in.
The driver uses the worker route of the exported Factory revision. Current
Factory delivery dispatches through the installed Codex CLI. Runtime preflight
links four worker turns to exact invocation IDs and private Codex rollouts.
Two Builder turns share a conversation. The Verifier and Observer use
separate conversations. The Coordinator and four worker turns each need
their own successful public relay receipt. The historical revision retains
its native Codex route and its own preflight.

The Django 11400 dispatch cutover pairs the native baseline
`740742755ec69a6d1bb3ee5b7986a2594e794dfd` with the shared dispatcher using
`gpt-5.6-luna` at medium effort and the same qualified CLI version. Prepare
a freeze and runtime preflight for each revision. Use the normal compare
command with `--factory-only`, the baseline and then the candidate
`--factory-revision`, the candidate's `--suite` and `--runtime-preflight`,
and the baseline's `--baseline-suite` and `--baseline-runtime-preflight`.
The cutover runs the Django 11400 case. Attempt records keep worker
report registration, integrity and recovery separate from the grade.
Record any gaps in original native report fidelity as unknown.

The subprocess fixtures exercise worker and evaluator handling with simulated
CLI output. Actual CLI qualification needs separate captures of fresh launch,
continuation and an interrupted registration recovered by invocation ID.

`NEUMANN_EVAL_MODEL` and `NEUMANN_EVAL_EFFORT` set the standalone selection
and can also set the Factory Coordinator fields.
`NEUMANN_EVAL_ROLE_OVERRIDES_FILE` accepts any supported role overrides, with
the bundled driver's existing sandbox limited to Codex delivery roles. Set
the Verifier to Codex explicitly when using a revision that ships a Claude
Code default. The isolated driver keeps worker execution within the Codex
attempt. Factory workers outside this evaluator use either installed CLI as
selected by the saved role. If a Factory revision predates role
settings, unset the override-file variable to use its historical launch route.

Repeat `--case` with case IDs or manifest paths in the order you want them
reported. The single-case syntax `compare CASE OUTPUT` uses the same batch
runner. To compare two Factory revisions, pass `--factory-only` and two
distinct `--factory-revision` values. Revision names are resolved once before
dispatch. Each Factory attempt receives a shallow installation of the pinned
helper, roles and workflow. For revisions that use the Python package, this
includes the allowlisted runtime modules in `neumann_factory/`. The runner
uses the same file list for isolation probes and excludes a case if it finds
a private patch fragment in any exported file.

The following command exercises both Docker environments and the common grader
without launching a model. The trusted fixture driver runs each public check
on a pristine checkout and applies the registered reference patch for grading.
Record this evidence separately from results of a live Codex or Factory session.

```sh
python3 evaluation/delivery.py compare "$RESULTS/checks/two-case-fixture" \
  --case django__django-12983 --case fixture-linecount \
  --driver tests/fixtures/delivery_reference_driver.py --factory-repo "$PWD" \
  --factory-revision "$FACTORY_REV"
```

For shared dispatch, the evaluation driver starts each installed worker CLI
inside the existing attempt process group. A file relay accepts Factory worker
launch arguments with the saved role settings and returns the CLI's captured
output. The runtime preflight supplies a probe-only assignment to the workers
and gives Codex the exact probe command and polling instructions. The driver
retains the runtime sign-in and rollout records outside the solver workspace. Worker tools retain the evaluator’s filesystem, network and public check
controls. The Coordinator can request worker
launches from the relay.

The host prepares Docker containers with networking disabled and pulling
disabled. Codex itself runs on the host and can connect to its model service.
The bundled driver gives the solver its own checkout, writable scratch, brief
and public check relay. Standalone delegation and solver web access are disabled.
Factory mode uses native Codex workers with fresh initial contexts. The public check container sees
the attempt checkout read-only and has writable `/tmp`. The batch stages
private grading inputs separately for the grader.

The bundled driver has up to 180 seconds to initialize and hand off the brief.
The solve budget is 1,800 seconds starting at that handoff. Custom trusted
drivers start their budget at dispatch. Queue wait and grading are outside the
budget. Failed or timed-out attempts have no automatic retries.

## Read or regrade evidence

Open `batch.md` or `batch.json` in the output directory to see the wall
time, effective limit, configuration source and cases in selection order.
Each entry links to `cases/<case-id>/comparison.md` and the corresponding
attempts. Outcomes are graded, excluded, ungraded or incomplete. Exit status
0 means the selected comparisons were graded, including any failures to
deliver correctly. Status 1 indicates exclusion or an incomplete comparison
after a timeout. Status 2 indicates an evaluation execution or cleanup error.
A caught signal returns 128 plus its signal number.

| Evidence | Location |
| --- | --- |
| Independent calibration results | `cases/<case-id>/calibration/` |
| Driver metadata, process timing, logs and public-check commands | `cases/<case-id>/<solver>/` |
| Frozen delivery, grade and copied Factory run records | `cases/<case-id>/<solver>/` |
| Grader observations and raw output | `grade.json`, `grader.stdout` and `grader.stderr` within the grading directory |
| Temporary checkouts, driver scratch and grading inputs | `.scratch/` in the batch |
| Cleanup receipt | `cleanup.json` |

`attempt.json` reports requested and observed runtime information, completion
claim, rescue, elapsed time, usage and cost. The driver and attempt intervals
use the same host monotonic clock, so they can show whether solves overlapped.
Unknown costs and omitted runtime metadata remain unknown. Primary success
requires every criterion to pass and no human rescue. A completion claim with
failed required checks is recorded as false completion.

To calibrate independently or regrade a frozen patch without a model, select a
new evidence directory for each command.

```sh
python3 evaluation/delivery.py calibrate django__django-12983 "$RESULTS/checks/django-calibration"
python3 evaluation/delivery.py regrade django__django-12983 "$RESULTS/checks/django-regrade" \
  "$BATCH/cases/django__django-12983/standalone/submission.patch"
```

Regrade requires `submission.json` next to the frozen patch. It verifies both
the recorded grading identity and the exact patch SHA-256 before grading. The
Django registration maps the original pilot's saved identity to its pinned
migrated recipe. Older evidence can be used directly, for example
`evaluation/results/2026-11-28-pilot/standalone/submission.patch`. New identities
pin the grading contract and implementation, recipe, inputs and criteria.
Changing batch dispatch leaves those identities intact.

The bundled driver reports `rescue: false` for its noninteractive attempts.
A trusted custom driver writes its metadata to `--result` outside the solver's
workspace. It records `"rescue": true` when a person intervenes or repairs
the delivery, `"rescue": false` for known unassisted work, and can omit rescue
when it is unknown. An assisted submission can pass independent grading while
showing `primary_success: false`.

## Recover an abandoned batch

On exit the runner stops its workers, removes batch-owned containers from Docker
and then removes `.scratch/`. Evidence, prepared sources and pinned images
remain available. If a freeze could not be captured, a retained
`uncaptured-workspace/` in attempt evidence is recorded in `attempt.json`.

A forced kill or Docker outage can leave cleanup pending. Keep using the same
Docker daemon and run the following command after the batch has stopped.

```sh
python3 evaluation/delivery.py cleanup "$BATCH"
```

The batch lock prevents cleanup while the runner or an inherited worker still
holds it. Recovery uses the saved batch label, reports any unconfirmed worker
groups or containers, and retains scratch if it cannot confirm cleanup. The
command is safe to repeat and keeps saved evidence. A new comparison uses a new
batch directory.

## Register a case

Create a directory under `evaluation/cases/` and use the Django and line-count
manifests as examples. Add the following inputs.

1. Set the case ID, target repository, exact Git commit, prepared source path,
   image ID or digest and platform. Prepare the source and image before running.
   The image needs `/bin/sh`, Git and the programs used by the two checks.
2. Pin the accepted brief and `public_check` file by path and SHA-256. The
   public check is a JSON object with an `argv` array, run in `/workspace`
   with the first element as the container entrypoint.
3. Set `grading.contract` to 1, pin the private recipe and any held-out input
   files, and pin the reference patch. The grader checks out the pinned revision
   in `/workspace`, applies the frozen candidate and runs `grading.argv`.
   Refer to the recipe at `/case-inputs/recipe` and any other grading inputs by
   their declared names under `/case-inputs/`.
4. Map each criterion to one or more required checks. Declare an expected
   baseline status for each check, including at least one failure. The recipe
   writes one stdout line beginning with `evaluation:observations ` followed
   by a JSON object. Its `checks` object maps check IDs to objects containing
   `status` (`passed`, `failed` or `ungraded`) and optional observations. The
   recipe can include an `error` string for an infrastructure failure and write
   raw test output to stderr. Missing results are ungraded. Calibration
   checks the baseline against its full expected results and requires the
   reference to pass every check.
5. Run calibration and a no-model smoke comparison. Keep grading inputs
   inside the case directory and put the prepared Git source in the ignored
   `source/` directory. Separate services and live APIs are outside the offline
   case interface.

For a custom trusted driver, `NEUMANN_EVAL_PUBLIC_CHECK` points to the
attempt-specific public-check JSON and `NEUMANN_EVAL_BATCH_ID` supplies the
ownership ID. Label any Docker containers it starts with
`org.neumann-factory.delivery.batch=<id>` and give them unique names and
automatic removal. The bundled `TargetChecks` relay also captures the executed
commands for the runner to copy into attempt evidence.
