# Neumann Factory operating guide

This guide covers setup, each command, what the Factory does with it and how to
recover. The [roles](../roles/) say who decides what, and the
[workflow](../workflows/change.md) gives the steps of a delivery.

Project requirements, decisions and lessons stay in the project's own documents, and
`.agent/project.json` only names them. The records of runs live in each checkout's
ignored `.agent/runs/`.

You need Python 3.10+, Git, macOS or Linux (POSIX file locks and process groups) and
an installed agent runtime for fresh workers. The helper, the Python code behind the
commands, uses only the standard library. Changes to the Factory itself also need
[OpenSpec](OPENSPEC.md).

## Choose a project

Set `FACTORY` to the absolute path of the Factory checkout. The command loads its code
from that checkout and checks it against the selected Factory revision. Run commands
anywhere inside the target project's Git worktree, which can be a linked one.

To target another checkout or run from outside Git, set `PROJECT` to the checkout root
and put `--project "$PROJECT"` before the command:

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" roles explorer
```

`--project` refuses a subdirectory or a missing worktree before any project file is created.
Relative paths of assignment and brief files start in the directory where you run the
command.

## Explore an existing project

Open [Explorer](../roles/explorer.md) for orientation, a focused question or a return
to an earlier discussion. Resolve its settings from the project's worktree before you
open a fresh chat:

```sh
python3 "$FACTORY/neumann-factory" roles explorer
```

This lookup changes nothing. It uses the attached project's pin or, without an
attachment, the Factory's committed HEAD, unless you
[follow the latest version](#follow-the-latest-local-factory-main). Choose a revision
that supports Explorer, and keep the helper, role and skills at the returned
`framework_revision`.

Apply `role_settings.explorer` with the host's controls, or pass `argv` to the selected
runtime. Start in the project, with your own path, revision and settings in the opening:

> Use roles/explorer.md from Neumann Factory at [Factory path], revision
> [framework_revision]. I'm using Codex with gpt-6.2-sol at high effort.
> Walk me through one invoice export. Where do filtering and pagination
> happen and which parts would a new export format affect?

Redirect the walkthrough at any point or ask for the answer directly. On return, share
any earlier context you want rechecked. Explorer keeps no record. To save a view, name
the artefact and its destination, for example “Save just the export sequence in
`docs/export.md`.”

Explorer needs no attachment or run, and the host controls its tool access. Take a
proposed change to the Designer and an accepted one to the Coordinator.

## Review modules and interfaces

Open [Architect](../roles/architect.md) directly in the project. Resolve its
[settings](#choose-role-settings-before-launch) from the project's worktree:

```sh
python3 "$FACTORY/neumann-factory" roles architect
```

If the project pins a revision without Architect,
[follow the latest version](#follow-the-latest-local-factory-main). That works once the
Factory's local `main` includes the role, and leaves the pin as it is.

Apply `role_settings.architect` in the host or pass `argv` to the selected runtime. Use
the returned `framework_revision` for the role and both its skills. The host controls
tool access. Architect needs no attachment or run.

> Use roles/architect.md from Neumann Factory at [Factory path], revision
> [framework_revision]. I'm using Codex with gpt-6.2-sol at high effort.
> We keep changing the invoice filters. Which interface makes that hard?

A broad review recommends where to start. To go deeper, pick a finding or ask a focused
question, such as “How could Export use the same filters as the table without knowing
about pagination?” Architect can also recommend keeping the design. Its review changes
no files. Take an open recommendation to the Designer, or a settled refactoring to
[background delivery](#keep-the-conversation-open-during-delivery).

## Keep the conversation open during delivery

Add this request to your Architect or Designer opening, or give it in an existing
conversation:

> Stay in this role. Group related decisions and show me one line per ready
> batch. Wait for my “go” on each recap, then ask a background Coordinator to
> get that batch built, verified and landed on local `main`. Only interrupt for
> decisions. Show the full picture when I ask.

The [workflow](../workflows/change.md#deliver-batches-in-the-background) has the rules
for the agents. For example, imagine a project that still has a `roles --run` option:

| You say | What happens |
| --- | --- |
| “Could we remove `--run` from `roles`? How would we get the saved settings?” | Architect compares options. Nothing is ready to deliver. |
| “Use `resume` for the saved settings and revision. Let's discuss the repair budget next.” | **Lookup** · Remove `roles --run`, return saved settings and revision from `resume`, and keep history file-based. Say “go” to deliver to local `main`. Go also approves sending this change’s specs, relevant source, diff and check evidence to Anthropic via Claude Code for review and necessary rechecks. |
| “Go. Why do we need a per-assignment limit?” | Architect sends the batch once and answers the question in the same turn. |
| “Could we also rename a field in the output?” | If agreed and safe to land separately, it goes into a later batch. |
| “An existing client depends on that flag. Hold the lookup change.” | Architect asks for a hold at once, then checks the Coordinator's answer and the target's history. |

A line for a batch that Codex reviews names just the reviewer: “Codex reviews. Say ‘go’
to deliver.” With several batches open, name the one you mean. “Go Export. What if the
CSV spans two pages?” starts only Export.

The host governs whether chats can be created, their permissions and return messages,
and whether delivery continues after a chat is closed. If it cannot start a background
Coordinator, use the opening and settings you are given in a fresh chat: in the existing
feature worktree after a design, or in the project after an architecture review. First
make sure that no Coordinator has started already.

Expect a short receipt, then outcomes in the conversation. Ask for a batch's status at
any time. It comes from the Coordinator's session, the worktrees, the
[run records](#resume-a-run) and the target's Git history. A completed run can still
await landing.

## Start with an idea or an accepted spec

Bring a vague idea to a [Designer](../roles/designer.md) chat. The Designer explores it
with you, drafts the change in a feature worktree and records your acceptance there.
OpenSpec is optional for consumer projects.

For delivery, ask the Designer to open a fresh Coordinator chat in that worktree, or
paste the opening you are given into a new chat there. If the host attaches worktrees
separately, attach the existing checkout before anyone issues project commands. The
Designer stops editing at the handoff, and you can close the design chat.

With an actionable accepted spec or a self-contained accepted assignment, open a
Coordinator chat directly. Give it the outcome, any requirements with their paths and
accepted revision, and the feature worktree if you have one.

### Choose role settings before launch

Each role has a runtime, a concrete model ID and a reasoning effort. The selected
Factory revision ships these defaults: Codex `gpt-6.2-sol` at `high` for Explorer,
Architect, Designer, Coordinator, Builder and Observer, and Claude Code
`claude-opus-5-5` at `high` for Verifier.

`roles [ROLE] [--overrides FILE]` always resolves fresh settings. Without a role it
shows the four delivery roles: Designer, Coordinator, Builder and Verifier. With one it
adds that role's launch arguments. Explorer and Architect have their own settings, which
only `roles explorer` and `roles architect` show. A saved run holds the four delivery
roles, and [`resume`](#resume-a-run) returns its choices.

Each field comes from the first layer that has it, and `sources` names that layer:

1. `caller`, the file you pass with `--overrides`.
2. `project`, the optional `roles` object in `.agent/project.json`.
3. `user`, your own defaults for all Factory clones in
   `~/.config/neumann-factory/role-defaults.json`.
4. `shipped`, the defaults above.

All of them use this format. Name only the roles you want to change:

```json
{"roles":{"builder":{"runtime":"codex","model":"gpt-6-luna"}}}
```

- A project or user entry must name a runtime. A caller can set just a model or an
  effort, for example `{"roles":{"builder":{"effort":"medium"}}}`.
- Fields are inherited only from entries for the selected runtime. A caller who switches
  the runtime gives a concrete model ID, and an effort if the new runtime can inherit
  none.
- Fresh lookups and new runs read the user file. Without it, the other layers apply. If
  it is unreadable or invalid, the launch stops and names it. Changing it leaves saved
  runs as they are.
- An earlier Git setting for a file of defaults is ignored. Move its contents here.

Resolve a Designer, or a Coordinator for a new run, from the project's worktree before the
chat opens:

```sh
python3 "$FACTORY/neumann-factory" roles designer
python3 "$FACTORY/neumann-factory" roles coordinator --overrides "$OVERRIDES" > "$SELECTION"
```

Before you open a new Coordinator chat for an existing run, run [`resume`](#resume-a-run) in
its worktree instead. Use the saved `role_settings.coordinator` and `framework_revision` that
it returns, because `roles` resolves today's defaults. `resume` returns no `argv`.

Put the runtime, model and effort in the role's opening and apply them with the host's
controls. For a Codex peer chat, pass the model ID as `model` and the effort as
`thinking`. Where a person selects the runtime or settings, give them the choices and
the opening before the chat starts.

`OVERRIDES` is the absolute path of the caller's file. Keep that file until the
Coordinator has run `start ASSIGNMENT --overrides "$OVERRIDES"`, and pass the original,
not the output of the lookup. `start` resolves the defaults and the Factory revision
itself and saves them with their sources, so they can differ from an earlier lookup.

#### Follow the latest local Factory main

To use the newest commit on this Factory's local `main` for fresh lookups and new runs,
set this in a Factory checkout whose helper supports it:

```sh
git -C "$FACTORY" config --local neumannFactory.versionPolicy latest
```

It applies to every project that uses this Factory repository, including its linked
worktrees. It reads only local Git objects from `refs/heads/main`. The project's pin
stays for rollback. Load the role and skills at the returned `framework_revision`.

Remove the setting to go back to the project's pin, or to the committed Factory HEAD for
a project without an attachment:

```sh
git -C "$FACTORY" config --local --unset neumannFactory.versionPolicy
```

If the helper reports that its bytes differ from the selected revision, use
[a worktree at that revision](#continue-a-run-with-a-newer-factory). If a project still
pins an older helper after an update, use a worktree at its `framework_ref`. This also
holds for the Factory's own attachment when you use it to maintain the Factory.

#### Automated Coordinator launch

An automated caller owns the launch and its permissions. The lookup also works in an
unattached project, but attach a new project before delivery starts. Put the role and the
bounded task in `OPENING`. If the launch used overrides, include
`--overrides "$OVERRIDES"` in the instructions for `start`. The Factory revision can
advance between lookup and `start`, so use a helper that matches the one selected at
`start`. The run then keeps its settings and revision, even if you remove the file or
change defaults.

This example is for a new run. For an existing one, launch with
[the settings from `resume`](#choose-role-settings-before-launch). The example reads the
runtime and `argv` from the lookup, sends the opening on standard input and keeps the
runtime's native session stream. Tool access and permissions stay with
[the runtime](#worker-sessions-in-the-installed-runtime).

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

The bundled evaluation driver applies the settings to its isolated Codex launch and
passes the same overrides file to the Coordinator. Its sandbox needs Codex for the
delivery roles. See the
[evaluation guide](../evaluation/README.md#compare-solvers-on-an-individual-case).

#### Already-open Coordinator

You can [start or resume a run](../workflows/change.md#deliver-an-accepted-change) in
your current chat without a prior lookup. Use the current defaults, or pass your choices
with `start ASSIGNMENT --overrides "$OVERRIDES"`.

`start` saves the chat's native identity in `run.json`, apart from the launch choices,
which stay as they are. `CODEX_SESSION_ID` identifies the root Codex session,
`CODEX_THREAD_ID` the active thread and `CLAUDE_CODE_SESSION_ID` a Claude Code session.
Missing or ambiguous identity stays unknown, and so do an unavailable model and effort.
An evaluation that compares models still needs its own observation of the requested model
and effort.

### Load skills for a role or task

Each role names the skills it reads at the start, so an opening need not list them. The
Observer starts without one. A fresh agent that you open directly reads its role under
`roles/` at the selected Factory revision. A dispatched agent, and one that returns to a
run in a fresh session, uses the run's pinned copy.

The Factory installs each skill once under `skills/`, outside the folders that runtimes
search. The lock and licence of upstream skills are beside them. Read a skill and the
companion files it names at the role's revision, from a clean Factory checkout or with:

```sh
git -C "$FACTORY" show "$FRAMEWORK_REV:skills/<skill>/SKILL.md"
```

You can use
[architectural-investigation](../skills/architectural-investigation/SKILL.md) on its
own, with a repository and a factual question, for findings without a walkthrough.

## Attach a project

In the target worktree, create `.agent/project.json` with the documents that govern the
project and the checks that verify a change. Start from
[the template](../templates/project.json) or this example:

```json
{
  "documents": ["docs/requirements.md", "docs/architecture.md"],
  "checks": [
    {"id": "unit", "argv": ["python3", "-m", "unittest", "discover"]},
    {"id": "lint", "argv": ["make", "lint"], "cwd": "src", "timeout_seconds": 60}
  ]
}
```

- `documents` is a flat list of at least one existing file, relative to the project root
  and outside `.agent/` and `.git/`. The Factory adds a root `AGENTS.md` itself if there
  is one, and saves each path once. Name every other file.
- `checks` has at least one entry, each with a unique `id` and a nonempty `argv` array. A
  check runs at the project root with a timeout of 300 seconds, unless you set a
  project-relative `cwd` or a positive, finite `timeout_seconds`. Results record the
  effective settings, and defaults stay out of the file.
- `roles` is optional and holds the project's
  [role settings](#choose-role-settings-before-launch).

Then run this anywhere in the target worktree:

```sh
python3 "$FACTORY/neumann-factory" init
```

`init` fills a missing `project_id` from the name of the main worktree's directory, so
linked worktrees share it. It fills a missing `framework_ref` with the full commit of the
Factory's HEAD, or of its local `main` if you
[follow the latest version](#follow-the-latest-local-factory-main). You can supply a
stable ID and a full commit yourself. Repeating `init` keeps both, even after the Factory
advances.

It also adds the exact `/.agent/runs/` rule to `.gitignore` once and keeps the other
entries. If Git hides the configuration or already tracks run files, resolve that and run
`init` again. Review the changes to `.gitignore` and `.agent/project.json` and commit them
separately from other work.

## Create a feature worktree

Use the project's usual worktree location, and
[record the details](../workflows/change.md#deliver-an-accepted-change) of the worktree.
This prints the committed tip of the target branch, where `TARGET_REF` is the full local
ref, such as `refs/heads/main`:

```sh
git -C "$PRIMARY" rev-parse --verify "$TARGET_REF^{commit}"
```

The Factory's default location is `.worktrees/<slug>/` in the primary checkout. To set it
up, add the exact line `/.worktrees/` to the primary checkout's `.gitignore`, keep its
other entries and commit that separately. In the example, `PRIMARY` is the absolute root
of the primary checkout, `BASE_COMMIT` the full recorded commit ID and `CHANGE_SLUG` a
single lowercase slug of letters, digits and hyphens.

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

If that location is unavailable, choose an unused absolute path outside the primary
checkout. That is so when the project's tools cannot exclude it or the ignore rule is not
committed yet. On direct entry, use this fallback if the default still needs its setup:

```sh
git -C "$PRIMARY" worktree add -b "codex/$CHANGE_SLUG" "$WORKTREE_PATH" "$BASE_COMMIT"
```

## Merge accepted specs on request

The [Designer](../roles/designer.md) lands specs ahead of delivery if you ask for it. For
Neumann Factory's `main`, follow
[the landing procedure](#land-and-clean-up-your-feature) with this preparation:

```sh
python3 tools/land.py prepare --project "$PROJECT" --feature-branch "$FEATURE_BRANCH" \
  --specs "$CHANGE"
