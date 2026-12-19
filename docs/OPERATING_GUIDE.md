# Neumann Factory operating guide

`neumann-factory` coordinates local software changes across projects. Project requirements, decisions and lessons stay
in their authoritative documents; `.agent/project.json` only references them.
Factory workflow records live in each checkout's ignored `.agent/runs/` directory.

Requires Python 3.10+, Git, and macOS or Linux (POSIX file locks/process groups).
The Python helper uses the standard library. Use an installed agent runtime to
launch fresh workers. Factory contributors use a project-local OpenSpec CLI for
substantive changes. [Contributor setup and strict validation](OPENSPEC.md)

## Choose a project

Set `FACTORY` to the absolute path of the Factory checkout. The executable
loads the helper from that installation and checks it against the selected
Git revision. Run commands anywhere inside the target project's Git worktree.
Git supplies its root, including when you work in a linked worktree.

To target a different checkout or run from outside Git, set `PROJECT` to the
checkout root and put `--project "$PROJECT"` before the command.

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" role-settings --role explorer
```

The helper refuses an explicit subdirectory or a missing worktree before
creating project files. All paths passed to `--change` are relative to the
selected root. Relative paths for `--assignment` and `--brief` start in the
directory where you run the command.

## Explore an existing project

Open [Explorer](../roles/explorer.md) for orientation, a focused question or
a return to an earlier discussion. [Choose a project](#choose-a-project) and
resolve the launch from its worktree before opening a fresh chat.

```sh
python3 "$FACTORY/neumann-factory" role-settings --role explorer
```

By default, this read-only lookup uses the attached project's pin or the
Factory's committed HEAD for an unattached project. It also honours the
[local Factory version policy](#follow-the-latest-local-factory-main).
Use a selected revision that supports Explorer and keep the helper, role
and skills at the returned `framework_revision`.

Apply `role_settings.explorer` with the host's controls or pass `argv` to the
selected runtime. Start in the project. Substitute the Factory path, revision
and resolved settings in this example.

> Use roles/explorer.md from Neumann Factory at [Factory path], revision
> [framework_revision]. I'm using Codex with gpt-6.2-sol at high effort.
> Walk me through one invoice export. Where do filtering and pagination
> happen and which parts would a new export format affect?

Redirect the walkthrough at any point or ask for the answer directly. On
return, share any earlier context you want rechecked. Explorer keeps no
private record. To save a view, specify the artefact and destination, for
example “Save just the export sequence in `docs/export.md`.”

Take a proposed change to the Designer or an accepted one to the Coordinator.
Open Explorer independently of delivery and omit `--run`. No attachment or
run is created. The host controls tool access. Explorer keeps the investigation
in chat unless you ask to save it.

## Review modules and interfaces

Open [Architect](../roles/architect.md) directly in the project. From the
[project worktree](#choose-a-project), resolve the
[launch settings](#choose-role-settings-before-launch).

```sh
python3 "$FACTORY/neumann-factory" role-settings --role architect
```

For an attached project pinned to a revision without Architect, the
[latest local version policy](#follow-the-latest-local-factory-main) works
once the Factory's local `main` includes the role. The project pin stays intact.

Apply `role_settings.architect` in the host or pass `argv` to the selected
runtime. Use the returned `framework_revision` for the role and both skills.
Omit `--run`. The host controls tool access. No project attachment or delivery
run is needed.

> Use roles/architect.md from Neumann Factory at [Factory path], revision
> [framework_revision]. I'm using Codex with gpt-6.2-sol at high effort.
> We keep changing the invoice filters. Which interface makes that hard?

A broad review recommends where to start. To go deeper, pick a finding or
start with a focused question such as “How could Export use the same
filters as the table without knowing about pagination?” Architect compares
the existing design and alternatives, including what might break and how
to test the benefit. It can recommend keeping the design. The review stays
in chat. Take a recommendation to Designer to shape a change.

## Start with an idea or an accepted spec

Bring a vague idea to a Designer chat. The Designer inspects the project and
explores the problem with you. Once the problem and one concrete success
example are clear, the Designer starts the draft. In a Git project, the Designer
[creates or reuses a dedicated feature worktree](#create-a-feature-worktree)
before the first spec write. An OpenSpec project uses its own proposal,
behavioural deltas and design. A project with no spec convention can use one
short Markdown document outside `.agent/`. OpenSpec is optional for consumer
projects.

If you pause during drafting, the Designer leaves the worktree available and
reports its path and branch. You can request a Git checkpoint of the draft files
and get its commit ID. When you accept the specs, the Designer commits the
agreed files on the feature branch or identifies an existing commit there with
the accepted versions. Unrelated changes stay out of the commit. An explicit
request can also [land the specs on the target branch](#merge-accepted-specs-on-request).

Ask the Designer to open a fresh Coordinator chat in the existing worktree.
If the host opens the chat and attaches its worktree separately, attach the
existing checkout before issuing project commands. If the host lacks peer-chat
creation, open a new chat in that worktree and paste the same handoff. It
includes the absolute path, feature and target branches,
base commit, bounded outcome, accepted project revision, primary change and
exact additional binding paths, plus delivery guidance and any spec landing
revision. It also carries the resolved Coordinator selection for
`start --role-settings`. The Designer stops editing and the Coordinator takes
over edits and delivery in that worktree. You can close the design chat.
[Designer role and handoff message](../roles/designer.md)

If you already have an actionable accepted spec, open a Coordinator chat with
the bounded outcome, accepted project revision, primary change and exact
additional binding paths. Supply the dedicated feature worktree if you have
one. Otherwise, the Coordinator [creates one from a recorded target-branch base](#create-a-feature-worktree)
before starting the run. Either way, the Coordinator
[starts the run in the feature worktree](#run-a-bounded-change).

### Choose role settings before launch

Each role has a runtime, concrete model ID and explicit reasoning effort.
The selected Factory revision supplies the shipped settings. The current
defaults are Codex `gpt-6.2-sol` at `high` for Explorer, Architect, Designer,
Coordinator, Builder and advisory Observer, and Claude Code
`claude-opus-5-5` at `high` for Verifier.

Explorer and Architect each have independent settings. For example, pass
`--overrides "$OVERRIDES"` to the [Architect lookup](#review-modules-and-interfaces)
with `{"roles":{"architect":{"effort":"medium"}}}` in that file. This changes
only that launch. Each standalone role requires explicit selection with
`--role`. Coordinator preflight and saved runs keep the original five roles.

To use personal defaults across Factory clones, save a JSON file at
`~/.config/neumann-factory/role-defaults.json`. If you previously registered
a file in a Factory checkout, place its contents here. The Factory ignores
the former Git setting. This example changes only the Builder's model.

```json
{"roles":{"builder":{"runtime":"codex","model":"gpt-6-luna"}}}
```

Each fresh lookup and new run reads that file if present. A missing file
leaves the shipped settings available. If the file is unreadable or invalid,
the helper identifies it and stops before launch. Editing or removing it
leaves saved runs unchanged.

The optional `roles` object in `.agent/project.json` uses the same format.
Include only the roles you want to customise. Each project or user entry
must name a runtime. A caller override file can set just a model or effort,
for example `{"roles":{"builder":{"effort":"medium"}}}`.

For each field, `role-settings` checks `caller` first, followed by `project`,
`user` and `shipped`. The `sources` object records which layer supplied each
field. Fields inherit only from entries for the selected runtime. When
switching a runtime, give the caller override a concrete model ID and any
required effort that its runtime cannot inherit.

Resolve a Designer or Coordinator from the project worktree before opening
the chat. When using an override file, set `OVERRIDES` to its absolute path.
Redirect the Coordinator selection to an absolute path you can pass to the chat.

```sh
python3 "$FACTORY/neumann-factory" role-settings --role designer
python3 "$FACTORY/neumann-factory" role-settings \
  --role coordinator --overrides "$OVERRIDES" > "$SELECTION"
