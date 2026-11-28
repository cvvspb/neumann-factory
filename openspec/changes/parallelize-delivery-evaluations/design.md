## Run cases in parallel by default

Use one local invocation with explicit case selection and one solver selection
for the whole batch. Calibration and attempts share one concurrency limit
across all selected cases and solvers. Ship a configurable default of two
jobs. `--jobs N` overrides it for one invocation, and `--jobs 1` runs the
same workflow sequentially. Route the single-case comparison through the same
execution path. Every batch records its effective limit, whether it came from
configuration or an override, and batch wall time.

Use the Docker allocation already available to the operator. If a later
case mix or workload warrants tuning, compare peak memory, batch wall time
and grading outcomes across job limits before adjusting the setting. Each
case pins its own image and platform.

## Dispatch eligible attempts

Resolve Factory revision names once at the start. Dispatch a case's solvers
after its exclusion and calibration gates pass. Take the next ready attempt
when a slot frees up, even while a different solver is still running on another
case. Each attempt holds its slot from fresh workspace setup through grading.
Queue wait and grading stay outside the 30-minute solve window.

Give each attempt its own target checkout, writable scratch, check resources
and evidence directory. Share immutable inputs. Keep sibling workspaces and
private grading inputs inaccessible to solvers. Reruns create new batches.
Recorded failures and timeouts have no automatic retries.

## Own and clean up temporary resources

Keep disposable checkouts, driver scratch, and grader staging under the
batch's `.scratch/` directory. With the usual evidence location this is
`evaluation/results/<batch-id>/.scratch/`. Keep reports, logs, submissions
and copied Factory records alongside it. If freezing a submission fails and a
checkout is retained for recovery, record its path in the attempt evidence.

The host owns Docker containers for setup, solver checks and grading. Create
them with unique names, a batch ownership label and Docker's automatic removal
enabled. Individual phases can release resources as they finish. On normal
exit, failure, timeout or a catchable interruption, stop any remaining workers,
remove the batch's containers, then delete its scratch directory. An
interruption also stops dispatch. Saved evidence, pinned images and prepared
target source caches are retained.

A forced kill, reboot or Docker outage can leave cleanup pending. Provide a
repeatable cleanup operation for one stopped batch, using the saved batch
identity and Docker labels. Refuse cleanup while that batch is active. If
the runner cannot confirm that its containers are gone and its workers have
stopped, retain scratch and report what remains. Clean up only resources
owned by the requested batch.

## Run case phases offline

Prepare the pinned image and target source before starting a batch. Run
setup, public solver checks, calibration and grading in network-disabled
containers from the case's image. Dependencies must be available inside
that environment or in locally prepared case inputs. Separate service
containers and live APIs are deferred. The installed solver runtime runs
on the host and can still contact its model service.

## Keep case details out of the shared tools

The registered case supplies the target repository and exact revision, image
digest and platform, accepted brief, public solver check, and private grading
recipe. The recipe specifies required criteria, the baseline results
calibration must observe and the reference submission. Each case pins these
inputs. Its public check runs through the driver with only the
permissions needed for that check. The solver receives the brief and its
public check, while held-out material stays with the host and grader.

The common grader prepares a fresh pinned target, applies the frozen patch,
invokes the case's recipe in the isolated environment and captures its output.
The recipe returns structured observations for the declared criteria. The
common grader applies calibration, missing-result and failure rules and writes
the grading evidence. The case directory is where target-specific commands,
test result interpretation and assertions live. The shared runner, solver
driver and grader contain no branches for individual target projects.

Preserve regrading against the original identity for existing submissions.
For new submissions, pin the recipe, grading contract and grading inputs
independently of batch dispatch code.

## Preserve case results

Keep the frozen patch, grade, attempt and comparison in a case-specific
directory under the batch evidence directory. Write a batch summary in
selection order with the primary result, elapsed time and available cost per
solver, plus evidence links. Distinguish excluded, ungraded, incomplete and
graded results. A setup or calibration error leaves the affected case ungraded
and other cases can finish. Distinguish execution errors from completed
comparisons where a solver failed to deliver.