```

The candidate is one commit on the tip of `main`. It changes only
`openspec/changes/$CHANGE/`, which gets exactly what the tip of the feature branch
has there, without files that the branch deleted. The branch can hold other work,
merge commits and an active run. Other agreed files land with the delivery.

Before you name the candidate to `land`, compare that folder with the accepted revision
and confirm that it holds only the agreed specs. This must print nothing:

```sh
git diff "$ACCEPTED_COMMIT" "$CANDIDATE" -- "openspec/changes/$CHANGE"
```

If `main` already has that exact folder, the script says so and lands nothing.

## Run independent changes in parallel

Give each accepted change its own Coordinator, unique slug and
[feature worktree](#create-a-feature-worktree). Choose a base that contains the project's
attachment. Set `PROJECT` to the feature worktree. Each worktree has its own ignored
`.agent/runs/` with separate assignments and evidence.

To deliver the Factory itself, point `FACTORY` to a separate stable checkout of Neumann
Factory.

### Preflight for a new project

Before the first parallel run in a project, try the setup once in a disposable detached
worktree at the current target tip.

- [ ] **Placement.** Confirm that Git and the project's tools ignore the default
  `.worktrees/` directory, or choose an external path.
- [ ] **Checks.** Set up dependencies from scratch and run the exact required
  checks for a combined candidate.
- [ ] **Landing and cleanup.** Confirm that the project's own way to land has what
  [a safe update](#update-a-shared-branch-in-another-project) needs when two
  Coordinators land at once. Copy a sample run record to the evidence archive,
  compare it with the original, then remove the disposable worktree with plain
  `git worktree remove`.

### Land and clean up your feature

Every landing on Neumann Factory's `main` [uses `tools/land.py`](../AGENTS.md):

| What lands | Option for `prepare` | Checks | After landing |
| --- | --- | --- | --- |
| A completed run | `--run "$RUN"` | All configured checks | The runs are archived. The worktree and branch go. |
| The specs of one change | [`--specs "$CHANGE"`](#merge-accepted-specs-on-request) | All configured checks | The worktree and branch stay. |
| Edits to only the root `README.md` | `--readme` | Its diff and local links | The worktree and branch go. |

**1. Prepare.** Start in the primary checkout, clean and on `main`, with the
[contributor dependencies](OPENSPEC.md) installed. `--readme` needs none. Commit the
work in a dedicated worktree and keep unrelated files and dependency output out of
it. For Python checks, set `PYTHONDONTWRITEBYTECODE=1` before integration to avoid
leaving ignored caches.

```sh
python3 tools/land.py prepare --project "$PROJECT" --feature-branch "$FEATURE_BRANCH" \
  --run "$RUN"