```

Omit `--overrides` when using defaults. Include the runtime, model and effort
in the role opening. For a Codex peer-chat action with explicit model and effort
controls, pass the model ID as `model` and the effort as `thinking`. Where the
operator selects the runtime or settings manually, give them the choices and
role opening before the chat starts. Give the Coordinator the absolute path
to the resolved selection for `start --role-settings "$SELECTION"`. The
overrides file is only used during lookup.

#### Follow the latest local Factory main

To use the newest committed Factory revision on this installation's local
`main` for fresh role lookups and new runs, run this in a Factory checkout
with a helper that supports the setting.

```sh
git -C "$FACTORY" config --local neumannFactory.versionPolicy latest
```

This setting applies to every project using this Factory repository, including
its linked worktrees. Selection uses `refs/heads/main` and only local Git
objects. The project pin stays available for rollback. Use the returned
`framework_revision` to load the role and skills. When the helper reports a
byte mismatch, [use a worktree at the selected revision](#use-a-matching-factory-helper).

Restore project pins for attached projects and committed Factory HEAD for
unattached projects by removing the setting.

```sh
git -C "$FACTORY" config --local --unset neumannFactory.versionPolicy
```

If a project still pins an older helper after the update, use a worktree at
its `framework_ref`. This also applies to the Factory's own project attachment
when you use it to maintain the Factory.
[Create a worktree for the pinned helper](#use-a-matching-factory-helper).

#### Automated Coordinator launch

The same lookup works in an unattached project using the installed Factory
revision. The caller owns runtime launch and permissions. Put the role and
bounded task in `OPENING` and tell the Coordinator to use
`--role-settings "$SELECTION"` when it invokes `start`. If setting up a new
attachment, initialise it before starting the run. With the default policy its
pin must agree with the selection. With `latest` the committed local `main`
must still agree with the selection. At startup the helper recovers the
caller-sourced fields and resolves them against the current defaults. It
refuses to create the run if the full selection differs. If the selection
has gone stale, resolve it again and open a fresh Coordinator with it.

Use the selected runtime's binary and the `argv` from the pre-launch output.
This example sends the opening on standard input and retains each runtime's
native session stream. Use the runtime's controls for
[tool access and permissions](#fresh-sessions-in-the-installed-runtime).

```sh
python3 - "$SELECTION" "$PROJECT" "$OPENING" > "$LAUNCH_LOG" <<'PY'
import json
import os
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
env = os.environ.copy()
for name in ("CODEX_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID"):
    env.pop(name, None)
with Path(opening).open("rb") as prompt:
    sys.exit(subprocess.run(command, cwd=project, env=env, stdin=prompt).returncode)
PY
```

The bundled evaluation driver applies the same selection with its isolated
Codex launch and passes the selection file to the Coordinator. Its sandbox
requires Codex for the delivery roles. See the [evaluation guide](../evaluation/README.md#compare-solvers-on-an-individual-case).

#### Already-open Coordinator

You can start or resume a run in your current chat without confirming its
settings. At `start`, the helper records native identity in `run.json`.
`CODEX_SESSION_ID` identifies the root Codex session and `CODEX_THREAD_ID`
identifies the active thread. `CLAUDE_CODE_SESSION_ID` identifies a Claude
Code session. Missing or ambiguous identity and unavailable model and effort
stay unknown. The saved launch choices are recorded separately.
Omit `--role-settings` to use the current defaults. For a one-run override,
resolve `role-settings --role coordinator --overrides "$OVERRIDES"` and pass
the output file to `start --role-settings` in the same chat.

On return, run `resume` to inspect the handoff. If you are taking over from
another chat, explicitly register through `checkpoint --session-role coordinator`
and include any available observations. For example, record a reported model
with `--model` and omit `--effort` if it is unknown.

```sh
python3 "$FACTORY/neumann-factory" checkpoint \
  --session-role coordinator \
  --runtime codex --model gpt-6-luna
