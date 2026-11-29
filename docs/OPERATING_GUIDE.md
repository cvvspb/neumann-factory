# Neumann Factory v0.2 operating guide

`neumann-factory` coordinates local software changes across projects. Project requirements, decisions and lessons stay
in their authoritative documents; `.agent/project.json` only references them.
Factory workflow records live in each checkout's ignored `.agent/runs/` directory.

Requires Python 3.10+, Git, and macOS or Linux (POSIX file locks/process groups).
The Python helper uses the standard library. Use an installed agent runtime to
launch fresh workers. Factory contributors use a project-local OpenSpec CLI for
substantive changes. [Contributor setup and strict validation](OPENSPEC.md)

## Start with an idea or an accepted spec

Bring a vague idea to a Designer chat. The Designer inspects the project, explores
the problem with you and drafts a change once you have one concrete success
example. An OpenSpec project uses its own proposal, behavioural deltas and design.
A project with no spec convention can use one short Markdown document outside
`.agent/`. OpenSpec is optional for consumer projects. [Designer role and handoff message](../roles/designer.md)

Once you accept the change, you can ask the Designer to open a fresh Coordinator
chat in the target project. If the host lacks peer-chat creation, paste the same
handoff into a new chat. It identifies the checkout, bounded outcome, primary
change path, additional binding paths and accepted project Git revision. You can
close the design chat. If you already have an actionable accepted spec, start
directly with the Coordinator in the target project.

### Choose role settings before launch

Each role has a runtime, concrete model ID and explicit reasoning effort.
The pinned Factory revision supplies Codex `gpt-6.2-sol` at `high` for
Designer, Coordinator, Builder and advisory Observer. It supplies Claude Code
`claude-opus-5-5` at `high` for Verifier. An existing attachment adopts these
defaults when you update its Factory pin to a revision with role settings.

An installation file or the optional `roles` object in `.agent/project.json`
can provide only the roles and fields you need. Each project or installation
role entry identifies its runtime.

```json
{"roles":{"builder":{"runtime":"codex","model":"gpt-6-luna"}}}
```

Set or remove the installation file's absolute path in the Factory checkout's
local Git configuration.

```sh
git -C "$FACTORY" config --local neumannFactory.roleDefaultsFile \
  "$HOME/.config/neumann-factory/role-defaults.json"
git -C "$FACTORY" config --local --unset neumannFactory.roleDefaultsFile
```

A caller override file uses the same shape and can set a single model or
effort, for example `{"roles":{"builder":{"effort":"medium"}}}`. The highest
applicable source wins in this order: caller, project, installation, shipped.
Fields inherit only from entries for the selected runtime. When switching a
runtime, give the caller override a concrete model ID and any required effort
that its runtime cannot inherit.

Resolve a Designer or Coordinator before opening the chat. Set `OVERRIDES` to
the absolute path of the caller override file when using one. Redirect the
Coordinator selection to an absolute path you can pass to the chat.

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" role-settings --role designer
python3 "$FACTORY/neumann-factory" --project "$PROJECT" role-settings \
  --role coordinator --overrides "$OVERRIDES" > "$SELECTION"
```

Omit `--overrides` when using defaults. Include the runtime, model and effort
in the role opening. For a Codex peer-chat action with explicit model and effort
controls, pass the model ID as `model` and the effort as `thinking`. Where the
operator selects the runtime or settings manually, give them the choices and
role opening before the chat starts. The Designer handoff carries the
Coordinator selection and override paths when supplied.

#### Automated Coordinator launch

The same lookup works in an unattached project using the installed Factory
revision. The caller owns runtime launch and permissions. Put the role and
bounded task in `OPENING` and tell the Coordinator to use
`--coordinator-selection "$SELECTION"` and the same caller file via
`--role-overrides "$OVERRIDES"` when it invokes `start`. If setting up a new
attachment, initialize it with the same Factory pin. The helper checks agreement
at `start` before recording settings.

Use the selected runtime's binary and the `argv` from the pre-launch output.
This example sends the opening on standard input and retains each runtime's
native session stream. Give the session the permissions needed for its task
using the relevant runtime's controls.

```sh
python3 - "$SELECTION" "$PROJECT" "$OPENING" > "$LAUNCH_LOG" <<'PY'
import json
from pathlib import Path
import subprocess
import sys

selection, project, opening = sys.argv[1:]
data = json.loads(Path(selection).read_bytes())
runtime = data["role_settings"]["coordinator"]["runtime"]
if runtime == "codex":
    command = ["codex", "exec", "--json", *data["argv"], "-"]
else:
    command = ["claude", "-p", "--verbose", "--output-format", "stream-json", *data["argv"]]
with Path(opening).open("rb") as prompt:
    sys.exit(subprocess.run(command, cwd=project, stdin=prompt).returncode)
