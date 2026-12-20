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
python3 "$FACTORY/neumann-factory" --project "$PROJECT" roles explorer
```

The helper refuses an explicit subdirectory or a missing worktree before
creating project files. Relative paths for assignment and focused brief files
start in the directory where you run the command.

## Explore an existing project

Open [Explorer](../roles/explorer.md) for orientation, a focused question or
a return to an earlier discussion. [Choose a project](#choose-a-project) and
resolve the launch from its worktree before opening a fresh chat.

```sh
python3 "$FACTORY/neumann-factory" roles explorer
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
Open Explorer independently of delivery. No attachment or
run is created. The host controls tool access. Explorer keeps the investigation
in chat unless you ask to save it.

## Review modules and interfaces

Open [Architect](../roles/architect.md) directly in the project. From the
[project worktree](#choose-a-project), resolve the
[launch settings](#choose-role-settings-before-launch).

```sh
python3 "$FACTORY/neumann-factory" roles architect
```

For an attached project pinned to a revision without Architect, the
[latest local version policy](#follow-the-latest-local-factory-main) works
once the Factory's local `main` includes the role. The project pin stays intact.

Apply `role_settings.architect` in the host or pass `argv` to the selected
runtime. Use the returned `framework_revision` for the role and both skills.
The host controls tool access. No project attachment or delivery
run is needed.

> Use roles/architect.md from Neumann Factory at [Factory path], revision
> [framework_revision]. I'm using Codex with gpt-6.2-sol at high effort.
> We keep changing the invoice filters. Which interface makes that hard?

A broad review recommends where to start. To go deeper, pick a finding or
start with a focused question such as “How could Export use the same
filters as the table without knowing about pagination?” Architect compares
the existing design and alternatives, including what might break and how
to test the benefit. It can recommend keeping the design. The review stays
read-only. Take an open recommendation to Designer to shape a change, or use
[background delivery](#keep-the-conversation-open-during-delivery) for a
settled refactoring.

## Keep the conversation open during delivery

Add this request to your Architect or Designer opening, or give it in an
existing conversation.

> Stay in this role. Group related decisions and show me one line per ready
> batch. Wait for my “go” on each recap, then ask a background Coordinator to
> implement, verify and land that batch on local `main`. Only interrupt for
> decisions. Show the full picture when I ask.

For example, imagine a project that still has a `roles --run` option.

| You say | What happens |
| --- | --- |
| “Could we remove `--run` from `roles`?” | Architect compares options. |
| “Yes, remove it. How would we get the saved settings?” | The replacement is still open, so the review continues. |
| “Use `resume` for the saved settings and revision. Let's discuss the repair budget next.” | **Lookup** · Remove `roles --run`, return saved settings and revision from `resume`, and keep history file-based. Say “go” to deliver to local `main`. Go also approves sending this change’s specs, relevant source, diff and check evidence to Anthropic via Claude Code for review and necessary rechecks. |
| “Go. Why do we need a per-assignment limit?” | Architect sends the lookup batch once and answers the question in the same turn. |
| “Could we also rename a field in the output?” | If agreed and safe to land separately, it goes into a follow-up batch. |
| “An existing client depends on that flag. Hold the lookup change.” | Architect requests a hold immediately and checks the Coordinator's acknowledgement and target history. If the change already landed, the correction takes a new change. |

Designer uses the same route. With Claude Code selected, a recap might say
“**Export** · Include all filtered rows, preserve the CSV columns and land on
local `main`. Go also approves sending this change’s specs, relevant source,
diff and check evidence to Anthropic via Claude Code for review and necessary
rechecks.” The Coordinator receives the accepted commit, worktree and the
user's approval for that batch. If an independent invoice editor batch uses a
Codex Verifier override, its line can read “**Invoice editor** · Keep the
selected invoice open after save and land on local `main`. Say ‘go’ to
deliver.” “Go Export. What if the CSV spans two pages?” approves Export and
its stated review. The editor waits for its own go. A dependent batch waits until
its prerequisite lands and is checked. Architect stays read-only and the
Coordinator records the refactoring in the project's usual requirements
location before starting delivery.

The host governs session creation, permissions, return messages and whether
delivery can continue after closing a chat. If the host cannot start a
background Coordinator, use the supplied opening and resolved settings in a
fresh chat with the selected runtime. For Designer, open that chat in the
existing feature worktree. For Architect, the opening asks the Coordinator
to create the worktree. Reconcile a possibly successful launch before using
the opening as a replacement.

Expect a brief handoff receipt and outcomes inline. Only decisions should
interrupt the discussion. When you return, the interactive role checks the
Coordinator session, actual worktrees,
[active or archived run records](#resume-a-run) and the local target's Git
history quietly. If the original owner has stopped, follow the existing takeover
procedure for an active run. Keep one owner while the outcome is uncertain.
Use the integrated commit to confirm landing. A completed run can still await
landing and a missing worktree leaves the outcome unknown. Ask for the batch's
observed status and any remaining cleanup in the original conversation.
[Shared workflow](../workflows/change.md#deliver-batches-in-the-background)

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
revision. If using caller overrides, include the absolute path to the
original overrides file for `start ASSIGNMENT --overrides FILE`. The Designer stops editing
and the Coordinator takes over edits and delivery in that worktree. You can close the design chat.
[Designer role and handoff message](../roles/designer.md)

If you already have a self-contained accepted assignment or an actionable
accepted spec, open a Coordinator chat directly. Give it the bounded outcome
and any authoritative requirements with their agreed paths and revision.
Supply the dedicated feature worktree if you have one. Otherwise, the
Coordinator [creates one from a recorded target-branch base](#create-a-feature-worktree)
before [starting the run](#run-a-bounded-change).

### Choose role settings before launch

Each role has a runtime, concrete model ID and explicit reasoning effort.
The selected Factory revision supplies the shipped settings. The current
defaults are Codex `gpt-6.2-sol` at `high` for Explorer, Architect, Designer,
Coordinator, Builder and advisory Observer, and Claude Code
`claude-opus-5-5` at `high` for Verifier.

Explorer and Architect each have independent settings. For example, pass
`--overrides "$OVERRIDES"` to the [Architect lookup](#review-modules-and-interfaces)
with `{"roles":{"architect":{"effort":"medium"}}}` in that file. This changes
only that launch. Each standalone role requires an explicit lookup with
`roles explorer` or `roles architect`. Coordinator preflight and saved runs keep the original five roles.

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

Run `roles` to inspect all delivery settings or `roles ROLE` to include launch
arguments for one role. For each field, `roles` checks `caller` first, followed by `project`,
`user` and `shipped`. The `sources` object records which layer supplied each
field. Fields inherit only from entries for the selected runtime. When
switching a runtime, give the caller override a concrete model ID and any
required effort that its runtime cannot inherit.

Resolve a Designer or Coordinator from the project worktree before opening
the chat. When using an override file, set `OVERRIDES` to its absolute path.
An automated launcher can keep the lookup output in `SELECTION` to read the runtime and arguments.

```sh
python3 "$FACTORY/neumann-factory" roles designer
python3 "$FACTORY/neumann-factory" roles coordinator --overrides "$OVERRIDES" > "$SELECTION"
```

Omit `--overrides` when using defaults. Include the runtime, model and effort
in the role opening. For a Codex peer-chat action with explicit model and effort
controls, pass the model ID as `model` and the effort as `thinking`. Where the
operator selects the runtime or settings manually, give them the choices and
role opening before the chat starts. If you used overrides, keep the
original file available until the Coordinator runs `start ASSIGNMENT --overrides "$OVERRIDES"`.
Startup accepts partial overrides such as `{"roles":{"builder":{"effort":"medium"}}}`.
The lookup output serves only to choose the launch settings.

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
bounded task in `OPENING`. Include `--overrides "$OVERRIDES"` in the
startup instructions when the launch used one-run overrides. Initialise a new
attachment before starting delivery. The helper resolves current defaults at
startup and records their sources alongside the caller choices. The effective
Factory revision may have advanced since lookup. Use a matching helper for the
revision selected at startup. The run keeps its selection and revision even if
you remove the overrides file or change defaults later.

Use the selected runtime's binary and the `argv` from the pre-launch output.
This example sends the opening on standard input and retains each runtime's
native session stream. Use the runtime's controls for
[tool access and permissions](#worker-sessions-in-the-installed-runtime).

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

The bundled evaluation driver applies the resolved settings to its isolated
Codex launch and passes the same raw overrides file to the Coordinator. Its sandbox
requires Codex for the delivery roles. See the [evaluation guide](../evaluation/README.md#compare-solvers-on-an-individual-case).

#### Already-open Coordinator

You can start or resume a run in your current chat without confirming its
settings. At `start`, the helper records native identity in `run.json`.
`CODEX_SESSION_ID` identifies the root Codex session and `CODEX_THREAD_ID`
identifies the active thread. `CLAUDE_CODE_SESSION_ID` identifies a Claude
Code session. Missing or ambiguous identity and unavailable model and effort
stay unknown. The saved launch choices are recorded separately.
Start directly with the current defaults or pass the raw caller choices with
`start ASSIGNMENT --overrides "$OVERRIDES"`. No prior lookup is needed for an existing chat.

On return, run `resume` to inspect the handoff. When replacing the Coordinator,
use `resume --takeover` to record the new available identity. Known displaced
Coordinators need an explicit takeover before returning to delivery. A model-matched
evaluation still requires independent observations of the requested model and effort.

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
  user and shipped defaults. Remove any obsolete `repair_limit` setting
  before attaching or starting a run with the new helper.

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
Otherwise, start from a suitable committed revision of the intended target
branch. A self-contained agreement can use the current committed tip. When
the agreement cites project files, the selected revision must contain their
exact accepted versions. The agreed revision of those files can precede
`BASE_COMMIT`. Resolve discrepancies before startup and preserve the primary
checkout's branch and local work.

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
cleanup. Use `tools/land.py` for a completed Neumann Factory delivery to local
`main`, or follow the manual recipe below. Completing an intermediate run
leaves its feature branch and worktree available for the remaining delivery.
Consumer projects use their own conventions. Designers, Coordinators and
manual updaters of Neumann Factory's `main` share the same branch lock and
checked fast-forward.

#### Automated delivery

Start in the primary checkout with the [contributor dependencies](OPENSPEC.md)
installed. The script uses its OpenSpec tools in the detached checkout without
installing packages. Keep unrelated files and dependency output out of the
feature checkout. For Python checks, set `PYTHONDONTWRITEBYTECODE=1` before
integration to avoid leaving ignored caches.

After the full change passes verification and all workers stop, supply the
dedicated worktree, branch, recorded base and completed run. Add
`--linked-run ID` for each earlier run in this checkout. The script reads the
verified commit from the run and the single project-relative OpenSpec proposal
path from the saved original assignment. It checks that the proposal is active
in the verified feature and that the replayed change matches before archiving.

```sh
python3 tools/land.py prepare --project "$PROJECT" --feature-branch "$FEATURE_BRANCH" \
  --base "$BASE_COMMIT" --run "$RUN"
```

Preparation records the target tip, rebases in a detached worktree and commits
the OpenSpec sync and archive there. Keep the printed `attempt.json` path as
`ATTEMPT` and note the full candidate commit. If the rebase conflicts,
inspect the capture, resolve within scope in the detached worktree and finish
the rebase. Resume from the clean result with
`python3 tools/land.py finish-prepare "$ATTEMPT"`.

Review the exact candidate even after a clean rebase. Compare the verified
feature diff, intervening changes on `main` and the combined diff from the
recorded target tip. Check interactions and lost behaviour against both
accepted scopes. Test plausible failures where useful. Save `REVIEW_FILE`
outside the worktrees. Start with `Candidate <full commit ID>` on its own line.
Record the findings, checks and scope decisions below it. Resolve in-scope
issues and ask the user to decide if accepted behaviours conflict. If a resolution
changes the verified result, capture fresh feature checks and a fresh verdict
in a linked run before landing. A moved target alone needs no extra Verifier.

```sh
python3 tools/land.py land "$ATTEMPT" --review "$REVIEW_FILE"
```

The script saves the review, commands, output, results and checkout identities
in the run's artifacts. It runs all required checks outside the lock, then
fast-forwards local `main` under the shared lock. If the target moved, prepare
again, repeat the review and rerun the checks. Preserve failed attempts.
Use the manual procedure below if an unusual integration needs a separate
resolved candidate. The same review and verification rules apply.

After landing, the script bundles original commits missing from the landed
history, confirms the external archive of the delivery and linked runs, then
removes clean worktrees and the unused feature branch. A cleanup blocker
leaves the landing in place. Inspect ignored files, locked or changed
worktrees and archive differences. After resolving the blocker, retry with
`python3 tools/land.py cleanup "$ATTEMPT"`. If the feature worktree is gone,
use the copy of `attempt.json` under
`~/.local/share/neumann-factory/archive/$PROJECT_ID/.agent/runs/$RUN/artifacts/`.

For an approved Observer handoff, add `--feedback-handoff TOKEN` to the
`land` command. After the checked fast-forward and before cleanup, the tool
records the integrated commit against the handoff. For a project with feedback
enabled it also records ordinary Factory landings. The attempted recording and
any diagnostic stay with the archived landing evidence in
`feedback-outcome.json`. Feedback availability is independent of landing checks
and cleanup.

#### Manual and spec-only landing

Set `TARGET_REF=refs/heads/main` for Neumann Factory. Spec-only landings use
the same validation and update steps and retain the feature branch and
worktree for delivery.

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

   Select the checks before setting up dependencies. For an edit to Neumann
   Factory's root README, use the [README-only landing checks](#readme-only-landing-checks)
   in step 2. All other changes require the full configured checks.

2. Inspect the candidate against `EXPECTED_TIP` to confirm the proposed changes
   are within scope and the verified feature or accepted spec versions are
   present, including any changes already on the target. For delivery, record
   the Coordinator integration review for this exact commit using the same
   scope, interaction and focused-check guidance as automated delivery. Run
   every required project check on the clean, committed candidate.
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
     git merge --ff-only --no-overwrite-ignore --no-autostash "$candidate"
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
     ignored=$(git -C "$PROJECT" ls-files --others --ignored --exclude-standard \
       -- . ':(exclude).agent/runs/**')
     test -z "$ignored"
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

#### README-only landing checks

For a manual edit to Neumann Factory's root `README.md`, follow steps 1–3
above. In step 2, run this from the clean detached candidate's root with
the recorded full commit IDs. Keep the output with the landing evidence.

```sh
python3 "$PRIMARY/tools/check_readme.py" "$EXPECTED_TIP" "$CANDIDATE"
```

| Exit | Action |
| --- | --- |
| 0 | The diff and local link checks passed. Go straight to step 3. Skip the Python suite, OpenSpec and dependency installation. |
| 3 | The range does not qualify. Run the full configured project checks before step 3. |
| Other | Stop. Resolve the failure and check the new candidate. |

The tool inspects every incoming commit and the net change from local
`main`. Only edits to the existing root README qualify. A second file,
even one changed and then restored, requires full checks. A failed link or
whitespace check blocks landing. If the tip moves, prepare a new candidate
and repeat selection and checks.

The link check resolves Markdown links, images and reference definitions
against tracked paths and checks fragments against Markdown headings.
It ignores code examples and makes no network requests. This exception
applies only to landing. Existing runs still need all their configured
evidence and review.

## Run a bounded change

The original assignment is the run's accepted agreement. State the outcome,
scope, invariants, exclusions, applicable checks and any review disclosure and
approval. It can state the requirements directly or cite authoritative project
files and their agreed revision. Keep project specifications in their usual
locations. The helper saves the nonempty original assignment in ignored run
storage and checks its identity throughout delivery. Restart, takeover and
repair retain the same agreement.

For a Designer handoff, set `PROJECT` to the absolute feature worktree path from
the opening. For direct entry, set it to the supplied or newly created dedicated
feature worktree. When the agreement cites project files, check them against
their agreed revision and resolve discrepancies with the user before startup.
When delivering Neumann Factory itself, include the exact active proposal path,
such as `openspec/changes/my-change/proposal.md`. Keep `tasks.md` as editable
delivery guidance.

```sh
cd "$PROJECT"
START=$(python3 "$FACTORY/neumann-factory" start /path/to/assignment.md --overrides "$OVERRIDES")
printf '%s\n' "$START"
RUN=$(printf '%s\n' "$START" | python3 -c 'import json, sys; print(json.load(sys.stdin)["run_id"])')
```

Keep `RUN` to locate saved evidence. The ten commands are `init`,
`roles`, `start`, `dispatch`, `report`, `integrate`, `repair`,
`cancel`, `resume` and `complete`. Delivery commands select the checkout's
sole active run. The helper refuses ambiguous selection or incomplete records.

Open the initial handoff and launch the Builder with the saved settings, using
the native host for Codex or `dispatch` in building for Claude Code. Read
only the worker's pinned role snapshot under `inputs/`. The executing helper
must match the recorded Factory revision. An already-open Coordinator can
omit `--overrides` at start and use current defaults.

During building, edit ordinary files and guides, commit when ready and run
development diagnostics directly. The handoff distinguishes the historical
starting commit and observed checkout from the pin, which is null in building.
The run retains its accepted requirements and configured checks. Valid changes
confined to role defaults apply to future runs.

Review the Builder's work and commit only the authorised files. Run
`integrate` to pin the clean commit, snapshot committed guide changes and
capture every configured check. Supply a native Builder claim with
`integrate --report FILE [--session-id ID]` if it has yet to be recorded.
Take the native `builder_return_id` from `resume` or the handoff in building
and give it to the Builder before the turn. The original report starts with
`Builder return ID: ID` on its own line. Keep that ID, the return bytes and any
host-observed producer ID together. A repeat import of the same current return
keeps its report identity. Before another turn in the same attempt, collect
the previous return and give the Builder the new ID from `resume`. If you need
to replace a Builder before registering its return, follow the
[native replacement procedure](#replace-an-outstanding-native-request).
Integration persists the pin before launching checks and reports their outcomes.
Each result includes the command, before and after checkout, inputs, attempt,
output paths and hashes. An ineligible or failed check leaves the run verifying.
After restoring any drift, run `integrate` again on the same pin to retry
failed or missing results. Passing evidence stays eligible. A new captured
check withdraws any earlier approval. Development diagnostics run separately.

After checks qualify, obtain a new Verifier verdict for the pinned commit,
accepted inputs and latest evidence IDs. Claude dispatch records its return
automatically. For a native review, submit the original JSON with the available
identity in one command. See the required shape in [the Verifier role](../roles/verifier.md).

```sh
python3 "$FACTORY/neumann-factory" report verifier /path/to/verifier.json --session-id "$VERIFIER_ID"
python3 "$FACTORY/neumann-factory" complete
```

After integration and checks, take the native `verifier_review_id` from
`resume` or the handoff and give it to the Verifier with the current evidence.
Use the original report with that review ID. A retry with identical bytes and
producer identity retains the original report and leaves the current verdict
in place. The helper checks the cited evidence and known provenance. A passing
verdict cannot contain blocking omissions. If you need to replace a Verifier
before registering its verdict, follow the
[native replacement procedure](#replace-an-outstanding-native-request).

### Replace an outstanding native request

Plain `resume` is read-only for saved run state. It regenerates the handoff
and returns the same native request ID while the request context is unchanged.
Submit native Builder and Verifier reports when the original returns arrive.

If you need to replace an outstanding request before its report is registered,
account for the outstanding workers and confirm the displaced turn has ended.
Inspect the actual checkout for work the Builder left and preserve the original
request, available results and evidence. Run `resume --takeover` with the
matching Factory helper before starting the replacement, even in the same
Coordinator session. This retires the outstanding native request IDs while
preserving the current attempt, repair budget and captured checks.

Give the replacement Builder the fresh `builder_return_id`, current assignment,
checkout context and repair findings. Give the replacement Verifier the fresh
`verifier_review_id`, current candidate, requirements, captured checks and
outstanding findings. Reject any delayed response bearing a retired ID, even if
it arrives first. Preserve it with its original request evidence.

## Pause, resume and repair

### Use a matching Factory helper

Keep `neumann-factory` alongside the `neumann_factory/` package in the Factory
checkout. New runs snapshot the executable and its Python modules. A local edit
to either can cause a revision mismatch, including during `dispatch`. Runs created
with older versions retain their original snapshots and can still use the
checkout that created them.
Use that pinned helper and the saved project settings for runs created before
the ten-repair allowance.

If the installed helper has changed, use an existing Factory checkout at the
required commit or create a detached worktree. Use `framework_revision` from
the active run's `run.json` or `resume` output. For a fresh launch, use
the selected commit in the helper's
diagnostic, or the project's `framework_ref` under the default policy.

```sh
git -C "$FACTORY" worktree add --detach "$MATCHING_FACTORY" "$FRAMEWORK_REV"
python3 "$MATCHING_FACTORY/neumann-factory" --project "$PROJECT" resume
```

Set `MATCHING_FACTORY` to a new absolute worktree path and `FRAMEWORK_REV` to
the required commit. For a fresh launch, use `roles coordinator`
in place of `resume`. Keep using the same project checkout
for delivery. The run keeps its Factory revision and role choices across installation changes.

### Resume a run

Use `resume` to regenerate the sole active run's handoff without changing
`run.json`. It returns the saved `framework_revision` and `role_settings`.
If there is no active run, the helper reports that. If multiple runs are
active, inspect each named record and account for its workers. The helper
never selects by recency.

For completed or cancelled work, open `handoff.md`, `run.json` and
`artifacts/` directly under `.agent/runs/$RUN/`. After cleanup, use the
[verified archive](#land-and-clean-up-your-feature) at
`~/.local/share/neumann-factory/archive/$PROJECT_ID/.agent/runs/$RUN/`.
Historical inspection leaves those files intact.

The active handoff explains outstanding checks, input and evidence drift,
repairs used and review eligibility. Use `resume --takeover` to record
replacement ownership of the active run before issuing delivery commands.
The existing pin, settings and evidence carry through takeover. The same
command retires an [outstanding native request](#replace-an-outstanding-native-request)
before you replace it.

An unfinished check shows its evidence ID and available process details.
Investigate side effects and ensure the process and descendants have stopped.
Deliberately use `integrate` on the same clean pin to account for the
interruption and run outstanding checks, or `cancel` to end the run.
Resume itself starts no work. Timeout and caught interruption stop the
check's process group. A killed helper can leave a worker running.

If referenced requirements drift, reconcile them with the original agreement.
Restore the agreed requirements or obtain approval for a new agreement. Cancel
and start a linked run with a new original assignment, recording the old run ID
and replacement reason. New
runs capture fresh checks and require fresh verification.

When the pinned checkout drifts, restore the candidate and guide inputs, or
use `repair` to release the pin and start another attempt within the current
assignment. Use `repair FILE` for a materially revised brief
within the accepted agreement. The new assignment starts at attempt one.
Each successful repair uses one of the run's ten repairs, preserves history
and withdraws previous verification. Retrying a check, inspecting a run,
taking over or submitting a refused request leaves the count unchanged.
Restore unavailable ordinary guides and check working directories before
reintegrating. A missing or unsafe directory cannot redirect a check to the
project root. It does not prevent an otherwise valid repair.

The attempt started by the tenth repair can still be integrated, verified and
completed. If replacement work is needed at the limit, obtain a human scope
decision before proceeding. Stop earlier when progress stalls. Use
`report observer FILE [--session-id ID]` for native advice. The Coordinator
decides how to act on it.

After accounting for surviving workers, use `cancel` to end the run.
You can include one optional explanation, for example
`cancel "Replacing the accepted agreement"`. The helper keeps it in local
history and omits it from traces. Without an explanation the helper generates
a cancellation message. Integration and repair record their own history.

## Worker sessions in the installed runtime

For each dispatch, read the role's selected `runtime`, `model` and `effort` in
`run.json` or use the `role_settings` and `framework_revision` returned by
`resume`. The `roles` command always resolves a fresh launch. Older runs
without stored choices leave the model and effort to the runtime.
Run settings follow the run through fresh sessions, assignment changes and
repairs. Valid changes to project role defaults and changes to user defaults
affect future runs. The current run retains its saved settings, sources and
configuration snapshot. Restore other changes to the project attachment
before continuing the current run.

When using Codex's native fresh subagents (`fork_turns: "none"`), apply the saved
`model` and `effort` through the host's per-spawn model and reasoning effort
controls where available.
Each brief supplies the target and Factory checkout paths, run ID, the worker's
own pinned role and relevant canonical sources. Give the Builder its assignment,
and the Observer its bounded question and staged reading order. For the initial
Verifier brief, follow the [Coordinator role](../roles/coordinator.md) and give
the accepted agreement, authoritative requirements, and references to the
baseline, pinned candidate, review diff and captured evidence. Omit Builder
conclusions, solution summaries, inline implementation diffs and implementation
tests. The Verifier derives scenarios from the agreement and pre-change
behaviour before inspecting the implementation. Give a resumed Coordinator
the checkout, run and its pinned role pointers. The Coordinator imports
returns and captures checks.

The installed Codex CLI can apply the saved arguments when opening a fresh
session directly. Here `MODEL` and `EFFORT` come from the saved selection for
the role being launched.

```sh
codex exec --json -C "$PROJECT" \
  --model "$MODEL" -c "model_reasoning_effort=\"$EFFORT\"" - < /path/to/fresh-role-brief.txt
```

For a follow-up turn, use the exact thread ID returned by the earlier
`thread.started` event for this role and run. Wait for the previous turn to
finish and include the new return or review ID in the brief. Keep the
role's permissions in `SANDBOX` (such as `read-only` for the Verifier)
and check the returned thread ID before importing.
A shortcut such as `--last` could select another role or checkout.

```sh
codex exec -s "$SANDBOX" -C "$PROJECT" resume --json \
  --model "$MODEL" -c "model_reasoning_effort=\"$EFFORT\"" \
  "$THREAD_ID" - < /path/to/follow-up-brief.txt
```

Normally continue the Builder after a repair or revised assignment when the
host can reliably address the same conversation. Supply the current assignment,
repair findings and current return ID, and have the Builder inspect the
checkout before editing. Account for the previous turn and its edits before
continuing or replacing it. The Coordinator may choose a fresh Builder with
the saved settings. With a native host, collect the response to the requested
turn and discard delayed responses from a replaced worker.

Start a separate session for the first Verifier. Continue the same run's
Verifier after a repair or revised assignment when the host can address that
conversation reliably and the prior turn has ended. Use a fresh Verifier with
the saved settings if continuation is unavailable, the turn outcome is unknown,
or repeated misunderstandings or conflicting assessments call for another
reviewer. In follow-up briefs, include the earlier Verifier findings and the
current evidence so the reviewer can revisit the scenarios and add cases for
the repair and relevant regressions.
An Observer starts in a fresh session for each question. A Coordinator can resume from the
saved run files in a fresh or [existing chat](#already-open-coordinator).
When opening a session manually, supply the role instructions, original
agreement, current assignment and any focused task or review context.
The native host controls the session's tools, permission modes and sandbox.
Role instructions define the work each agent may do. If required access is
unavailable, report what it blocks and continue independent work.

Submit an original native return with `report ROLE FILE [--session-id ID]`
for builder, verifier or observer. Use the host-observed producer ID when
available. If the report includes an ID, it must agree. Reports are claims.
The helper checks known provenance and refuses stale or mismatched
producers. Runtime observations from automated captures stay separate from
requested settings. Unknown observations stay unknown.

If the runtime rejects a setting, preserve its diagnostic and report the role,
setting and reason. Retry the same selection if access returns. To change
settings, account for surviving workers, cancel the old run and link it in
the new assignment with the reason for replacement. Resolve the replacement
choices with `roles coordinator` and pass any original caller
overrides to `start ASSIGNMENT --overrides FILE`. Obtain the scope decision if the old run reached its
repair limit. A replacement can reuse a suitable commit with fresh evidence.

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

During verification, this command supplies a focused brief and continues a
usable Verifier conversation.

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" dispatch \
  --brief /path/to/review.md
```

`dispatch` sends the selected role's checked snapshot text, checkout and
run pointers, and the task to Claude. If you omit `--role`, building selects
Builder and verifying selects Verifier. Both continue the role's latest
usable conversation within the same run. After a definitive pre-start refusal
because the saved conversation is missing, dispatch preserves the failed
capture and starts a fresh conversation. After an interruption or uncertain
return, inspect the capture and account for the worker before proceeding.
An unregistered Builder dispatch requires recovery of its exact return or an
explicit fresh Builder after the worker has stopped. The checkout prevents
overlapping dispatched Builders, including when a launcher exits while its
worker still holds the lock. An outstanding Verifier invocation prevents
completion on an earlier verdict. Use `dispatch --role builder` or
`dispatch --role verifier` to explicitly start a fresh conversation with
the saved settings. If required checks
are outstanding, retry integration first or name an explicit role for
investigation. By default, workers
receive the Coordinator's saved assignment in full. Each worker follows the
shared requirements and the procedures assigned to its role, so a mandatory
Verifier release check reaches the Verifier and a Builder-only trace-analysis
skill applies only to the Builder.

Use `--brief FILE` for a focused task. Every worker gets the saved original
agreement and current execution brief paths. Builders also receive the current
assignment text and a pointer to the last Verifier findings if available.
For the first Verifier review, use `--brief FILE` with the
[Coordinator role's initial brief](../roles/coordinator.md). The Verifier
opens the supplied `review.diff` after deriving its scenarios. The run retains
its assignment and attempt.

For a background delivery, check the saved Verifier and proposed material
against the displayed scope and the user's explicit go in the saved assignment.
A Claude Code approval covers only the disclosed batch, recipient, review
material and necessary rechecks. A repair within that scope uses the recorded
approval. Return to the original conversation for a decision before sending
to a new recipient or including additional material, such as a private
production export. If the host denies an otherwise approved dispatch, report
the denial and preserve the affected verification step.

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
before return registration. A Verifier capture retains its launch context. Read ignored evidence by its
recorded path because searches can skip those files. The Verifier can use
available tools for independent diagnostics while preserving the candidate,
acceptance criteria, run state and evidence. Only the Coordinator writes run
state, integrates implementation changes and captures authoritative checks.
Missing mandatory evidence blocks a pass. Dispatch grants no authority to
publish or deploy.

Each Builder and Verifier dispatch has its own `capture_directory` under
`.agent/runs/<run-id>/artifacts/claude-<dispatch-id>/`, even when the Claude
conversation ID is reused. Observer captures use the session ID.
Dispatch writes raw stdout and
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

Dispatch records the finished invocation and validates its single final
return under the checkout lock. Failed, mismatched and stale outcomes stay
inspectable against the original run. If the capture finished but registration
was interrupted, recover it with `report ROLE FILE --session-id ID` using
the producer's runtime identity and the exact final report bytes from the saved
stream. The Builder return ID and the Verifier report's `review_id` identify
their respective dispatches. The helper
checks those bytes against that invocation and deduplicates the return.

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
| `run_started`, `run_checkpoint`, `run_completed` | Saved `phase`, `created_at`, `framework_revision`, `blocker_count` for observed integrity discrepancies and unfinished checks, and the Coordinator chat ID when available. Saved delivery operations emit `run_checkpoint`. Ordinary resume has no callback. |
| `worker_dispatched` | `dispatch_id`, `worker_session_id`, `worker_role`, `runtime` (`claude-code`) and any observed Coordinator chat and turn IDs. The local dispatch record already exists. |
| `worker_outcome` | The same worker identity, `started_at`, `duration_ms`, process `exit_status` (null if unavailable), `interrupted` when observed, and the stream metadata below. The local outcome has been saved. |

Building and verifying phases supply the default Builder and Verifier roles. The `--role` option selects the role and its trace label. The optional `model` comes from session initialisation, or the first observed assistant model if initialisation omits it. The `models` array identifies the model reported by each observed response and includes timing, block types and input usage where available. The `tools` array carries an observation ID, a built-in tool name (or `Tool call`), and an outcome of `returned`, `error` or `result_unobserved`. A tool's optional `model_response_id` matches the corresponding entry in `models`. Model identity stays unknown when the runtime omits it, even with a saved model selection.

`dispatch` obtains `coordinator_chat_id` from the current unambiguous Codex
thread at dispatch, including after resumption in a different chat. It adds
`coordinator_turn_id` when the active thread's rollout identifies a turn.
This applies to Desktop, CLI and Work Mode threads. When no thread is
available, the dispatch still carries its run and worker identities.
The worker retains its own Claude session ID across continued invocations. Inherited native identity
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
LangSmith link. Delivery updates add spans showing phase and the count of observed discrepancies and unfinished checks. Completion
and cancellation end the trace. The root trace includes a **Claude worker
trace** link for each published dispatch to the same destination. Workers
still have their own traces and Threads entries. Factory-created thread previews
show the run name, worker role and assignment attempt. The output preview shows
the run phase or worker outcome.

The run trace sends identifiers, phase, timing and the observed discrepancy count. The CLI
receipt lives in `langsmith-run.json` inside the ignored run directory.
`run.json` remains authoritative. A failed upload leaves the local run
usable, and the next saved delivery operation retries the sync.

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
initialisation. Each Builder and Verifier invocation gets its own trace and child span.
Both spans use the Claude conversation ID as their LangSmith `thread_id`, so
reviews in the same conversation appear together in **Threads**.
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
candidates, real interruption, timeouts with descendant cleanup, repair bounds and
non-destructive recovery. No model is simulated as a live review.

## Boundaries

The Coordinator invokes all state-changing helper commands.
Builders and reviewers write isolated reports. The Verifier can diagnose with
available tools while preserving the candidate and shared evidence. The Verifier can flag gaps in the configured evidence to the Coordinator. Completion requires captured evidence. A checkout-wide lock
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

## Use project-local Observer feedback

Use a Factory checkout containing the feedback CLI. The project can be any
local Git repository, including one without a Factory attachment.
```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" feedback enable
python3 "$FACTORY/neumann-factory" --project "$PROJECT" feedback chat explorer
python3 "$FACTORY/neumann-factory" --project "$PROJECT" feedback inspect
python3 "$FACTORY/neumann-factory" --project "$PROJECT" feedback show OBS-12
python3 "$FACTORY/neumann-factory" --project "$PROJECT" feedback disable
```

Start a new terminal session with feedback chat ROLE for any Factory role.
It reads the selected revision's role instructions and resolves runtime, model
and effort. Pass --overrides FILE for caller overrides. If Codex asks you to
trust the hooks, review them with /hooks and reopen the session after trusting
them. The project keeps its existing Factory pin.

Codex shows a notice at prompt submission. Claude Code shows it after the
ordinary response, in the same turn, once the native transcript confirms a
typed human prompt. The notice leaves the original request in place. Start a decision
with the exact command and ID, such as “Go OBS-12. Which customers were in the
export?” The Designer can answer the question in the same exchange. The notice
uses the Factory's own Verifier settings. With Claude Code selected, it says
that go also approves sending the Factory change’s specs, relevant source,
diff and check evidence to Anthropic via Claude Code for review and necessary
rechecks. The handoff includes that approval and project-neutral Factory scope.
The customer question and its evidence stay in the original project.

Defer and dismiss leave delivery unsent. Use `--inspect-only` to keep proposals
ready for explicit retrieval. Use `feedback inspect ID` for status, evidence
references and follow-up, then `feedback show ID` to display the exact scope
including the current review disclosure. Reply in an eligible chat. A changed
review supersedes the old suggestion ID and needs a go on the revised notice.
If launch is confirmed unavailable, `feedback handoff ID` gives the manual
opening and settings, or the revised notice if the review has changed.
Native startup and an owning Coordinator receipt are separate states.
Reconcile an uncertain attempt before any manual transfer.

The inbox lives in neumann-factory/.agent/runs/feedback/ under the project's Git
common directory. It stores event metadata, native turn references, findings
and decisions. Linked worktrees share it. Separate clones have separate inboxes.
The runtime keeps its transcripts. A review sends bounded selected exchanges to
the configured Observer model in a fresh session. The runtime controls tools,
permissions and sandbox policy. Expired selected evidence or host format changes
can limit findings. Feedback opt-in is independent of
tracing. Disable stops new collection and notices. Past records remain available.
The separate Factory handoff receipt carries approved project-neutral scope.

Ten distinct interactions, a graceful session end or a recorded delivery outcome
can trigger a review. The Coordinator records an explicit stall with
`feedback outcome stall`. A normal cancel can contribute its saved cancellation.
[Automated landing](#automated-delivery) records enabled Factory landings and
approved handoffs before cleanup. For a manual landing, use
`feedback outcome landing --run RUN_ID` while the verified run is available.
Pass `--target refs/heads/BRANCH` for another local target. An approved Factory
handoff uses local main and passes `--handoff HANDOFF`.

For a rebased manual landing pass `--evidence FILE`, a JSON receipt relative
to the run's artifacts directory. Give it target (full branch ref), verified
(original run candidate), expected_tip (before update), checked (combined clean
candidate), integrated (commit on the target), and captures (relative paths to
the configured checks' result.json files). Use replayed to identify the rebased
commit before a separate archival commit. Each check record identifies its
original argv, cwd, timeout_seconds, start and finish, passing exit status, and
clean checked commit before and after. Keep stdout and stderr beside each result.
A landing supervisor's attempt.json, when available, can supply this evidence
with its saved target update and captured check directory. Retain all records
with the run. Completion alone does not establish landing. After cleanup the inbox
retains the observed outcome. Follow-up uses the Factory revision actually
in use, and can conclude improvement, recurrence or insufficient evidence.

### Verified terminal boundaries

Disposable interactive probes with Codex CLI 0.179.0-alpha.5.1 and Claude Code
2.1.332 showed a harmless user-visible systemMessage. Codex displayed the
message during submit. Claude Code displayed it at Stop, after the response.
Both original prompts continued through loopback model fixtures, with the
notices absent from model requests. The next submit could read the previous
prompt and adjacent reply in the native transcript. Graceful exits produced
session-end hooks. For Claude Code, a confirmed decision can also settle on
session end if the Stop hook was missed. The review disclosure, revised
notice IDs, mixed replies and separate local landing are exercised with
disposable projects and hook fixtures. Desktop, Work Mode
and remote role registration and presentation are unverified. Existing
proposals remain inspectable locally.