```

The session in `run.json` records the observed model and leaves effort
unknown. Differences from the saved settings stay visible there and do
not block interactive delivery. The saved launch choices for every role
stay intact. Before opening a fresh Coordinator for that run, use
`role-settings --run "$RUN" --role coordinator` to retrieve its saved choice.

An explicit launch failure still blocks progress. A Coordinator dispatched
through `dispatch` must match its saved settings, and a model-matched evaluation
still rejects a different Coordinator model or effort.

### Load skills for a role or task

Give a fresh agent its role and task. On direct entry, it reads the role under
`roles/` at the selected Factory revision. On dispatch or fresh-session
resume, use that role's pinned snapshot. The agent reads the role's base skills
before starting work and its conditional skills when their stated triggers
occur. The caller supplies no startup skill list.

The Factory installs each skill once under `skills/`, outside runtime discovery
paths. The lock and licence for upstream skills are alongside the directories.
Paths in a role refer to the Factory even in a consumer checkout.
Use a clean Factory checkout at the selected framework revision or read a
named file with `git -C "$FACTORY" show "$FRAMEWORK_REV:skills/<skill>/SKILL.md"`.
Use the same revision for companion files referenced by the skill.

Explorer and Architect both start with
[architectural-investigation](../skills/architectural-investigation/SKILL.md).
Explorer also reads [architectural-explanation](../skills/architectural-explanation/SKILL.md)
to guide a walkthrough. Architect instead reads
[module-review](../skills/module-review/SKILL.md) to assess interface costs.

Use investigation alone with a repository and a factual question for findings
without a walkthrough. Explorer reads existing glossaries directly and loads
`domain-modeling` only for explicit requests to shape terminology or record a
domain decision. A diagram request authorises just the diagram.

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

In the target worktree, create `.agent/project.json` with the documents
that govern the project and the checks that verify a change. Start from
[the template](../templates/project.json) or adapt this example.

```json
{
  "documents": ["docs/requirements.md", "docs/architecture.md"],
  "checks": [
    {"id": "unit", "argv": ["python3", "-m", "unittest", "discover"]},
    {"id": "lint", "argv": ["make", "lint"], "cwd": "src", "timeout_seconds": 60}
  ]
}
```

- List at least one existing file relative to the project root, outside
  `.agent/` and `.git/`. The helper adds a root `AGENTS.md` when present and
  snapshots each path once. Choose all other files explicitly. The accepted
  change and assignment define the execution boundaries.
- Give each check a unique `id` and a nonempty `argv` array. Checks run at
  the project root with a 300-second timeout unless you set a project-relative
  `cwd` or a positive, finite `timeout_seconds`. Check results record the
  effective settings. Implicit defaults stay out of the project file.
- Optional [role settings](#choose-role-settings-before-launch) override
  user and shipped defaults. The optional `repair_limit` allows zero
  to four repairs per assignment and defaults to two.

Set `FACTORY` to the absolute path of the Factory checkout.
Run this command from anywhere in the target worktree.

```sh
python3 "$FACTORY/neumann-factory" init
```

`init` fills in a missing `project_id` from the main worktree's directory
name, so linked worktrees share the same ID. It pins a missing `framework_ref`
to the full Factory HEAD commit, or to local `main` under the
[latest policy](#follow-the-latest-local-factory-main). You can supply a
stable project ID and a full Factory commit ID yourself. Repeating `init`
preserves both even after the Factory advances.

The helper adds the exact `/.agent/runs/` rule once and preserves other
ignore entries. If Git hides the configuration or already tracks run files,
resolve that before retrying. Review and commit the intended `.gitignore`
and `.agent/project.json` changes. Keep historical run records intact and
use [the matching helper](#use-a-matching-factory-helper) for those runs.

Read [the workflow](../workflows/change.md) and [review decisions](REVIEW.md).
The [baseline plan](IMPLEMENTATION_PLAN.md) retains the accepted scope and
historical context. [TODO.md](../TODO.md) lists deferred work and its triggers.
The [completed local demonstration](DEMONSTRATION.md) records the actual
fresh builder, observer, coordinator-resume and verifier sessions, acceptance
result and remaining real-project attachment step.

## Create a feature worktree

Use the project's usual worktree location. The Designer creates the worktree
from the intended target branch's committed tip before writing specs, or reuses
the worktree already dedicated to the design. Record the full base commit,
target branch, feature branch and absolute worktree path. Read the committed
tip with `git -C "$PRIMARY" rev-parse --verify "$TARGET_REF^{commit}"`, where
`TARGET_REF` is the full local branch ref, such as `refs/heads/main`. Keep the
primary checkout's work intact. A design conversation that ends without a draft
needs no worktree.

For direct Coordinator entry, reuse the supplied dedicated feature worktree.
Otherwise, use the intended target branch's committed tip if it contains the
exact accepted versions of the primary change and each additional binding file.
If the tip differs, select a committed revision in that branch's history with
the accepted versions. Record it as `BASE_COMMIT` for the recipe below. The
accepted project revision identifies the agreement and can be earlier than
`BASE_COMMIT`. Resolve any discrepancy with the user before `start` if no
suitable target revision or matching checkout is available. Keep the primary
checkout on its current branch and preserve its local work.

To set up the Factory's default location, add the exact root-anchored
`/.worktrees/` line to the primary checkout's `.gitignore`, preserve its other
entries and commit the setup separately. The example uses `PRIMARY` for the
absolute primary checkout root, `BASE_COMMIT` for the full recorded base
commit ID and `CHANGE_SLUG` for a single lowercase slug using letters, digits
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

If the default location is unavailable, for example because the project's tools
cannot exclude it or the ignore setup has yet to be committed, choose an unused
absolute `WORKTREE_PATH` outside the primary checkout. On direct entry, use this
fallback if the default location still needs setup. From the primary checkout use
`git -C "$PRIMARY" worktree add -b "codex/$CHANGE_SLUG" "$WORKTREE_PATH" "$BASE_COMMIT"`.
Record the chosen path once and use it through drafting and delivery.

## Merge accepted specs on request

The Designer lands specs on the shared target branch only at the user's
explicit request. For Neumann Factory the target is `main`. Record the current
`EXPECTED_TIP` as in step 1 of the
[feature landing recipe](#land-and-clean-up-your-feature). Use the accepted
revision as `FEATURE_COMMIT` and the recorded design base as `BASE_COMMIT`.

If the agreed spec paths already match the accepted revision on the target,
use `EXPECTED_TIP` in a detached worktree as the candidate and report that the
specs were already present. Otherwise, inspect the commits in
`EXPECTED_TIP..FEATURE_COMMIT`.
Use the detached rebase recipe when that range contains only linear commits
whose changes are limited to the agreed spec paths. If it contains other work
or a merge commit, prepare a separate commit in a detached worktree at
`EXPECTED_TIP`. Generate a binary diff from the recorded design base to the
accepted revision, limited to agreed paths that still differ from the accepted
versions. Apply it with `git apply --index --3way` and commit the staged changes.
Resolve overlaps only when both the target's work and the accepted spec
versions can be preserved. Keep the original feature branch and acceptance
commit available.

Before validation, inspect the candidate diff against `EXPECTED_TIP`, for
example with `git diff --name-status --no-renames "$EXPECTED_TIP" "$CANDIDATE"`.
Confirm that the changed paths and newly introduced history are limited to the
agreed specs, and compare the selected files to the accepted revision. Run the
project's required checks on the clean, committed candidate and retain their
results. For Neumann Factory,
follow the [contributor validation commands](OPENSPEC.md).

Use steps 2 and 3 of the feature landing recipe for validation and the same
per-branch lock, linear-history check, tip check and fast-forward update. Use
the change ID as `UPDATE_ID` when there is no run ID. If the target tip moves,
rebuild and recheck the spec-only candidate on the new tip before retrying. If you cannot confirm scope, validation or a safe update, report the
blocker and retain the accepted commit and feature worktree. On success, report
the target landing revision and include it in the handoff. Remove the detached
candidate after preserving its evidence when it is no longer needed. In both
cases the feature branch and worktree stay available for the Coordinator.

## Run independent changes in parallel

Assign a Coordinator and unique change slug to each accepted change.
Use each change's existing dedicated worktree or follow the
[direct-entry worktree setup](#create-a-feature-worktree) to create one. Choose
a base containing the project attachment when creating a worktree for a parallel
run. Record the base commit, accepted project commit, shared target branch,
feature branch and worktree path.

Set `PROJECT` to the feature worktree. Start the run, build, check, verify
and [pause and resume](#pause-resume-and-repair) in that worktree. Each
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
changes have landed. Use this linear landing recipe for Neumann Factory's
`main` (`TARGET_REF=refs/heads/main`). Consumer projects use their own
conventions. Designers, Coordinators and manual updaters of Neumann Factory's
`main` use the same repository-local branch lock and landing checks.

1. For delivery, finish verification on the feature branch. Set
   `FEATURE_COMMIT` to the exact verified feature commit and `BASE_COMMIT` to
   the recorded feature worktree base. For a Designer landing, follow the
   [spec-only candidate preparation](#merge-accepted-specs-on-request).
   Record the current target tip before inspecting or preparing the candidate.

   ```sh
   EXPECTED_TIP=$(git -C "$PRIMARY" rev-parse --verify "$TARGET_REF^{commit}")
   ```

   Rebase the feature in a detached worktree so the original branch stays at
   the verified commit. If the base cannot be confirmed or the incoming range
   includes a merge commit, retain the feature worktree and report the blocker.
   Changes made during a merge can be lost when its commits are replayed.

   ```sh
   (
     set -eu
     git -C "$PRIMARY" merge-base --is-ancestor "$BASE_COMMIT" "$FEATURE_COMMIT"
     git -C "$PRIMARY" merge-base --is-ancestor "$BASE_COMMIT" "$EXPECTED_TIP"
     incoming_merge=$(git -C "$PRIMARY" rev-list --max-count=1 --merges \
       "$EXPECTED_TIP..$FEATURE_COMMIT")
     if [ -n "$incoming_merge" ]; then
       printf 'Feature introduces merge commit %s. Review before rebasing.\n' \
         "$incoming_merge" >&2
       exit 1
     fi
     candidate_worktree=$(mktemp -d "${TMPDIR:-/tmp}/neumann-candidate.XXXXXX")
     printf 'Candidate worktree: %s\nExpected tip: %s\n' \
       "$candidate_worktree" "$EXPECTED_TIP"
     git -C "$PRIMARY" worktree add --detach "$candidate_worktree" "$FEATURE_COMMIT"
     git -C "$candidate_worktree" -c rebase.updateRefs=false rebase \
       --no-fork-point --no-rebase-merges "$EXPECTED_TIP"
     git -C "$candidate_worktree" rev-parse --verify HEAD
   )
   ```

   The Coordinator owns delivery conflicts and resolves them within both
   accepted scopes. If resolution would change either feature's accepted
   behaviour, leave the target untouched, retain the worktree and ask the
   user to decide. If a resolution changes the verified feature result within
   scope, capture new feature checks and a fresh verdict before landing. Use
   a linked bounded run if the original run is already complete and retain
   both records. The Designer reports a conflict that would change the
   accepted spec versions as a blocker. Resolve rebase conflicts in the
   detached worktree. After a successful rebase, record the worktree path,
   `BASE_COMMIT`, `FEATURE_COMMIT`, `EXPECTED_TIP`, the full `CANDIDATE`
   commit ID and the required project checks.

2. Inspect the candidate against `EXPECTED_TIP` to confirm the proposed changes
   are within scope and the verified feature or accepted spec versions are
   present, including any changes already on the target. Run every required
   project check in the detached checkout on the clean, committed candidate.
   Candidate preparation and checks can run in parallel across features.
   Capture commands, outcomes, output, commit and clean status before and
   after the checks. For delivery, keep the
   integration record, original feature verification and each combined
   attempt's evidence under `.agent/runs/<run-id>/artifacts/` in the feature
   worktree. For a pre-run spec merge, the Designer retains the results for the
   user and handoff. Stop on a failing check and keep the feature worktree.

3. After the checks pass, set `CANDIDATE` and `EXPECTED_TIP` to the recorded
   full commit IDs and `UPDATE_ID` to the run ID or change ID. Keep
   the primary checkout clean and on the target branch. The subshell uses atomic
   `mkdir` to claim a per-branch lock under the Git common directory. For
   `refs/heads/main` the lock is `neumann-factory/refs/heads/main.lock` under
   that directory.

   ```sh
   sh -s -- "$PRIMARY" "$TARGET_REF" "$EXPECTED_TIP" "$CANDIDATE" "$UPDATE_ID" <<'SH'
     set -eu
     cd "$1"
     target_ref=$2
     expected_tip=$3
     candidate=$4
     update_id=$5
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
     printf 'update=%s\npid=%s\n' "$update_id" "$$" > "$lock/owner"

     test "$(git symbolic-ref --quiet HEAD)" = "$target_ref"
     actual_tip=$(git rev-parse --verify "$target_ref^{commit}")
     if [ "$actual_tip" != "$expected_tip" ]; then
       printf 'Target moved to %s. Rebuild and recheck.\n' "$actual_tip" >&2
       exit 1
     fi
     status=$(git status --porcelain=v1 --untracked-files=all)
     test -z "$status"
     incoming_merge=$(git rev-list --max-count=1 --merges "$expected_tip..$candidate")
     if [ -n "$incoming_merge" ]; then
       printf 'Candidate introduces merge commit %s. Rebuild and recheck.\n' \
         "$incoming_merge" >&2
       exit 1
     fi
     git merge --ff-only "$candidate"
   SH
   ```

   The first updater to claim the lock with a passing candidate on the
   current tip can advance the branch. Hold the lock only for the landing
   checks and update. The merge check covers the commits added by this update.
   When the tip has moved, the recipe releases the lock without updating the
   target. Build from the new tip and rerun every required check outside the
   lock before retrying. If the lock is held, inspect its
   owner and retry after release. A crash or hard kill can leave the lock in
   place. Inspect the owner record and confirm with the participating
   Designers and Coordinators that the updater and any Git subprocess have
   stopped. Check the target and checkout for a partially completed update
   before recovering the stale lock. Once confirmed, remove its `owner` file if
   present and remove the empty lock directory with `rmdir`.

4. Clean up only after the full delivery lands. Confirm the run is complete,
   workers and checks have stopped, and the clean feature worktree and branch
   belong exclusively to this delivery. Record the verified source, checked
   candidate, integrated commit, check results and verifier verdict in the run
   artifacts. Confirm that the target contains that landing. After a rebase,
   check the recorded correspondence between the verified source and the
   landed changes. If you cannot establish it, keep the worktree and branch.

5. From the primary checkout, set `FEATURE_BRANCH` to the local name recorded
   at setup (e.g. `codex/export-filter`), `PROJECT_ID` from the attachment and
   `RUN` to the verified run ID. Keep `FEATURE_COMMIT` at the original verified
   commit. Set `INTEGRATED_COMMIT` to the recorded landing, which on Factory
   `main` must equal the checked `CANDIDATE`. Preserve any linked runs first.
   The recipe bundles original commits absent from the landing, verifies the
   external archive and removes the worktree before deleting the local branch.

   ```sh
   (
     set -eu
     cd "$PRIMARY"
     feature_ref="refs/heads/$FEATURE_BRANCH"
     git check-ref-format "$feature_ref"
     test "$feature_ref" != "$TARGET_REF"
     test "$(git symbolic-ref HEAD)" = "$TARGET_REF"
     test "$(git -C "$PROJECT" symbolic-ref HEAD)" = "$feature_ref"
     test "$(git -C "$PROJECT" rev-parse --verify HEAD)" = "$FEATURE_COMMIT"
     changes=$(git -C "$PROJECT" status --porcelain=v1 --untracked-files=all)
     test -z "$changes"
     test "$INTEGRATED_COMMIT" = "$CANDIDATE"
     git merge-base --is-ancestor "$INTEGRATED_COMMIT" "$TARGET_REF"

     source="$PROJECT/.agent/runs/$RUN"
     archive="$HOME/.local/share/neumann-factory/archive/$PROJECT_ID/.agent/runs/$RUN"
     python3 - "$source/run.json" "$FEATURE_COMMIT" <<'PY'
   import json
   import sys

   with open(sys.argv[1]) as record:
       run = json.load(record)
   if run["phase"] != "complete" or run["candidate"]["commit"] != sys.argv[2]:
       sys.exit("The completed run must cover the recorded feature tip")
   PY
     missing=$(git rev-list -1 "$INTEGRATED_COMMIT..$FEATURE_COMMIT")
     if [ -n "$missing" ]; then
       bundle="$source/artifacts/feature.bundle"
       if [ ! -e "$bundle" ]; then
         git bundle create "$bundle" "$feature_ref" "^$INTEGRATED_COMMIT"
       fi
       git bundle verify "$bundle"
       saved=$(git bundle list-heads "$bundle" "$feature_ref")
       test "$saved" = "$FEATURE_COMMIT $feature_ref"
     fi
     mkdir -p "${archive%/*}"
     if [ ! -e "$archive" ] && [ ! -L "$archive" ]; then
       cp -Rp "$source" "$archive"
     fi
     test -d "$archive" && test ! -L "$archive" || exit 1
     diff -qr "$source" "$archive"
     test "$(git -C "$PROJECT" symbolic-ref HEAD)" = "$feature_ref"
     test "$(git -C "$PROJECT" rev-parse --verify HEAD)" = "$FEATURE_COMMIT"
     git worktree remove "$PROJECT"

     git merge-base --is-ancestor "$INTEGRATED_COMMIT" "$TARGET_REF"
     busy=$(git for-each-ref --format='%(worktreepath)%(symref)' "$feature_ref")
     test -z "$busy"
     git update-ref --no-deref -d "$feature_ref" "$FEATURE_COMMIT"
   )
   ```

   A rebased branch can still appear unmerged. The final command deletes the
   exact local ref only if its tip still matches the verified commit. Check
   for other worktrees first because `update-ref` does not protect checkouts.
   Never force removal, sweep other branches or delete a remote branch.

   Stop at the first failure. Keep the branch and any remaining worktree.
   If only branch deletion failed, report the successful landing, archive
   path and remaining branch with the reason. Keep logs from each attempt.
   Remove the detached candidate with plain `git worktree remove` once its
   evidence is saved and it is no longer needed.

## Run a bounded change

An assignment is an execution brief, not a new specification. State the outcome,
canonical sources, allowed files, invariants, exclusions and next action in a
temporary text file. `start` requires a nonempty assignment and copies it into
ignored run storage.

For a Designer handoff, set `PROJECT` to the absolute feature worktree path from
the opening. For direct entry, set it to the supplied or newly created dedicated
feature worktree. Run the following commands there after confirming the branch.

Pass all distinct project-relative paths in a single `--change PATH [PATH ...]`.
The first path is the primary change. The remaining files are binding inputs.
Supply the accepted **project commit** with `--accepted-revision`. The revision
is required for multiple files and optional for one file. This OpenSpec example
selects the proposal, behavioural delta and binding design file.

```sh
cd "$PROJECT"
CHANGE=openspec/changes/my-change
START=$(python3 "$FACTORY/neumann-factory" start \
  --change "$CHANGE/proposal.md" "$CHANGE/specs/example/spec.md" "$CHANGE/design.md" \
  --accepted-revision "$ACCEPTED_PROJECT_COMMIT" \
  --assignment /path/to/assignment.md \
  --role-settings "$SELECTION")