PY
```

The bundled evaluation driver applies the same selection with its isolated
Codex launch and passes the input files to the Coordinator. Its sandbox
requires Codex for the delivery roles. See the [evaluation guide](../evaluation/README.md#compare-solvers-on-an-individual-case).

#### Already-open Coordinator

If your Coordinator chat is already open, compare its **runtime observations**
with the intended selection by supplying the available `--runtime`, `--model`
and `--effort` to `start --coordinator-open`. Supply `--session-id` if
available. The helper refuses to start when evidence differs or is incomplete.
The user may confirm the app's complete current settings and adopt them for
the Coordinator alone. Save that confirmation in a separate JSON file such as
`{"roles":{"coordinator":{"runtime":"codex","model":"gpt-6-luna","effort":"medium"}}}`
and pass `--coordinator-confirmed FILE` with `--coordinator-open`. Keep any
runtime observation flags separate. An effort missing from runtime evidence
stays unknown even when the user confirms it. If the user cannot confirm the
complete choice, open a fresh Coordinator with the intended selection.

For a resumed run, use `role-settings --run RUN --role coordinator` before
opening the fresh Coordinator. An already-open chat can add
`--coordinator-open` and the available observation flags to that lookup. If
agreement cannot be established, use the saved choice to open a fresh chat.
Record its observations with `checkpoint --session-role coordinator`.

### Load skills for a role or task

Give a fresh agent its role and task. On direct entry, it opens the selected
role under `roles/` in the named Factory checkout. On dispatch or fresh-session
resume, use that role's pinned snapshot. The agent reads the role's base skills
before starting work and its conditional skills when their stated triggers
occur. The caller supplies no startup skill list.

The Factory installs each skill once under `skills/`, outside runtime discovery
paths. The lock and upstream licence are alongside the skill directories. Paths
in a role refer to the Factory even when the agent runs in a consumer checkout.
For a run, use a clean Factory checkout at its framework revision or read a
named file with `git -C "$FACTORY" show "$FRAMEWORK_REV:skills/<skill>/SKILL.md"`.
Use the same revision for companion files referenced by the skill.

The Designer starts by reading `grilling`. It consults the project glossary
directly for established terms and reads `domain-modeling` when shaping terms,
clarifying domain relationships or recording an architectural decision. The
Coordinator, Builder, Verifier and advisory Observer have empty base and
conditional sets.

For an extra skill, give its path and reason in that worker's task. For example,
“Builder, use the target project's `perf/trace-analysis/SKILL.md` to identify
which frame stage accounts for this regression.” Make a required procedure
explicit, e.g. “Verifier, the release check in `release/check/SKILL.md` is
mandatory for the release verdict.” A worker reports an unavailable skill and
continues within its role. A mandatory procedure blocks the dependent step,
including a passing verdict that depends on it. Other work can proceed.
Subsequent tasks start with their role defaults. Handoffs carry the decisions
and source paths that matter to the next role.

## Attach a project

Set `FACTORY` to this checkout and `PROJECT` to the target Git checkout root.
Copy `templates/project.json` somewhere convenient, replace the project ID,
document paths, checks and execution boundaries, then run:

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" init \
  --config /path/to/project-config.json --ref HEAD
```

`HEAD` resolves in the framework repository to a full committed revision. Existing
configuration is never overwritten. The exact `/.agent/runs/` ignore rule is
appended once; other entries are preserved. Config stays trackable. Commit only
the intended `.gitignore` and `.agent/project.json` attachment changes.

Read [the workflow](../workflows/change.md) and [review decisions](REVIEW.md).
The [baseline plan](IMPLEMENTATION_PLAN.md) retains the accepted scope and
historical context. [TODO.md](../TODO.md) lists deferred work and its triggers.
The [completed local demonstration](DEMONSTRATION.md) records the actual
fresh builder, observer, coordinator-resume and verifier sessions, acceptance
result and remaining real-project attachment step.

## Run independent changes in parallel

Assign a Coordinator, run ID and unique change slug to each accepted change. From
the target project's primary checkout, use Git history to select an explicit base
commit containing the accepted inputs and the project attachment. Record the base
commit, accepted project commit, shared target branch, feature branch and
worktree path. The base can be newer than acceptance if the selected files still
match their accepted revision.

For any target project, add the exact root-anchored `/.worktrees/` line to
`.gitignore` in its primary checkout before creating a default worktree. Preserve
other ignore rules and commit the intended setup. In this example, set `PRIMARY`
to the absolute primary checkout root, `BASE_COMMIT` to the full recorded base
commit ID and `CHANGE_SLUG` to a single lowercase slug using letters, digits
and hyphens.

```sh
(
  set -eu
  cd "$PRIMARY"
  grep -Fxq '/.worktrees/' .gitignore
  git check-ignore -q -- ".worktrees/$CHANGE_SLUG/"
  git worktree add -b "codex/$CHANGE_SLUG" \
    "$PRIMARY/.worktrees/$CHANGE_SLUG" "$BASE_COMMIT"
)
```