```

The script records the tip of `main`, makes the candidate on it in a detached
worktree and leaves the feature branch alone. Keep the printed `attempt.json` path as
`ATTEMPT` and the full candidate commit as `CANDIDATE`.

- **A run.** Wait until the full change passes verification and all workers stop. The
  script judges the saved evidence with the same rules as `complete`, also from another
  Factory version that saves [the same record format](#continue-a-run-with-a-newer-factory).
  Every other run in the checkout must have ended. It archives the OpenSpec changes
  whose proposals the agreement cites by project-relative path, and lists the commits
  on `main` that the Verifier did not see.
- **README edits.** Every commit must edit only the existing root README, so a second
  file that was changed and restored is refused too. So is a checkout that holds runs.
  The link check compares links, images and reference definitions with tracked files and
  Markdown headings. It ignores code examples, uses no network and does not recognise HTML
  links. In an unclosed code fence or HTML it checks Markdown links, even in backticks, but
  counts no heading or reference definition.

**2. Check the candidate.** For a run, the Coordinator
[compares the combined result](../roles/coordinator.md#check-what-you-land). For specs or
the README, read the diff from `main`.

**3. Land** the commit you checked. The script refuses any other:

```sh
python3 tools/land.py land "$ATTEMPT" --candidate "$CANDIDATE"
```

It runs the checks, then fast-forwards `main` under the shared branch lock if the tip has
not moved. The new history has no merge commits. The script then bundles original commits
that the landed history lacks, confirms the archive and removes the clean worktrees and
the unused branch. The commands, output and results are beside `attempt.json`, and after
cleanup under `~/.local/share/neumann-factory/archive/$PROJECT_ID/`. That is
`.agent/runs/$RUN/artifacts/` for a run and `landings/` for the others. With
[the Observer](#review-finished-runs-with-the-observer) on, `land` then waits for a review
of each run that landed.

#### When a landing stops

[Keep what the attempt used](../roles/coordinator.md#check-what-you-land). Until the
script prints `Landed`, `main` is normally unchanged. If the script was killed, look at
`main`.

- **The rebase conflicts.** Inspect the saved output. The Coordinator can finish the
  rebase in the detached worktree
  [in one case](../roles/coordinator.md#leave-project-changes-to-the-builder). Then run
  `python3 tools/land.py finish-prepare "$ATTEMPT"`. The same command continues after a
  failed OpenSpec archive.
- **A merge commit is refused.** Replaying its commits can lose what the merge changed.
  Make a linear branch with the same files in another worktree, such as one commit on
  the tip of `main`, and deliver it in a new run. README edits need no run.
- **`main` changed the folder of specs.** Bring that edit into the feature branch and
  prepare again after [the user's acceptance](../roles/designer.md). Rebase the branch
  instead of merging, because the later delivery refuses a merge commit. An edit that
  `main` already undid does not count.
- **The target moved.** Prepare again, check the new candidate and name it to `land`.
- **A check failed.** Fix the cause on the feature branch, for a run through a Builder in
  another run. If only the environment was at fault, repeat `land`.
- **Another command, Builder or landing is running.** Wait for it. A check or worker can
  outlive a killed script. The lock file holds its process group: `.builder.lock` in
  `.agent/runs/`, or `openspec/changes/$CHANGE.lock` under `neumann-factory/` in the Git
  common directory.
- **The target lock is held.** Its folder is
  `neumann-factory/refs/heads/main.lock` in the Git common directory. Read its `owner`
  file and wait for that landing. A killed script leaves the folder behind. Confirm that
  its process and any Git command it started have stopped, and that `main` and the primary
  checkout hold no half-finished update. Then remove the `owner` file and the empty folder
  with `rmdir`.
- **Preparation was interrupted.** Prepare again. Cleanup may later name or leave the
  abandoned detached worktree. Look at it, then remove it with `git worktree remove`, with
  `--force` if it holds only what the script made. Delete a leftover empty folder by hand.
- **Evidence, a run, the attempt record or the feature checkout changed.** Restore the
  files, or find out who added the work. Added work needs its own verification in a run
  before you prepare again. New README edits only need the new preparation.
- **`land` was interrupted.** If `main` contains the candidate, run `cleanup`. If not,
  repeat `land`.
- **Cleanup is incomplete.** The landing stands. Look at what the message names: ignored
  files, a locked or changed worktree, a branch that moved or is checked out elsewhere, or
  a different copy in the archive. Move your own files away, then retry with
  `python3 tools/land.py cleanup "$ATTEMPT"`. If the feature worktree is gone, use the
  archived `attempt.json`. If only the branch is left, report it with the reason.
- **Another version of the script prepared the attempt.** Before the landing, prepare again.
  After it, run `cleanup` from a Factory checkout at the version that prepared it.

#### Update a shared branch in another project

Other projects use their own way to land, within
[the limits in the workflow](../workflows/change.md#deliver-an-accepted-change). A safe
update checks the exact commit that will land, on top of a recorded target tip. It takes a
lock that all updaters share, confirms that the target is still at that tip and advances it
without force. If the target moved, rebuild and check again. Before you remove a worktree or
branch, confirm that the target contains the landing, copy the run records and any original
commits that the landed history lacks, and compare the copy.

## Run a bounded change

The [workflow](../workflows/change.md#deliver-an-accepted-change) gives the order of these
commands. They are `init`, `roles`, `start`, `dispatch`, `integrate`, `repair`, `amend`,
`cancel`, `resume` and `complete`. Delivery commands act on the checkout's sole active run,
and refuse an ambiguous choice or an incomplete record.

**Start.** `start` takes a nonempty assignment file and saves it in the run, where its
integrity is checked throughout delivery. The run begins in building, with a starting
commit for history and no pinned candidate. To keep the run ID:

```sh
cd "$PROJECT"
START=$(python3 "$FACTORY/neumann-factory" start /path/to/assignment.md --overrides "$OVERRIDES")
printf '%s\n' "$START"
RUN=$(printf '%s\n' "$START" | python3 -c 'import json, sys; print(json.load(sys.stdin)["run_id"])')
```

**Integrate.** `integrate` adopts committed changes to the project's guides and
configuration and runs the checks as they are now defined. It shows each configuration
change to the Verifier and at completion.

If no Builder report was registered since the previous integration, or since the start, it
still goes ahead and notes the two commits. The results of `integrate`, `resume` and
`complete` show the note under `unreported_changes` for the rest of the run, and so does the
handoff. The Factory cannot tell who typed a change. If a Builder reported before that
integration, edits by others are not listed.

Repeating `integrate` on the same candidate runs only the checks that failed, are missing or
whose saved output was altered. The integration keeps its number, and valid passes stay.

**What counts.** Each `integrate` that pins a candidate gets the next number, and every
check and worker invocation saves the number in force when it started. The Factory works out
what counts each time and never saves the answer. While the run is building, nothing counts.

- A check counts if it belongs to the pinned integration, is the latest execution of that
  check, passed with a sound capture, has intact output and `integrate` never found that
  output altered.
- A review counts if it is the run's latest Verifier invocation, belongs to the pinned
  integration and covers the latest check executions, and `integrate` found no altered output
  since it started. An earlier pass stops counting as soon as a newer review is reserved. A
  lost or failed newer review does not bring it back.

**Check records.** Each check writes under `checks/check-<execution-id>/`. Its record holds
the integration number, command, checkout before and after, output paths and hashes. Ignored
test output is allowed, but unignored output keeps a check from counting. If the ignore rules
need a fix, use `repair` and give the edit to the Builder. Then review, commit and integrate
again.

**Altered output.** If `integrate` finds altered output of a current result on the pinned
candidate, it adds the execution's ID and what it found to `alterations` in `run.json` before
any check starts. The record of the execution stays as it was. The result and the review of
it stop counting for good, even if the retry stops early and you restore the file, and later
changes to its files do not matter. `integrate` runs that check again. If another current
output is altered while a check runs, the running check does not count, even after you restore
the file. No further check starts until you restore the file or run `integrate` again.

**Complete.** `complete` checks the candidate, inputs, required results, their output hashes
and the Verifier's verdict. It also checks the registered report at its original path, with its
hash and evidence. It shows the Verifier's requested and observed model, any amendments,
configuration changes and changes without a Builder report.

**A damaged run.** Each save writes a hash of the record's whole content into `run.json`, and
commands refuse a record that was edited outside the Factory. As with every other hashed file,
this does not protect against someone who also computes a matching hash. To get past a damaged
unfinished run, restore the file, or set its `phase` to `cancelled` in `run.json` and start
again. Landing reads every run in the checkout, so move the folder of a run that you cancelled
this way out of `.agent/runs/` before you land.

## Pause, resume and repair

### Continue a run with a newer Factory

Any committed version of the Factory can continue a run. The run keeps the role instructions
and settings it started with, and its status and handoff list each version that changed it. If
the Factory checkout has uncommitted changes to `neumann-factory` or `neumann_factory/`,
delivery commands refuse and name the files. Commit or restore them. You can still `cancel`.

`start` uses the version that the project selects. If yours differs, use a Factory checkout at
the commit named in the message:

```sh
git -C "$FACTORY" worktree add --detach "$MATCHING_FACTORY" "$FRAMEWORK_REV"
python3 "$MATCHING_FACTORY/neumann-factory" --project "$PROJECT" start /path/to/assignment.md
```

A run whose `run.json` lacks the `run`, `evidence` and `sessions` sections or the integration
number needs the Factory version that created it, also to land it. While it is active, the
current helper refuses it and names that version. A run whose record says that it completed or
was cancelled never blocks another, whatever its format or damage. A run folder whose phase
cannot be read could be the active run, so commands refuse and name it. Other files in
`.agent/runs/` have no effect.

### Resume a run

`resume` rewrites the active run's handoff and leaves `run.json`, the authoritative record,
alone. `handoff.md` is only a generated view of it. The result holds the saved
`framework_revision` and `role_settings`, and shows the observed checkout apart from the pinned
candidate. The handoff explains outstanding checks, input and evidence drift, repairs used and
whether a review counts.

- **No active run, or several.** `resume` says so and never picks one by date. With several,
  inspect each named record and account for its workers.
- **Another command holds the checkout**, such as `integrate` running its checks. `resume`
  shows the last saved state, says that a command is running and writes nothing. Every other
  delivery command, including `resume --takeover`, refuses until it ends.
- **A check has no saved result.** The handoff shows its evidence ID, its process group and
  whether it still runs. If no other command is running, that check was interrupted.
  `resume` itself starts no work and records nothing. The next
  `integrate`, `repair`, `amend`, `dispatch`, `cancel` or `complete` records this once the check
  has stopped, and refuses while it still runs. Stop the process group it names, or wait. A
  timeout or a caught interruption stops a check's process group, but a killed helper can leave
  a check or worker running.
- **Takeover.** `resume --takeover` records the new Coordinator's available identity. The pin,
  settings, evidence and pending invocations stay. A worker that is still running keeps its
  invocation, and its report can still count.
- **A finished run.** Open `handoff.md`, `run.json` and `artifacts/` under `.agent/runs/$RUN/`.
  After cleanup, they are in the archive at
  `~/.local/share/neumann-factory/archive/$PROJECT_ID/.agent/runs/$RUN/`. Those files
  [stay as they are](../roles/coordinator.md#own-one-delivery).

### Amend the agreement

When [the user changes the agreement](../roles/coordinator.md#work-within-the-agreement), write
the change to a file and quote their approval:

```sh
python3 "$FACTORY/neumann-factory" amend /path/to/amendment.md --approval "Yes, drop the CSV export."
```

The original never changes, whether through a restart, takeover, repair or amendment. The run
saves the amendment under `amendments/` with its hash and returns to building. Earlier checks and
reviews stop counting, and no repair is used. Workers read the original with every amendment. The
handoff and `complete` show each amendment with the quoted words. The Factory refuses run changes
from a worker's session. If the project's configuration changed after integration, use `repair`
before you amend.

### Repair or restore a drifted checkout

`repair` starts another attempt of the current assignment. `repair FILE` starts a revised brief
within the agreement, as a new assignment at attempt one. Retrying a check, inspecting a run,
taking over or a refused request uses no repair. Integration and repair write their own history.

After the last allowed repair, the attempt it started can still be integrated, verified and
completed. If [the user allows more](../roles/coordinator.md#work-within-the-agreement), quote
their words. The run then allows ten more, and the history and handoff keep the quote:

```sh
python3 "$FACTORY/neumann-factory" repair --approval "Yes, carry on with this run."
```

**Drift.** A moved candidate and a missing guide or check directory stop integration, a Verifier
review and completion. Altered check output stops a review until you restore it or `integrate`
withdraws that result. After a withdrawal, completion needs a new pass of that check and a new
review. `repair` and Builder dispatch go ahead and list all of these under `known_problems`. An
altered agreement or a changed project identity stops both until
[it is restored](../workflows/change.md#deliver-an-accepted-change). A missing or unsafe
directory never sends a check to the project root.

**Cancel.** `cancel` ends the run. You can add one explanation, for example
`cancel "The user no longer needs this"`. It stays in local history, never enters a trace, and goes
to the Observer if the project turned that on. Without one, the Factory writes a cancellation
message.

## Worker sessions in the installed runtime

`dispatch` launches a Builder or Verifier through the installed Codex or Claude Code CLI, with the
run's saved runtime, model and effort. It sends the pinned role, the agreement and the assignment,
and registers the worker's report. Add a focused task with `--brief FILE`.

**Which role.** By default, building selects the Builder and verifying the Verifier, even with a
failing check. The default continues that role's conversation within the run if it is usable and the
requested settings are the same. After a missing or malformed report, a correction can continue it
too, if the preceding turn is known and reusable. An explicit `--role builder` or `--role verifier`
starts a fresh conversation.

**Other settings for one turn.** Add `--model`, `--effort` or `--runtime`. Another runtime needs all
three. The saved settings stay the default:

```sh
python3 "$FACTORY/neumann-factory" dispatch --model claude-opus-5-6 --effort high
```

If a launch setting fails, use the saved diagnostic and choose other settings for the next dispatch
if needed.

**One worker per dispatch.** If the CLI refuses to continue the conversation, or a continued turn ends
with any other nonzero exit status, the return fails and says that the next `dispatch` starts a fresh
conversation. Run it, and repeat any settings you chose for that turn alone.

**What the Verifier gets.** Its opening gives the names, execution IDs, outcomes and output paths of
the latest required checks. It refers to a local `review.diff`, which covers every commit since the
branch left local `main`, including work from before the run started, up to the candidate.

A worker turn has three steps:

1. **Reserve.** `dispatch` takes the checkout lock, checks the checkout and the worker's inputs, writes
   the whole opening into the turn's folder and saves that this worker starts, with the hash of each
   file of the opening. If the opening cannot be written, no turn is reserved.
2. **Run.** It checks the Claude Code sign-in if needed. Then it starts the CLI with that opening and
   saves its output and outcome in the folder. The worker does not start if the opening changed or a
   report is already there. This step neither reads nor changes the run, and other commands can use the
   checkout meanwhile.
3. **Settle.** It takes the checkout lock again, checks the saved files and accepts the report or records
   why it does not count. If it could not, for example because another command held the lock, a
   [later command](#after-an-interrupted-invocation) does this in the same way.

That lock covers the whole checkout and serialises all changes to a run.

**When a return does not count.** A review does not count if the checkout or its inputs differ from the
reservation when it is settled, and the next Verifier starts a fresh conversation. A review's inputs
include its opening, the assignment and attempt, and the check results. Except for the opening, the
Factory does not look at them in between. A Verifier still runs after such a change made just before it
starts, and that turn is wasted. A change that was undone before the review is settled goes unnoticed. If
the run was cancelled or replaced meanwhile, no run accepts the report.

A Builder changes the checkout itself, so its return is not compared with the checkout or its inputs, and
`integrate` checks the agreement and the inputs before anything counts. A successful Builder turn is still
not accepted if the run was cancelled or replaced, if a repair or an amendment was recorded since the
reservation, or if its opening changed.

**Access.** The runtime's permissions govern tools and files, including the report path. Claude Code
workers start with `--permission-prompts none`. Unattended startup can use project configuration and run
project and user hooks or other integrations without an interactive trust prompt. The Factory does not turn
those off, and a worker still communicates with its model provider. The one exception is
`TRACE_TO_LANGSMITH=false`, which keeps a LangSmith plugin installed for other work from uploading a Claude
Code session. An inherited `CLAUDE_CODE_SAFE_MODE` is kept. Before a dispatch, the Coordinator
[checks trust and consent](../roles/coordinator.md#send-only-what-the-user-approved).

**Sign-in.** Every Claude Code session the Factory opens, including an Observer review, uses a Claude
subscription. The Factory tries the normal sign-in first with `CLAUDE_CODE_OAUTH_TOKEN` removed. When there
is no normal sign-in, set `CLAUDE_CODE_OAUTH_TOKEN` to a subscription token from `claude setup-token`. The
Factory passes it to the session if `claude auth status` reports `oauth_token` with Anthropic as the
provider. That check does not verify the token with Anthropic, so an expired or revoked token can still fail
when the session starts. For either sign-in, the Factory removes `ANTHROPIC_API_KEY`,
`ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL` and the Bedrock, Vertex and Foundry switches from the session's
environment.

**Records.** A worker gets its own session identity and does not inherit the Coordinator's. If one Codex
thread is clearly the dispatching chat, the invocation records it as `coordinator_chat_id`. Each invocation
has an ignored directory `.agent/runs/<run-id>/artifacts/<role>-<invocation-id>/` with the exact `prompt.md`,
raw `stdout.jsonl` and `stderr.log`, lifecycle events, `invocation.json` and the worker's `report.json`. After
a successful, attributable turn the Factory records the path and hash of that report.

The Factory interprets the output once, when the turn ends. Later commands use that record. They refuse it if
a captured file is altered or missing, or if the record does not match its reservation and lifecycle events.
For a Verifier, the Factory compares its own record of the reviewed candidate, inputs and check results.
Configured checks are captured apart from any report.

Requested settings and what the runtime reports are recorded separately, and missing observations stay
unknown. The result, handoff and completion show any difference. It does not disqualify the report.

### After an interrupted invocation

`resume` shows an outstanding invocation as `running`, `finished` or `stopped`. If a worker ended and its
launcher could not record it, the next `dispatch`, `integrate`, `repair`, `amend` or `complete` does. It
validates the original capture and report, then registers the report or records why it does not count. A worker
that stopped without a trustworthy result is recorded as lost, and its files stay.

The Factory checks its own lock to see if a worker still runs.
[A running Builder](../workflows/change.md#deliver-an-accepted-change) blocks initial integration and another
Builder.

## Trace a finished run

A trace shows a completed or cancelled run, its delivery steps and each worker
turn with its model responses and tool calls. Print it as JSON from the run's
directory or from an archived copy that keeps the directory's name:

```sh
python3 "$FACTORY/tools/trace_run.py" "$PROJECT/.agent/runs/$RUN_ID"
```

A trace holds names, times, outcomes and token counts. Prompts, responses, tool
arguments, results and the reasons in the run's history stay out. A run gets no
trace if a saved file that it rests on is altered or missing, such as an assignment,
the output of a current check or a current report. Evidence that the run replaced or
already recorded as altered does not matter.

Codex keeps the steps of its workers in a session log on the computer where they
ran, in a format it does not document. Without a readable log, the trace shows that
turn without steps and says why, and its model or token counts can be missing. A
worker's model is the one that the CLI output names, even if the session log names
another. If the output names none, it is the one that the log names for that turn,
or `unknown` if the log names none or several. Codex marks only some failed tool
calls as failed, so the others appear as `returned`.

To also upload the trace, name an EU LangSmith project and an authenticated
LangSmith CLI profile once in the project's checkout, then add `--langsmith`:

```sh
git -C "$PROJECT" config --local neumannFactory.langsmithEuProject "$TRACING_PROJECT"
git -C "$PROJECT" config --local neumannFactory.langsmithProfile "$EU_PROFILE"
python3 "$FACTORY/tools/trace_run.py" "$PROJECT/.agent/runs/$RUN_ID" --langsmith
```

If the run's own checkout is gone, run the command inside another checkout of the
project. A second upload of a run uses the same trace and span IDs. Delivery
commands neither trace nor read these settings.

## Verify the helper

```sh
cd "$FACTORY"
python3 tools/run_tests.py
```

This runs each test module in its own process, several at a time. Name modules
to run only those, such as `python3 tools/run_tests.py test_run test_repair`.
The tests use temporary local Git repositories with explicit identities and
isolated home directories for role settings.

## Boundaries

The Factory's gate proves that the evidence is consistent. It does not prove that the
requirements are complete, that the Verifier judged well or that its reasoning was
independent. Checks run trusted local commands, and local Coordinators are trusted too.
The helper is no security boundary against malicious commands or edits to its state.

Git does not back up ignored records. If you need to keep a run, copy its folder to a
backup location of your choice once it has stopped, and review it for sensitive output.

## Review finished runs with the Observer

The Observer looks for problems in the Factory itself. When a run lands or is cancelled,
a fresh session reads what happened and can add to the project's list of issues. Each
such run gets one review. A landing of specs or README edits has no run, so it gets none.
The Observer is off until you turn it on for a project:

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" observer on
```

This sends each finished run's agreement, timeline, failed check output and
reports to the provider in the project's [Observer settings](#choose-role-settings-before-launch).
The setting covers every linked worktree of the repository. `observer off` stops
reviews and keeps the issues.

`tools/land.py land` and `cancel` wait for the review, at most five minutes, and print it.
Allow for that in your command's time limit. `cancel` prints it on standard error, after
its own result. A review that fails is reported and changes nothing else, neither the
landing nor its cleanup. There is no automatic retry. Repeat it from the saved brief. The
new review replaces the earlier one:

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" observer review "$RUN"
```

Read the open issues, or one with every run and decision:

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" observer issues
python3 "$FACTORY/neumann-factory" --project "$PROJECT" observer issues OBS-1
```

Tell any agent what you decide, such as “go on OBS-1” or “OBS-2 is not worth it”.
It [records your words](../workflows/change.md#act-on-observer-issues). An
approved issue keeps the suggestion you approved. A dismissed one still collects
runs but is not raised again. A fixed one opens again if the problem returns in a
run whose Factory contains the fix.

The list, briefs and answers are plain files in
`neumann-factory/.agent/observer/` under the project's Git common directory, so
they outlive a feature worktree. Separate clones have separate lists.