printf '%s\n' "$START"
RUN=$(printf '%s\n' "$START" | python3 -c 'import json, sys; print(json.load(sys.stdin)["run_id"])')
```

When you supply a revision, `start` checks each file's bytes against that commit.
An unrelated commit can advance HEAD. If a selected file is missing or differs from the
accepted revision, identify the path and resolve the discrepancy with the user
before starting the run. Keep `tasks.md` as editable delivery guidance and leave
the shared project configuration as it stands.

The example saves the returned `run_id` in `RUN` for inspection and evidence.
`dispatch`, `checkpoint`, `integrate`, `repair`, `cancel`, `check`,
`complete` and plain `resume` select the
checkout's sole active run, including a blocked run. The helper refuses
delivery when it cannot safely identify that run or an incomplete record
prevents saving progress and regenerating its handoff.
The run starts in `building` with a generated history entry naming the accepted
change. No Builder has been launched. Open the returned
`handoff` path to review the saved assignment and dispatch the Builder directly
with its saved settings. No initial checkpoint is needed.

For an [already-open Coordinator](#already-open-coordinator) using current
defaults, omit `--role-settings`. Startup records the available native
Coordinator identity automatically. Use `checkpoint` to record observations
when returning to a run.

Use the [host runtime](#fresh-sessions-in-the-installed-runtime) for Codex or
[`dispatch --role builder`](#dispatch-a-claude-code-worker) for Claude
Code. After an interruption, run `resume` and resolve protected input and
evidence mismatches before dispatch. In building, the assignment can include
restoring an unavailable check directory. The Factory's `dispatch`
also rechecks the saved agreement, configuration, assignment and current
verification inputs before starting a new worker.

Use the run's **pinned role snapshots** under `inputs/`. `start` saves the
effective Factory revision and reads its committed definitions. The executing
helper must match the committed helper at the run's recorded revision. The run
keeps that revision for the rest of delivery.

While building, edit files, update ordinary guides and commit work as needed.
The handoff and `resume` show the starting commit, the observed checkout and
whether a candidate is pinned. In the `resume` JSON, `checkout` is the observed
state and `candidate` is the pin, which is null in building.
You can run `check --id unit` on its own during
development, including on a dirty checkout. Completion requires eligible
passing results for every configured check.
Each `checkpoint`, `integrate`, `repair` and `cancel` generates a history entry.
Use the optional `--reason` to retain additional context locally. The run keeps
the project configuration captured at startup, including every required check
definition. Valid edits confined to project role defaults apply to future
runs. Restore other configuration changes or start a new run to use them.

After the Builder returns, review the work and commit only the authorised
assignment files. Resolve and clear outstanding blockers. In building,
`integrate` pins the clean commit, including committed project guide edits
outside the selected agreement, and starts verification. The Coordinator still
owns review, Git commits, checks and worker dispatch.

```sh
python3 "$FACTORY/neumann-factory" integrate --report /path/to/builder-return.txt
python3 "$FACTORY/neumann-factory" check --id unit
```

Omit `--report` if the Builder claim is already recorded or the Coordinator is
integrating an existing candidate without a report. To record native Builder
provenance with integration, include the available `--session-id`, `--runtime`,
`--model` and `--effort`, or import a finished Builder `--session-capture FILE`.
Use `--report-session-id ID` to identify a previously recorded producing session.
An earlier development check can count if its clean before and after states,
inputs, check definitions and assignment attempt match the integrated result
and its output is intact. Superseded results stay available for inspection.

Repeat `check` for each remaining configured ID. Commands execute as argument
arrays in the configured project-relative directory with a finite timeout.
Each check needs a safe, accessible directory at its saved path.
During development a check can run when its own directory is available,
even if a different check directory is unavailable. Restore all configured
check directories before integrating or completing.
Results include timestamps, exit status, checkout status before and after the
check, input fingerprint, assignment attempt, output paths and SHA-256 hashes. Failed, unavailable,
interrupted and timed-out results never qualify.
Dirty-tree results remain diagnostic even if the tree is cleaned later.
Timeout/caught interruption terminates the process group. A killed coordinator
can leave a worker alive; inspect it before acknowledging it stopped.

A fresh Verifier launches after integration and after the required results
are ready. A Verifier dispatch during building can help diagnose the work.
The Coordinator must obtain an approval review in a fresh session against the
pinned candidate, accepted inputs and current check results. This responsibility
also applies when recording the observed native identity with the completed
report. The Verifier returns the JSON shape in
[roles/verifier.md](../roles/verifier.md).
It must list the latest captured evidence ID for every required check. Import the
original report bytes, then complete:

```sh
python3 "$FACTORY/neumann-factory" checkpoint \
  --report-kind verifier --report /path/to/verifier.json
