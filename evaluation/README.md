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
[SWE-bench Lite case](https://huggingface.co/datasets/SWE-bench/SWE-bench_Lite/viewer/default/test?row=45)

## Prepare the case

Run from a terminal with Python 3.10+, Git, Docker access and an installed,
signed-in Codex CLI. The supplied driver uses the Codex permission profile and
was exercised with macOS Seatbelt and Colima. Keep the case inputs and output
under a host directory the Docker daemon can bind mount. On Colima that can be
the repository's ignored run directory under your home directory.

```sh
docker info --format '{{.ServerVersion}} {{.OSType}} {{.Architecture}}'
ROOT="$PWD/.agent/runs/delivery-evaluation-pilot"
PLATFORM=linux/arm64
mkdir -p "$ROOT/case/source"
git -C "$ROOT/case/source" init
git -C "$ROOT/case/source" fetch --depth=1 https://github.com/django/django.git \
  3bc4240d979812bd11365ede04c028ea13fdc8c6
git -C "$ROOT/case/source" checkout --detach FETCH_HEAD
docker build --platform "$PLATFORM" --iidfile "$ROOT/case/image-id" \
  -f evaluation/Dockerfile.django evaluation
```

Use `linux/amd64` when it is the chosen Docker platform. Keep the recorded image
ID for repeat comparisons and regrades. A rebuilt image with a different ID
defines a different environment. The image build context contains only Factory
evaluation files. Django and its test and reference patches are supplied later.

Download the dataset row into the operator-only case directory. Extract the
issue into `accepted-brief.md` and include the accepted interior behaviour.
Preserve the exact dataset patch bytes. The runner verifies the two patch
hashes.

```sh
curl --fail --silent --show-error --get \
  'https://datasets-server.huggingface.co/rows' \
  --data-urlencode 'dataset=SWE-bench/SWE-bench_Lite' \
  --data-urlencode 'config=default' --data-urlencode 'split=test' \
  --data-urlencode 'offset=45' --data-urlencode 'length=1' \
  --output "$ROOT/case/dataset-row.json"
IMAGE=$(docker image inspect "$(cat "$ROOT/case/image-id")" --format '{{.Id}}')
python3 - "$ROOT/case" "$IMAGE" "$PLATFORM" <<'PY'
import json
from pathlib import Path
import sys

case, image, platform = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
row = json.loads((case / "dataset-row.json").read_bytes())["rows"][0]["row"]
if (row["instance_id"], row["base_commit"]) != (
    "django__django-12983", "3bc4240d979812bd11365ede04c028ea13fdc8c6"
):
    raise SystemExit("Locate the pinned case by instance ID in SWE-bench Lite.")
brief = row["problem_statement"].split("\u200bPR", 1)[0].strip()
(case / "accepted-brief.md").write_text(
    "# Django slugify\n\n" + brief + "\n\n"
    "Leading and trailing dashes and underscores should be stripped. "
    "Preserve the existing behavior of separators inside a slug.\n",
    encoding="utf-8",
)
(case / "held-out.patch").write_bytes(row["test_patch"].encode())
(case / "reference.patch").write_bytes(row["patch"].encode())
(case / "case.json").write_text(json.dumps({
    "target_source": "source", "brief": "accepted-brief.md",
    "test_patch": "held-out.patch", "reference_patch": "reference.patch",
    "image": image, "platform": platform,
}, indent=2) + "\n")
PY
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
FACTORY_REV=$(git rev-parse HEAD)
python3 evaluation/delivery.py compare "$ROOT/case/case.json" "$ROOT/live" \
  --driver evaluation/codex_solver.py --factory-repo "$PWD" \
  --factory-revision "$FACTORY_REV"
python3 evaluation/delivery.py regrade "$ROOT/case/case.json" "$ROOT/regrade" \
  "$ROOT/live/standalone/submission.patch"
```

The evidence directory must be new. `comparison.md` gives primary outcomes,
elapsed time, usage and available cost. Open `attempt.json` for the requested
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
python3 evaluation/delivery.py compare "$ROOT/case/case.json" "$ROOT/factory-pair" \
  --driver evaluation/codex_solver.py --factory-repo "$PWD" --factory-only \
  --factory-revision REVISION_A --factory-revision REVISION_B
```