When project tooling cannot exclude `.worktrees/`, choose an unused absolute
`WORKTREE_PATH` outside the primary checkout. From the primary checkout use
`git -C "$PRIMARY" worktree add -b "codex/$CHANGE_SLUG" "$WORKTREE_PATH" "$BASE_COMMIT"`.
Record the chosen path once and use it throughout the run.

Set `PROJECT` to the feature worktree. Build, check, verify and
[pause and resume](#pause-resume-and-repair) there with the same run ID. Each
worktree has its own ignored `.agent/runs/`, with separate assignments and
evidence. For self-hosting, point `FACTORY` to a separate stable checkout of
Neumann Factory at the run's pinned framework revision. Keep it at that revision
for the run even as the target and feature branches advance.

### Preflight for a new project

Before the first parallel run, use a disposable detached worktree at the current
target tip to check the setup once.

- [ ] **Placement.** Confirm Git and the project's tools ignore the default
  `.worktrees/` directory, or choose an external worktree path.
- [ ] **Checks.** Set up dependencies from scratch and run the exact required
  checks for a combined candidate.
- [ ] **Landing and cleanup.** Have both Coordinators acquire and release the
  same repository-local target lock in turn. Copy a sample run record to the
  evidence archive, compare it with the original, then remove the disposable
  worktree with plain `git worktree remove`.

### Land and clean up your feature

Each feature Coordinator lands its own verified change and handles its own
cleanup. Use the shared local target branch and its Git history to see which
changes have landed. The example below uses `TARGET_REF=refs/heads/main`. All
Coordinators updating a shared target branch use the same repository-local
lock protocol for that branch.

1. Finish verification on the feature branch. From a separate detached worktree
   based on the recorded target tip, combine that tip with the exact verified
   feature commit. Record `FEATURE_COMMIT`, `EXPECTED_TIP`, the resulting full
   `CANDIDATE` commit ID and the required project checks. This example uses a
   merge to create the combined commit. Copy the printed worktree path and
   commit IDs into the integration record in the feature run.

   ```sh
   (
     set -eu
     EXPECTED_TIP=$(git -C "$PRIMARY" rev-parse --verify "$TARGET_REF^{commit}")
     candidate_worktree=$(mktemp -d "${TMPDIR:-/tmp}/neumann-candidate.XXXXXX")
     printf 'Candidate worktree: %s\nExpected tip: %s\n' \
       "$candidate_worktree" "$EXPECTED_TIP"
     git -C "$PRIMARY" worktree add --detach "$candidate_worktree" "$EXPECTED_TIP"
     git -C "$candidate_worktree" merge --no-edit "$FEATURE_COMMIT"
     git -C "$candidate_worktree" rev-parse --verify HEAD
   )
   ```

   The landing Coordinator owns any conflict and resolves it within both
   accepted scopes. If resolution would change either feature's accepted
   behaviour, leave the target untouched, retain the worktree and ask the
   user to decide. If a resolution changes the verified feature result within
   scope, capture new feature checks and a fresh verdict before landing. Use
   a linked bounded run if the original run is already complete and retain
   both records.

2. Run every required project check in the detached checkout on the clean,
   committed combined candidate. Candidate preparation and checks can run
   in parallel across features. Capture the commands, outcomes, output and
   commit/clean status before and after the checks under the feature run's
   `.agent/runs/<run-id>/artifacts/`. Keep the original feature verification
   and each combined attempt's evidence. Stop on a failing check and keep
   the worktree.

3. After the checks pass, set `CANDIDATE` and `EXPECTED_TIP` to the recorded
   full commit IDs and `RUN` to the feature run ID. Keep the primary checkout
   clean and on the target branch. The following subshell uses atomic
   `mkdir` to claim a per-branch lock under the Git common directory. For
   `refs/heads/main` the lock is `neumann-factory/refs/heads/main.lock` under
   that directory.

   ```sh
   sh -s -- "$PRIMARY" "$TARGET_REF" "$EXPECTED_TIP" "$CANDIDATE" "$RUN" <<'SH'
     set -eu
     cd "$1"
     target_ref=$2
     expected_tip=$3
     candidate=$4
     run=$5
     git check-ref-format "$target_ref"
     common_dir=$(git rev-parse --git-common-dir)
     lock="$common_dir/neumann-factory/$target_ref.lock"
     mkdir -p "${lock%/*}"
     checked_commit=$(git rev-parse --verify "$candidate^{commit}")
     test "$checked_commit" = "$candidate"
     git merge-base --is-ancestor "$expected_tip" "$candidate"

     if ! mkdir "$lock"; then
       printf 'Could not acquire %s. Inspect the lock before retrying.\n' "$lock" >&2
       exit 1
     fi
     release_lock() {
       rm -f "$lock/owner"
       rmdir "$lock"
     }
     trap release_lock 0
     trap 'exit 129' HUP
     trap 'exit 130' INT
     trap 'exit 143' TERM
     printf 'run=%s\npid=%s\n' "$run" "$$" > "$lock/owner"

     test "$(git symbolic-ref --quiet HEAD)" = "$target_ref"
     actual_tip=$(git rev-parse --verify "$target_ref^{commit}")
     if [ "$actual_tip" != "$expected_tip" ]; then
       printf 'Target moved to %s. Rebuild and recheck.\n' "$actual_tip" >&2
       exit 1
     fi
     status=$(git status --porcelain=v1 --untracked-files=all)
     test -z "$status"
     git merge --ff-only "$candidate"
   SH
   ```

   The first Coordinator to claim the lock with a passing candidate on the
   current tip can advance the branch. Hold the lock only for the checkout and
   tip checks and update. When the tip has moved, the recipe releases the lock
   without updating the target. Build from the new tip and rerun every required
   check outside the lock before retrying. If the lock is held, inspect its
   owner and retry after release. A crash or hard kill can leave the lock in
   place. Inspect the owner record and confirm with the participating
   Coordinators that the updater and any Git subprocess have stopped. Check the
   target and checkout for a partially completed update before recovering the
   stale lock. Once confirmed, remove its `owner` file if present and remove the
   empty lock directory with `rmdir`.

4. Before removing the feature worktree, confirm the run is complete, its
   workers and checks have stopped, the feature worktree is clean, and the
   target history contains the verified change. Record the target commit that
   contains the change, the checked combined candidate, and the check results
   and verifier verdict in the run artifacts. If the project uses a squash or
   rebase, do it when preparing the candidate before checking it. Record the
   resulting integrated commit and its relationship to the verified feature
   commit. For the fast-forward recipe, the integrated commit is the exact
   candidate passed to `git merge --ff-only`.

5. Set `PROJECT_ID` from the project attachment and `RUN` to the verified
   feature run ID. Set `INTEGRATED_COMMIT` to the recorded target commit.
   The archive lives outside the worktree. Copy the full run there and
   confirm its contents before removal. If a copy is already there, this
   recipe compares it with the current run before proceeding.

   ```sh
   (
     set -eu
     status=$(git -C "$PROJECT" status --porcelain=v1 --untracked-files=all)
     test -z "$status"
     git -C "$PRIMARY" merge-base --is-ancestor "$INTEGRATED_COMMIT" "$TARGET_REF"
     source="$PROJECT/.agent/runs/$RUN"
     archive="$HOME/.local/share/neumann-factory/archive/$PROJECT_ID/.agent/runs/$RUN"
     test -f "$source/run.json"
     mkdir -p "${archive%/*}"
     if [ ! -e "$archive" ] && [ ! -L "$archive" ]; then
       cp -Rp "$source" "$archive"
     fi
     test -d "$archive" && test ! -L "$archive" || exit 1
     diff -qr "$source" "$archive"
     git -C "$PRIMARY" worktree remove "$PROJECT"
   )
   ```

   If integration is blocked, cleanup prerequisites are missing, the archive
   cannot be confirmed, or Git refuses removal, keep the affected worktree and
   report the reason. Keep logs from each attempt. Once its evidence is saved
   and the detached candidate worktree is no longer needed, remove that
   checkout with plain `git worktree remove` as well.

See the [self-hosted parallel runs pilot](PARALLEL_RUNS_PILOT.md) for a
record of both overlapping runs and their serialized updates.

## Run a bounded change

An assignment is an execution brief, not a new specification. State the outcome,
canonical sources, allowed files, invariants, exclusions and next action in a
temporary text file. `start` copies it into ignored run storage.

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" start --run change-001 \
  --change docs/accepted-change.md --assignment /path/to/assignment.md \
  --next 'Launch a fresh builder for the bounded assignment' \
  --coordinator-selection "$SELECTION"
python3 "$FACTORY/neumann-factory" --project "$PROJECT" checkpoint --run change-001 \
  --reason 'Assignment ready for the builder' --phase building
```

For a revision-bound handoff, use this form of `start` with the same building
checkpoint. Pass the exact accepted **project commit** and project-relative
paths. This OpenSpec example selects the proposal, behavioural delta and binding
design file.

```sh
CHANGE=openspec/changes/my-change
python3 "$FACTORY/neumann-factory" --project "$PROJECT" start --run change-001 \
  --change "$CHANGE/proposal.md" --binding-file "$CHANGE/specs/example/spec.md" \
  --binding-file "$CHANGE/design.md" --accepted-revision "$ACCEPTED_PROJECT_COMMIT" \
  --assignment /path/to/assignment.md --next 'Launch the Builder' \
  --coordinator-selection "$SELECTION"
```

`start` checks each selected file's bytes against that commit. An unrelated
commit can advance HEAD. A missing or changed selected file must be resolved
before dispatch. Keep `tasks.md` as editable delivery guidance and leave the
shared project configuration as it stands. A single Markdown handoff can use
just `--change` and `--accepted-revision` for the same check.

Use the same `--role-overrides "$OVERRIDES"` when the pre-launch resolution
used caller overrides. For an already-open Coordinator, use the open-chat
procedure above. For a fresh session, supply available runtime observations and
the session ID at `start` or later through `checkpoint`.

Immediately before dispatching a Builder through the host runtime, run the
building checkpoint shown above for the current assignment. Resolve any reported
drift before launch. The Claude launcher also rechecks revision-bound files
before starting a new worker.

Use the run's **pinned role snapshots** under `inputs/`, not whatever instructions
are now at framework HEAD. `start` reads definitions from the pinned Git commit.
The executed helper must match its pinned committed bytes. Commit intentional
framework changes and update the project pin explicitly, or use a checkout of the
existing pinned revision. The helper never commits changes for you.

All configured checks are required by default. A narrower `--required unit,lint`
selection needs `--reason`. Reconciliation defaults to all currently configured
checks; explicitly repeat a narrower selection and its reason if still justified.

After the builder returns, commit only the assignment files and record the return:

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" resume --run change-001
python3 "$FACTORY/neumann-factory" --project "$PROJECT" checkpoint --run change-001 \
  --reconcile --reason 'Integrated and committed the accepted assignment' \
  --report-kind builder --report /path/to/builder-return.txt --phase verifying \
  --next 'Capture required checks, then obtain a fresh verifier'
python3 "$FACTORY/neumann-factory" --project "$PROJECT" check --run change-001 --id unit
```

Run each required check. Commands execute as argument arrays, in the configured
project-relative directory, with a finite timeout. Results include timestamps,
exit status, pre/post candidate status, fingerprint, output paths and SHA-256
hashes. Failed, unavailable, interrupted and timed-out results never qualify.
Dirty-tree results remain diagnostic even if the tree is cleaned later.
Timeout/caught interruption terminates the process group. A killed coordinator
can leave a worker alive; inspect it before acknowledging it stopped.

A fresh verifier returns the JSON shape in [roles/verifier.md](../roles/verifier.md).
It must list the latest captured evidence ID for every required check. Import the
original report bytes, then complete:

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" checkpoint --run change-001 \
  --reason 'Fresh verifier assessed this candidate and these inputs' \
  --report-kind verifier --report /path/to/verifier.json
python3 "$FACTORY/neumann-factory" --project "$PROJECT" complete --run change-001
```

Any subsequent check clears the active verifier. Changes to candidate, documents,
configuration, check selection or captured evidence require appropriate new checks
and a new report. Report references name accepted document paths (optional `#anchor`).
Blocking omissions, fail/inconclusive verdicts and missing fields cannot pass.

## Pause, resume and repair

Before pausing, checkpoint completed work in `--reason`, blockers via repeated
`--blocker`, and a concrete `--next`. Record observable session information with
`--session-role`, `--session-id`, `--runtime`, `--model`; unknown is the default.

`resume --run ID` compares current facts and regenerates `handoff.md` without
changing `run.json` or rerunning anything. Read the handoff, current canonical
documents and actual checkout. If a command is unfinished, confirm its process
and descendants stopped before `checkpoint --reconcile --ack-stopped --reason ...`.
The acknowledgment is a coordinator assertion, not a process-liveness detector.
Old evidence remains available but ineligible after reconciliation. On a
revision-bound run, ordinary reconciliation retains the accepted project commit.
If a selected file changes, agree the revision with the user, commit the revised
files, and explicitly name their new project commit.

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" checkpoint --run change-001 \
  --reconcile --accepted-revision "$REVISED_PROJECT_COMMIT" \
  --reason 'Accepted revised success example' --phase verifying
```

The run keeps the earlier agreement and snapshots. Capture fresh required checks
and obtain a fresh verifier for the revised inputs. Verify an OpenSpec change
against the active files across as many bounded runs as needed. Follow the
project's sync and archive procedure once the whole change is accepted.

`checkpoint --repair --reason ...` returns verification to building and increments
the assignment budget (default two). A materially revised assignment can use
`--new-assignment FILE --reason ...`; identical briefs cannot reset the budget.
Both paths count against the hard four-repair run ceiling. Reaching a limit saves
a blocked state. An observer does not reset limits. Import an advisory return via
`--report-kind observer`; the helper never acts on its recommendations.

Cancellation uses `checkpoint --phase cancelled --reason ... --next ...` and
preserves records. If checks are unfinished, cancellation requires `--ack-stopped`
after confirming workers and descendants stopped. Replacement runs are refused
while any earlier run still records a running check.
A new checkout needs a new run; reference the old run in its start reason.

## Fresh sessions in the installed runtime

For each dispatch, read the role's selected `runtime`, `model` and `effort` in
`run.json`. The read-only `role-settings --run RUN --role ROLE` returns these
settings, their sources and the arguments for the selected role's native CLI.
Run settings follow the run through fresh sessions, assignment changes and
repairs. Project and installation edits affect future runs. Project attachment
drift still requires reconciliation. An earlier run with no saved role settings
uses its existing launch behaviour.

When using Codex's native fresh subagents (`fork_turns: "none"`), apply the saved
`model` and `effort` through the host's per-spawn model and reasoning effort
controls where available.
Each brief supplies the target and Factory checkout paths, run ID, the worker's
own pinned role and relevant canonical sources. Give the Builder its assignment,
the Verifier requirements and evidence before Builder conclusions, and the
Observer its bounded question and staged reading order. Give a resumed
Coordinator the checkout, run and its pinned role pointers. The Coordinator
imports returns and captures checks.

The installed Codex CLI can apply the saved arguments when opening a fresh
session directly. Here `MODEL` and `EFFORT` come from the saved selection for
the role being launched.

```sh
codex exec --json -C "$PROJECT" --sandbox workspace-write \
  --model "$MODEL" -c "model_reasoning_effort=\"$EFFORT\"" - < /path/to/fresh-builder-brief.txt
codex exec --json -C "$PROJECT" --sandbox read-only \
  --model "$MODEL" -c "model_reasoning_effort=\"$EFFORT\"" - < /path/to/fresh-review-brief.txt
```

Start a new session for each role. A resumed Coordinator is a fresh session
reading the saved run files. When opening a session manually, supply the same
role and task pointers. Tool permissions remain the runtime's responsibility.

Record the native session ID, requested settings and available runtime
observations through `checkpoint --session-role ROLE --session-id ID` with
`--runtime`, `--model` and `--effort` for fields the runtime reports. Leave flags
for unavailable observations out. Keep any observed setting even when it differs.
The helper records the disagreement and refuses to import that result. The
Coordinator can record a fresh session using the saved selection, then import
that session's report. Import the report together with its session evidence
using `--report-kind ROLE --report FILE`. After a mismatch in the same
assignment attempt, identify the producing session with its concrete runtime
ID. When importing session evidence and the report together, use a session
capture or specify `--session-id ID`. For a separate report, use
`--report-session-id ID` or give the recorded ID in the Verifier report's
`session_id` or `session.session_id` field. All supplied IDs must agree. A
separate import can use a matching retry's recorded ID. A delayed report from
the mismatched session remains blocked.

If the runtime rejects a requested setting, preserve its reason and report
the role and saved settings. A native rejection can be recorded using
`checkpoint --session-role ROLE --launch-failure REASON`. Retry the same saved
selection if access returns. To change settings, account for any surviving
workers, cancel the old run and include the predecessor ID and why it was
replaced in the new run's `start --reason`. A replacement can use a suitable
committed candidate with fresh checks and verification. Follow the existing
repair rules and obtain the scope decision if the old run hit its limit.

## Dispatch a Claude Code worker

For Claude assignments, dispatch through the Factory launcher from the
coordinator. Use an existing run and subscription sign-in. Pass the target
checkout, run ID and saved role settings from any working directory. For the
shipped Verifier the command includes these model and effort arguments.

```sh
python3 "$FACTORY/capture-claude" --project "$PROJECT" --run "$RUN" \
  --role verifier --model claude-opus-5-5 --effort high \
  --coordinator-chat-id "$COORDINATOR_CHAT_ID" --brief /path/to/review.md \
  --tools Read --allowed-tools Read
```

Omit `--coordinator-chat-id` when the coordinator chat ID is unavailable.
The launcher sends the selected role's checked snapshot text, checkout and
run pointers, and the task to a fresh Claude session. Building selects Builder
and verifying selects Verifier. Both receive the Coordinator's saved assignment
in full. Shared requirements apply to both. Each worker follows the procedures
assigned to its role, so a mandatory Verifier release check reaches the Verifier
and a Builder-only trace-analysis skill applies only to the Builder.

Use `--brief FILE` for an independent task. For example,
`--role verifier --brief /path/to/review.md` replaces the saved assignment text
in this dispatch with the review brief. The run retains its assignment and
attempt. Outside building and verifying, select the intended Factory role
with `--role` or use the default generic worker.

Tools are disabled by default. The role instructions arrive in the prompt
even in that mode. For a read-only review, use `--tools Read --allowed-tools Read`
to let the worker open its project files and evidence. For skills or sources in
another checkout, permit the specific Git read it needs with `--tools Bash`
and a matching `--allowed-tools` rule. A worker with insufficient access applies
its role's missing-skill rule and reports any missing evidence. For an older
run with no saved role settings, the launcher still accepts manual `--model`
and `--effort` choices.

Each invocation prints its capture path under
`.agent/runs/<run-id>/artifacts/claude-<session-id>/`. It writes raw stdout and
stderr along with the exact supplied `prompt.md`, `invocation.json` and
`events.jsonl`. To check what entered context, inspect that prompt and the file
reads observed in the local stream. A runtime inventory can list skill names.
The launcher records `worker_dispatched` before starting Claude and
`worker_outcome` when the process returns or the launcher catches a failure. The events and invocation
record share the dispatch, project, run, assignment, attempt and Claude session
IDs. A dispatch without an outcome event indicates an incomplete event record.
The invocation retains the requested selection, the runtime's observations and
any disagreement. The capture's exit status preserves the runtime's own
outcome. Import the finished invocation with
`checkpoint --session-capture /path/to/invocation.json`, optionally alongside
the report flags. The Coordinator owns this run-state update.

### Select factory tracing for a checkout

Run and dispatch commands use one consumer selected in the target checkout's local Git configuration.

| Selection | Command |
| --- | --- |
| Installed executable | `git -C "$PROJECT" config --local neumannFactory.tracingPlugin /absolute/path/to/plugin` |
| LangSmith with the opt-ins below | `git -C "$PROJECT" config --local neumannFactory.tracingPlugin langsmith` |
| Off, including existing runs and native Claude hooks | `git -C "$PROJECT" config --local neumannFactory.tracingPlugin off` |
| Restore the checkout's previous defaults | `git -C "$PROJECT" config --local --unset neumannFactory.tracingPlugin` |

An explicit selection takes precedence over saved LangSmith options. With the setting unset, existing LangSmith settings, receipts and command-line publication options work as before. An unconfigured checkout runs locally. Use `--local-only` to skip all factory tracing for one dispatch. The selection also applies to subsequent saved-capture publication and nesting commands. A host plugin enabled independently of the factory has its own controls.

### Write a tracing plugin

Install a trusted executable and select its absolute path. The factory invokes it directly with no arguments, the target checkout as its working directory, and a single UTF-8 JSON object on standard input. Return zero after accepting the observation. The factory ignores executable output and reports launch failures, non-zero status and timeouts on its own standard error. An external callback has three seconds, after which the factory stops its process group. Each invocation is independent. Use an ignored receipt or an external destination for plugin state. Authoritative run records, captured evidence and verification decisions belong to the factory.

Version 1 observations carry `version`, `event`, `timestamp` (ISO 8601 with timezone), `project_id`, `run_id`, `assignment_id` and `attempt`. Consumers should accept additional fields.

| Event | Additional metadata |
| --- | --- |
| `run_started`, `run_checkpoint`, `run_completed` | Saved `phase`, `created_at`, `framework_revision`, `blocker_count` and the runtime's Coordinator chat ID when available. Cancellation and saved completion blockers are checkpoints. Read-only resume has no callback. |
| `worker_dispatched` | `dispatch_id`, `worker_session_id`, `worker_role`, `runtime` (`claude-code`) and any observed Coordinator chat and turn IDs. The local dispatch record already exists. |
| `worker_outcome` | The same worker identity, `started_at`, `duration_ms`, process `exit_status` (null if unavailable), `interrupted` when observed, and the stream metadata below. The local outcome has been saved. |

Building and verifying phases supply the default Builder and Verifier roles. The `--role` option selects the role and its trace label. The optional `model` comes from session initialisation, or the first observed assistant model if initialisation omits it. The `models` array identifies the model reported by each observed response and includes timing, block types and input usage where available. The `tools` array carries an observation ID, a built-in tool name (or `Tool call`), and an outcome of `returned`, `error` or `result_unobserved`. A tool's optional `model_response_id` matches the corresponding entry in `models`. Absent model identity stays unknown even when the operator requested a model with `--model`.

The launcher carries `coordinator_chat_id` when supplied or available from the runtime. It adds `coordinator_turn_id` when the chat matches the current Codex thread and its rollout identifies an active turn at dispatch. This applies to Desktop, CLI and Work Mode threads. A chat-only dispatch still carries its run and worker identities. The common protocol contains metadata only. Prompt text, responses, tool arguments and raw results stay in the local capture. An integration must own any separate opt-in for exporting conversation content.

### Trace the Factory run from the desktop coordinator

With an EU LangSmith project and CLI profile configured below, opt in for this
checkout:

```sh
git -C "$PROJECT" config --local neumannFactory.langsmithRunTracing true
```

A run started from a Codex desktop conversation creates a **Factory run**
trace after the local run record is saved. The start output includes its
LangSmith link. Checkpoints add spans showing the phase and blocker count. Completion
and cancellation end the trace. The root trace includes a **Claude worker
trace** link for each published dispatch to the same destination. Workers
still have their own traces and Threads entries. Factory-created thread previews
show the run name, worker role and assignment attempt. The output preview shows
the run phase or worker outcome.

The run trace sends identifiers, phase, timing and blocker counts. The CLI
receipt lives in `langsmith-run.json` inside the ignored run directory.
`run.json` remains authoritative. A failed upload leaves the local run
usable, and the next checkpoint retries the sync.

The separate [LangSmith Codex plugin](https://docs.langchain.com/langsmith/trace-with-codex)
captures coordinator turns and Codex subagents. In the coordinator trace, the
Factory start command's output contains the mission link. Enable the plugin
for the target Codex project and review its hooks in the desktop app. The plugin
can upload prompt, response, and tool content.

### Link a dispatch to EU LangSmith

Use an authenticated EU LangSmith CLI profile. Set both defaults in the target
checkout's local Git configuration to submit traces on routine dispatches.

```sh
git -C "$PROJECT" config --local neumannFactory.langsmithEuProject "$TRACING_PROJECT"
git -C "$PROJECT" config --local neumannFactory.langsmithProfile "$EU_PROFILE"
```

Use `--local-only` to keep an individual dispatch local. To select a destination
explicitly, pass both publication options. An explicit destination uses
metadata tracing unless it also specifies the native plugin.

```sh
python3 "$FACTORY/capture-claude" --project "$PROJECT" --run "$RUN" \
  --coordinator-chat-id "$COORDINATOR_CHAT_ID" \
  --langsmith-profile "$EU_PROFILE" --langsmith-eu-project "$TRACING_PROJECT"
```

The trace uses a **Factory Claude dispatch** parent with dispatch and outcome
events and a **Claude Code session** child when the stream contains session
initialisation. Both spans use the Claude session ID as their LangSmith
`thread_id`, so the dispatch appears under that session in **Threads**.
Expand the session for the model responses and tool calls observed in the
stream. Tool spans show outcome and timing between the call and result events.
Model spans show the time between observed response blocks, which excludes
unobserved request time. Span metadata includes the corresponding JSONL line
numbers. Default EU submission includes correlation IDs and available usage
counts. Prompts, response text, tool arguments and raw results stay in the local
capture. Claude uses subscription sign-in and safe mode.

For a checkout approved for cloud content tracing, set the installed LangSmith
plugin directory in its local Git configuration:

```sh
git -C "$PROJECT" config --local neumannFactory.langsmithNativePlugin "$LANGSMITH_PLUGIN_DIR"
```

To select native tracing for one dispatch or override the configured plugin
path, pass the path explicitly:

```sh
python3 "$FACTORY/capture-claude" --project "$PROJECT" --run "$RUN" \
  --langsmith-native-plugin "$LANGSMITH_PLUGIN_DIR"
```

Native tracing uses the EU project and CLI profile and nests Claude Code turns
under the Factory session. Expand
a turn to inspect visible model inputs and responses, tool arguments and results
in LangSmith. The plugin uploads conversation content, which can include file
contents; its built-in redaction covers known secret patterns. Local capture and
Claude subscription sign-in still apply. Use the installed plugin from a trusted
source and verify the trace in the destination project.

### Expand Claude work inside the Codex trace

Enable this per checkout after configuring the native Claude and Codex plugins
for the same EU LangSmith project:

```sh
git -C "$PROJECT" config --local neumannFactory.langsmithCodexNesting true
```

A dispatch from an active, full-tracing Codex desktop turn records that turn
alongside the Claude session. The launcher retries for up to an hour while the
native traces become visible. It copies the published Claude spans into the
Codex trace and links back to the original Claude Threads entry. The copied
spans carry their source IDs and omit usage accounting fields. Building and
verifying phases give the branches their default names. Use `--role` to select
a different Factory role or a generic worker.

The local `codex-nesting.json` receipt records the submission separately from
Factory progress. To retry an eligible capture after the job stops, run
`capture-claude --project "$PROJECT" --run "$RUN" --nest-dispatch "$CLAUDE_SESSION_ID"`.
This uses the previously recorded turn and the same span IDs.

To submit a saved capture or retry a failed submission, add
`--publish-session "$CLAUDE_SESSION_ID"` with the same publication options.
This reads the existing capture and reuses its trace and session IDs. The
capture's `langsmith.json` records the submission status separately from the
worker's exit status. For a previously submitted summary trace, this can add
observed activity spans under the existing session without rewriting the
original capture or receipt. Native plugin content is recorded during the
original dispatch.

## Verify the helper

```sh
cd "$FACTORY"
python3 -m unittest discover -s tests -v
```

Tests use temporary local Git repositories with explicit identities. They cover
attachment/isolation, pause/resume, drift, stale/altered/missing evidence, dirty
checks, real interruption, timeouts with descendant cleanup, repair bounds and
non-destructive recovery. No model is simulated as a live review.

## Boundaries

The coordinator invokes all state-changing helper commands, including checks.
Builders and reviewers write isolated reports. The verifier inspects captured
checks; when it needs another command, it asks the coordinator to capture it.
Uncaptured test claims cannot satisfy completion. A checkout-wide lock serializes
helper writes; there is one active run and one builder per checkout.

The coordinator commits only assignment files. Never automatically stage, reset,
clean or stash unrelated work. Ignored test output is allowed; unignored output
makes a check diagnostic. Deliberately fix ignore rules, commit and recheck if
appropriate. A clean checkout needs its own run; record any previous run reference.

The gate proves evidence consistency, not requirement completeness, verifier
judgement or independent reasoning. Commands and local coordinators are trusted;
this helper is not a security boundary against malicious commands or state edits.
Ignored records are not backed up by Git. Copy a stopped run directory to your
chosen backup location when retention matters; review it for sensitive output.