python3 "$FACTORY/neumann-factory" complete
```

Any subsequent check clears the active verifier. If the feature checkout drifts
while verifying, restore the pinned commit and inputs, or return to building
through `repair` or `checkpoint --new-assignment FILE`. These recovery commands
remain available within the applicable repair limits if a configured guide
or check directory becomes unavailable. Restore valid guide files and safe
check directories at their saved paths before integrating again.
The shared target tip can move independently. Report
references name accepted document paths (optional `#anchor`).
Blocking omissions, fail/inconclusive verdicts and missing fields cannot pass.

## Pause, resume and repair

### Use a matching Factory helper

Keep `neumann-factory` alongside the `neumann_factory/` package in the Factory
checkout. New runs snapshot the executable and its Python modules. A local edit
to either can cause a revision mismatch, including during `dispatch`. Runs created
with older versions retain their original snapshots and can still use the
checkout that created them.

If the installed helper has changed, use an existing Factory checkout at the
required commit or create a detached worktree. Use `framework_revision` from
the saved run's `run.json` or `role-settings --run "$RUN" --role coordinator`
for a saved run. For a fresh launch, use the selected commit in the helper's
diagnostic, or the project's `framework_ref` under the default policy.

```sh
git -C "$FACTORY" worktree add --detach "$MATCHING_FACTORY" "$FRAMEWORK_REV"
python3 "$MATCHING_FACTORY/neumann-factory" --project "$PROJECT" resume --run "$RUN"
```

Set `MATCHING_FACTORY` to a new absolute worktree path and `FRAMEWORK_REV` to
the required commit. For a fresh launch, use `role-settings --role coordinator`
in place of `resume --run "$RUN"`. Keep using the same project checkout
for delivery. The run keeps its Factory revision and role choices across
installation changes and revised project agreements.

### Resume a run

Before pausing, checkpoint completed work and set the current blocker list with
one or more nonempty `--blocker` values. An active run with outstanding blockers
keeps its building or verifying phase and shows blocked status in the handoff
and `resume`. Integration, configured checks and completion require a cleared
blocker list.
Explicitly name a delivery role if dispatching to investigate. After resolving
the blockers, use `checkpoint --clear-blockers`. The two blocker operations are
mutually exclusive. Pausing and clearing alone preserve the phase, attempt,
repair counts, captured evidence and Verifier approval.
Record observable session information with
`--session-role`, `--session-id`, `--runtime`, `--model` and `--effort`.
Missing observations stay unknown.

Lifecycle commands, `checkpoint` and `resume` derive `next_action` from run progress and current
observations. The handoff shows recovery steps, outstanding required checks,
when to obtain a fresh review, or when the evidence qualifies for `complete`.
The Coordinator decides and runs each step.
`resume` regenerates `handoff.md` without changing `run.json` or rerunning
anything. Use `resume --run ID` to
inspect a specific run, including one that completed or was cancelled.
If the helper identifies a different Coordinator, inspect the handoff and
register the takeover with `checkpoint --session-role coordinator`
before issuing delivery commands. Registration alone leaves the verification
pin in place, even after checkout drift. If a check is unfinished, first confirm
its process and descendants have stopped, then include `--ack-stopped` with
the registration. Delivery can proceed with unknown runtime identity.
Read the handoff, current canonical documents and actual checkout.
Resolve reported protected input and evidence mismatches before dispatching
a worker. In building, the Builder can restore an unavailable check directory
within its assignment. Use `integrate` for reviewed, committed implementation
work ready for verification.
If a command is unfinished, confirm its process and descendants stopped before acknowledging
it with `checkpoint --ack-stopped`, even if the checkout has drifted.
The acknowledgment is a coordinator assertion, not a process-liveness detector.
It records the interruption and invalidates earlier evidence while preserving
the pin and the captured files. If a selected file changes, agree the revision
with the user, commit the revised files, and explicitly name their new project
commit. This also applies to an agreement that started with a single file and
no explicit revision.

```sh
python3 "$FACTORY/neumann-factory" checkpoint \
  --accepted-revision "$REVISED_PROJECT_COMMIT" \
  --reason 'Accepted revised success example'
```

The run keeps the earlier agreement and snapshots and withdraws earlier
verification. When the selected bytes change during verification, the run
releases the pin and returns to building. When only the revision changes,
verification keeps its existing pin. Neither operation resets the repair limits.
In building, use `integrate` when the candidate is ready. Capture fresh required checks
and obtain a fresh verifier for the revised inputs. Verify an OpenSpec change
against the active files across as many bounded runs as needed. Follow the
project's sync and archive procedure once the whole change is accepted.

`repair` starts another attempt of the current assignment in building after
verification or a blocked result. It consumes one repair from the assignment
budget (default two), releases the pin and withdraws earlier evidence.
Resolve and clear any remaining blockers before integrating. Use `checkpoint --new-assignment FILE`
for a materially revised assignment. Both paths release the pin even if the
checkout has already drifted. Identical briefs cannot reset the budget.
Both paths count against the hard four-repair run ceiling. A request that
exceeds a limit saves a blocker while retaining the current phase. Clearing
it leaves the limits in force. Restore the pinned inputs and resolve blockers
if verification can continue. If further implementation is needed at either
limit, obtain the user's scope decision. A materially revised assignment can
use any remaining run budget. At the run-wide limit, further work needs a
replacement run. An observer does not reset limits. Import an advisory return via
`--report-kind observer`; the helper never acts on its recommendations.

Use `cancel` to end an active run and preserve its records, including while
blocked. If checks are unfinished, use `cancel --ack-stopped`
after confirming workers and descendants stopped. Replacement runs are refused
while any earlier run still records a running check.
A new checkout needs a new run. Include the old run ID and the reason for
replacement in the assignment file you pass to `start`.

## Fresh sessions in the installed runtime

For each dispatch, read the role's selected `runtime`, `model` and `effort` in
`run.json`. The read-only `role-settings --run RUN --role ROLE` returns these
settings, their sources and the arguments for the selected role's native CLI.
Run settings follow the run through fresh sessions, assignment changes and
repairs. Valid changes to project role defaults and changes to user defaults
affect future runs. The current run retains its saved settings, sources and
configuration snapshot. Restore other changes to the project attachment
before continuing the current run. An earlier run
with no saved role settings leaves model and effort to the runtime defaults.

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
codex exec --json -C "$PROJECT" \
  --model "$MODEL" -c "model_reasoning_effort=\"$EFFORT\"" - < /path/to/fresh-role-brief.txt
```

Start a fresh session for each worker. A Coordinator can resume from the
saved run files in a fresh or [existing chat](#already-open-coordinator).
When opening a session manually, supply the same role and task pointers.
The native host controls the session's tools, permission modes and sandbox.
Role instructions define the work each agent may do. If required access is
unavailable, report what it blocks and continue independent work.

Record the native session ID, requested settings and available runtime
observations through `checkpoint --session-role ROLE --session-id ID` with
`--runtime`, `--model` and `--effort` for fields the runtime reports. Leave flags
for unavailable observations out. Keep any observed setting even when it differs.
For a worker, the helper records the disagreement and refuses that result. The
Coordinator can record a fresh session using the saved selection, then import
that session's report. Import the report together with its session evidence
using `--report-kind ROLE --report FILE`. After a mismatch in the same
assignment attempt, identify the producing session with its concrete runtime
ID. When importing session evidence and the report together, use a session
capture or specify `--session-id ID`. For a separate report, use
`--report-session-id ID` or give the recorded ID in the Verifier report's
`session_id` or `session.session_id` field. All supplied IDs must agree. A
separate import can use a matching retry's recorded ID. A delayed report from
the mismatched session remains blocked. A concrete Builder session ID is bound
to its recorded assignment attempt. Use the new Builder's ID for each repair
attempt or revised assignment. For a native Verifier, the Coordinator must
obtain a fresh review of the integrated commit and current evidence. The
Coordinator confirms what the session reviewed and when it ran, including
when submitting its observed identity with the completed report. Obtain a
fresh review after a new integration or another required check.

If the runtime rejects a requested setting, preserve its reason and report
the role and saved settings. A native rejection can be recorded using
`checkpoint --session-role ROLE --launch-failure REASON`. Retry the same saved
selection if access returns. To change settings, account for any surviving
workers, cancel the old run and include its ID and the reason for changing
settings in the new run's saved assignment. Resolve the replacement choices
with `role-settings --role coordinator` and pass the new selection to
`start --role-settings`. A replacement can use a suitable
committed candidate with fresh checks and verification. Follow the existing
repair rules and obtain the scope decision if the old run hit its limit.

## Dispatch a Claude Code worker

The Coordinator uses `dispatch` for delivery roles assigned to Claude Code.
Its task options are `--role` and `--brief`. Dispatch requires an active
run and subscription sign-in. It applies the selected role's saved model
and effort automatically. For roles assigned to Codex, use the host or
native CLI as described above.

**Dispatch only in projects you trust.** Unattended Claude Code can read
project instructions, load skills and plugins, and run project or user hooks
without an interactive trust prompt. Review those settings before dispatch.
Role duties and evidence requirements still apply.

This example explicitly selects the Verifier and supplies a focused brief.

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" dispatch \
  --role verifier --brief /path/to/review.md
```

`dispatch` sends the selected role's checked snapshot text, checkout and
run pointers, and the task to a fresh Claude session. If you omit `--role`,
building selects Builder and verifying selects Verifier. A fresh dispatch
from a blocked run requires an explicit delivery role. By default, workers
receive the Coordinator's saved assignment in full. Each worker follows the
shared requirements and the procedures assigned to its role, so a mandatory
Verifier release check reaches the Verifier and a Builder-only trace-analysis
skill applies only to the Builder.

Use `--brief FILE` for an independent task. For example,
`--role verifier --brief /path/to/review.md` replaces the saved assignment text
in this dispatch with the review brief. The run retains its assignment and
attempt.

Claude Code controls tool availability, permission modes and sandbox policy.
Dispatch uses `--permission-prompts none` for every role. Report unavailable
access and its effect on the assignment to the Coordinator, then continue
independent work.

Ordinary dispatch leaves startup to Claude Code. The Factory omits
`--safe-mode` and preserves an inherited `CLAUDE_CODE_SAFE_MODE`. This applies
with Factory tracing off, in metadata mode and when tracing preparation
fails. A [native LangSmith plugin](#link-a-dispatch-to-eu-langsmith) selected
through repository settings uses the dedicated plugin startup described below.

The Verifier and Observer prompts point to a local `review.diff`. In verifying,
the prompt identifies the pinned candidate and the diff compares the run's
starting commit with that exact commit. During building, the diff compares the
starting commit with dispatch HEAD and includes tracked working-tree changes.
The helper uses Git's built-in diff and rechecks the selected run and any pin
after subscription preflight, before launch and on worker return. Drift
detected on return invalidates the review even if the checkout is restored
before import. A Verifier capture retains its launch context when imported
on its own or together with a report. Read ignored evidence by its
recorded path because searches can skip those files. The Verifier can use
available tools for independent diagnostics while preserving the candidate,
acceptance criteria, run state and evidence. Only the Coordinator writes run
state, integrates implementation changes and captures authoritative checks.
Missing mandatory evidence blocks a pass. Dispatch grants no authority to
publish or deploy.

Each fresh dispatch prints its `capture_directory` under
`.agent/runs/<run-id>/artifacts/claude-<session-id>/`. It writes raw stdout and
stderr along with the exact supplied `prompt.md`, `invocation.json` and
`events.jsonl`. To check what entered context, inspect that prompt and the file
reads observed in the local stream. A runtime inventory can list skill names.
`dispatch` records `worker_dispatched` before starting Claude and `worker_outcome`
when the process returns or the command catches a failure. The events and
invocation record share the dispatch, project, run, assignment, attempt and
Claude session IDs. A dispatch without an outcome event indicates an incomplete
event record. The invocation retains the requested selection, the runtime's
observations and any disagreement. The capture's exit status preserves the
runtime's own outcome.

The Coordinator imports a finished invocation after dispatch. Set `CAPTURE` to
the returned `capture_directory`. Use `checkpoint` to import the invocation
and optionally record a report. To import a Builder capture while adopting the
reviewed commit, use `integrate --session-capture FILE`.

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" checkpoint \
  --session-capture "$CAPTURE/invocation.json"
```

### Select factory tracing for a checkout

Run and dispatch commands use one consumer selected in the target checkout's local Git configuration.

| Selection | Command |
| --- | --- |
| Installed executable | `git -C "$PROJECT" config --local neumannFactory.tracingPlugin /absolute/path/to/plugin` |
| LangSmith with the opt-ins below | `git -C "$PROJECT" config --local neumannFactory.tracingPlugin langsmith` |
| Off, including existing runs and Factory-selected native hooks | `git -C "$PROJECT" config --local neumannFactory.tracingPlugin off` |
| Restore the checkout's previous defaults | `git -C "$PROJECT" config --local --unset neumannFactory.tracingPlugin` |

An explicit selection takes precedence over saved LangSmith settings.
With the selection unset, existing LangSmith settings and Factory run receipts can
still select the bundled adapter. Without configuration the Factory exports
no traces. Set the selection to `off` to disable Factory tracing for the
checkout. Claude Code still communicates with its model provider, and
independently configured hooks and plugins can still run and send data.

### Write a tracing plugin

Install a trusted executable and select its absolute path. The factory invokes it directly with no arguments, the target checkout as its working directory, and a single UTF-8 JSON object on standard input. Return zero after accepting the observation. The factory ignores executable output and reports launch failures, non-zero status and timeouts on its own standard error. An external callback has three seconds, after which the factory stops its process group. Each invocation is independent. Use an ignored receipt or an external destination for plugin state. Authoritative run records, captured evidence and verification decisions belong to the factory.

Version 1 observations carry `version`, `event`, `timestamp` (ISO 8601 with timezone), `project_id`, `run_id`, `assignment_id` and `attempt`. Consumers should accept additional fields.

| Event | Additional metadata |
| --- | --- |
| `run_started`, `run_checkpoint`, `run_completed` | Saved `phase` (`building` on `run_started`), `created_at`, `framework_revision`, `blocker_count` and the runtime's Coordinator chat ID when available. Active runs with a positive blocker count are blocked and keep their phase. Integration, repair, cancellation and saved completion blockers emit `run_checkpoint`. Resume has no callback. |
| `worker_dispatched` | `dispatch_id`, `worker_session_id`, `worker_role`, `runtime` (`claude-code`) and any observed Coordinator chat and turn IDs. The local dispatch record already exists. |
| `worker_outcome` | The same worker identity, `started_at`, `duration_ms`, process `exit_status` (null if unavailable), `interrupted` when observed, and the stream metadata below. The local outcome has been saved. |

Building and verifying phases supply the default Builder and Verifier roles. The `--role` option selects the role and its trace label. The optional `model` comes from session initialisation, or the first observed assistant model if initialisation omits it. The `models` array identifies the model reported by each observed response and includes timing, block types and input usage where available. The `tools` array carries an observation ID, a built-in tool name (or `Tool call`), and an outcome of `returned`, `error` or `result_unobserved`. A tool's optional `model_response_id` matches the corresponding entry in `models`. Model identity stays unknown when the runtime omits it, even with a saved model selection.

`dispatch` obtains `coordinator_chat_id` from the current unambiguous Codex
thread at dispatch, including after resumption in a different chat. It adds
`coordinator_turn_id` when the active thread's rollout identifies a turn.
This applies to Desktop, CLI and Work Mode threads. When no thread is
available, the dispatch still carries its run and worker identities.
The worker starts with its own Claude session ID. Inherited native identity
variables are cleared from its environment even when tracing is off. The
common protocol contains metadata only. The local capture can include
prompt text, responses, tool arguments and raw results. An integration must
own any separate opt-in for exporting conversation content.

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

Use an authenticated EU LangSmith CLI profile. Set both values in the target
checkout's local Git configuration to submit traces on routine dispatches.

```sh
git -C "$PROJECT" config --local neumannFactory.langsmithEuProject "$TRACING_PROJECT"
git -C "$PROJECT" config --local neumannFactory.langsmithProfile "$EU_PROFILE"
```

With the bundled adapter selected and no native plugin configured,
dispatch publishes metadata using those settings.

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" dispatch --role verifier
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
counts. The Factory excludes prompts, response text, tool arguments and raw
results from metadata submissions.

For a checkout approved for cloud content tracing, set the installed LangSmith
plugin directory in its local Git configuration:

```sh
git -C "$PROJECT" config --local neumannFactory.langsmithNativePlugin "$LANGSMITH_PLUGIN_DIR"
```

This opt-in applies to ordinary dispatch commands whenever the bundled
adapter is selected. A relative plugin path resolves from the target checkout
root. To return to metadata-only tracing, unset
`neumannFactory.langsmithNativePlugin` in local Git configuration.

For this opt-in, the Factory clears `CLAUDE_CODE_SAFE_MODE` for the worker,
passes the selected plugin directory, disables other settings sources and
supplies an empty, strict MCP configuration. Native tracing uses the EU
project and CLI profile and nests Claude Code turns under the Factory session.
Expand a turn to inspect visible model inputs and responses, tool arguments and results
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
alongside the Claude session. After successful worker publication, the
LangSmith adapter starts a background job tied to the original capture and
recorded destination. It retries for up to an hour while the native traces
become visible. Selecting `off` or a different integration stops further
nesting. The job copies published Claude spans into the Codex trace and
links back to the original Claude Threads entry. The copied
spans carry their source IDs and omit usage accounting fields. Building and
verifying phases give the branches their default names. Use `--role` to select
a different delivery role.

The capture's `langsmith.json` records worker publication status.
`codex-nesting.json` records the background job's status and
`codex-nesting.log` records job errors when available. These receipts are
independent of the worker's exit status and verification. Tracing settings
apply to new dispatches. Existing captures remain local and cannot be
submitted or retried through dispatch.

## Verify the helper

```sh
cd "$FACTORY"
python3 -m unittest discover -s tests -v
```

Tests use temporary local Git repositories with explicit identities and
isolated home directories for Factory role settings. They cover
attachment/isolation, pause/resume, drift, stale/altered/missing evidence, dirty
checks, real interruption, timeouts with descendant cleanup, repair bounds and
non-destructive recovery. No model is simulated as a live review.

## Boundaries

The Coordinator invokes all state-changing helper commands, including checks.
Builders and reviewers write isolated reports. The Verifier can diagnose with
available tools while preserving the candidate and shared evidence. For each
additional check needed as evidence, the Verifier asks the Coordinator to
capture it. Completion requires captured evidence. A checkout-wide lock
serializes helper writes and run selection. The helper releases it before
starting a worker. Each checkout has one active run and one Builder.

The coordinator commits only assignment files. Never automatically stage, reset,
clean or stash unrelated work. Ignored test output is allowed; unignored output
makes a check diagnostic. Deliberately fix ignore rules, commit and recheck if
appropriate. When switching checkouts, start a new run and record the previous
run ID and reason for switching in its assignment.

The gate proves evidence consistency, not requirement completeness, verifier
judgement or independent reasoning. Commands and local coordinators are trusted;
this helper is not a security boundary against malicious commands or state edits.
Ignored records are not backed up by Git. Copy a stopped run directory to your
chosen backup location when retention matters; review it for sensitive output.
