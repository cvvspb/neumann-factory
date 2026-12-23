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
> get that batch built, verified and landed on local `main`. Only interrupt for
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
selected invoice open after save and land on local `main`. Codex reviews. Say
‘go’ to deliver.” “Go Export. What if the CSV spans two pages?” approves Export and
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
interrupt the discussion. Ask for a batch's status at any time. The answer comes
from the Coordinator session, the worktrees, the
[active or archived run records](#resume-a-run) and the target's Git history. A
completed run can still await landing.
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
and the Coordinator takes over delivery in that worktree. You can close the design chat.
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
Coordinator, Builder and Observer, and Claude Code
`claude-opus-5-5` at `high` for Verifier. If you choose one runtime or model for
every role, each role still gets its own session.

Explorer and Architect each have independent settings. For example, pass
`--overrides "$OVERRIDES"` to the [Architect lookup](#review-modules-and-interfaces)
with `{"roles":{"architect":{"effort":"medium"}}}` in that file. This changes
only that launch. Each standalone role requires an explicit lookup with
`roles explorer` or `roles architect`. Coordinator preflight and saved runs hold the four delivery roles.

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
leaves saved runs unchanged. A Coordinator can still choose other settings
for one [dispatch](#worker-sessions-in-the-installed-runtime).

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
byte mismatch, [use a worktree at the selected revision](#continue-a-run-with-a-newer-factory).

Restore project pins for attached projects and committed Factory HEAD for
unattached projects by removing the setting.

```sh
git -C "$FACTORY" config --local --unset neumannFactory.versionPolicy
```

If a project still pins an older helper after the update, use a worktree at
its `framework_ref`. This also applies to the Factory's own project attachment
when you use it to maintain the Factory.
[Create a worktree for the pinned helper](#continue-a-run-with-a-newer-factory).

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
without a walkthrough. Explorer reads existing glossaries directly. It can read
`domain-modeling` when that helps, and edits a glossary or decision only on
request. A diagram request authorises just the diagram.

The Designer starts by reading `grilling`. It consults the project glossary
directly for established terms and reads `domain-modeling` when shaping terms,
clarifying domain relationships or recording an architectural decision. The
Coordinator, Builder, Verifier and Observer start without a base skill.

Any role can read another skill that helps its task. To point one out, give its
path and reason in that worker's task. For example,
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
  user and shipped defaults.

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
see [which Factory can continue a run](#continue-a-run-with-a-newer-factory).

Read [the workflow](../workflows/change.md) and [review decisions](REVIEW.md).
[TODO.md](../TODO.md) lists deferred work and its triggers.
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
explicit request. For Neumann Factory's `main`, follow
[the landing procedure](#land-and-clean-up-your-feature) with this preparation:

```sh
python3 tools/land.py prepare --project "$PROJECT" --feature-branch "$FEATURE_BRANCH" \
  --specs "$CHANGE"
```

The candidate is one commit on the tip of `main`. It changes only
`openspec/changes/$CHANGE/`, which gets exactly what the tip of the feature branch
has there, without files that the branch deleted. The branch can hold other work,
merge commits and an active run. Other agreed files land with the delivery.

Before you name the candidate, compare that folder with the accepted revision and
confirm that it holds only the agreed specs. This must print nothing:

```sh
git diff "$ACCEPTED_COMMIT" "$CANDIDATE" -- "openspec/changes/$CHANGE"
```

Report the landed commit and include it in the handoff, or report what stopped the
landing. If `main` already has that exact folder, the script says so and lands
nothing. In every case the feature branch and worktree stay for the Coordinator.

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
- [ ] **Landing and cleanup.** Confirm that the project's own way to land has what
  [a safe update](#update-a-shared-branch-in-another-project) needs when two
  Coordinators land at once. Copy a sample run record to the evidence archive,
  compare it with the original, then remove the disposable worktree with plain
  `git worktree remove`.

### Land and clean up your feature

Each feature Coordinator lands its own verified change and cleans up after it.
Completing an intermediate run leaves its feature branch and worktree for the
remaining delivery. Every landing on Neumann Factory's `main` uses `tools/land.py`:

| What lands | Option for `prepare` | Checks | After landing |
| --- | --- | --- | --- |
| A completed run | `--run "$RUN"` | All configured checks | The runs are archived. The worktree and branch go. |
| The specs of one change | [`--specs "$CHANGE"`](#merge-accepted-specs-on-request) | All configured checks | The worktree and branch stay. |
| Edits to only the root `README.md` | `--readme` | Its diff and local links | The worktree and branch go. |

Any other change needs a run.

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

**2. Check the candidate**, also after a clean rebase. For a run, compare the verified
feature diff, the listed changes on `main` and the combined diff. Look for interactions
and lost behaviour, and test plausible failures where useful. Hand in-scope issues to a
Builder in another run and ask the user to decide if accepted behaviours conflict. If a
resolution changes the verified result, get fresh feature checks and a fresh verdict in
another run before landing. A moved target alone needs no extra Verifier. For specs or
the README, read the diff from `main`.

**3. Land** the commit you checked. The script refuses any other:

```sh
python3 tools/land.py land "$ATTEMPT" --candidate "$CANDIDATE"
```

It runs the checks, then fast-forwards `main` under the shared branch lock if the tip has
not moved. It then bundles original commits that the landed history lacks, confirms the
archive and removes the clean worktrees and the unused branch. The commands, output and
results are beside `attempt.json`, and after cleanup under
`~/.local/share/neumann-factory/archive/$PROJECT_ID/`. That is
`.agent/runs/$RUN/artifacts/` for a run and `landings/` for the others.

With [the Observer](#review-finished-runs-with-the-observer) on, `land` then
waits up to five minutes for a review of each run that landed, and prints it. A
review that fails changes nothing about the landing or its cleanup.

#### When a landing stops

Keep the records of every attempt, the feature branch and its worktree. Never force the
removal of the feature worktree. Until the script prints `Landed`, `main` is normally
unchanged. If the script was killed, look at `main`.

- **The rebase conflicts.** Inspect the saved output. The Coordinator can finish the
  rebase in the detached worktree when
  [keeping both sides unchanged](../roles/coordinator.md#leave-project-changes-to-the-builder)
  resolves it. Then run `python3 tools/land.py finish-prepare "$ATTEMPT"`. Any other
  conflict goes to a Builder in another run. The same command continues after a failed
  OpenSpec archive.
- **A merge commit is refused.** Replaying its commits can lose what the merge changed.
  Make a linear branch with the same files in another worktree, such as one commit on
  the tip of `main`, and deliver it in a new run. README edits need no run.
- **`main` changed the folder of specs.** Bring that edit into the feature branch, have
  the user accept the result and prepare again. Rebase the branch instead of merging,
  because the later delivery refuses a merge commit. An edit that `main` already undid
  does not count.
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
- **Cleanup is incomplete.** The landing stands, so report it separately. Look at what the
  message names: ignored files, a locked or changed worktree, a branch that moved or is
  checked out elsewhere, or a different copy in the archive. Move your own files away, then
  retry with `python3 tools/land.py cleanup "$ATTEMPT"`. If the feature worktree is gone,
  use the archived `attempt.json`. If only the branch is left, report it with the reason.
- **Another version of the script prepared the attempt.** Before the landing, prepare again.
  After it, run `cleanup` from a Factory checkout at the version that prepared it.

#### Update a shared branch in another project

Other projects use their own way to land. A safe update checks the exact commit that will
land, on top of a recorded target tip. It takes a lock that all updaters share, confirms
that the target is still at that tip and advances it without force. If the target moved,
rebuild and check again. Before you remove a worktree or branch, confirm that the target
contains the landing, copy the run records and any original commits that the landed history
lacks, and compare the copy.

## Run a bounded change

The original assignment is the run's accepted agreement. State the outcome,
scope, invariants, exclusions, applicable checks and any review disclosure and
approval. It can state the requirements directly or cite authoritative project
files and their agreed revision. Keep project specifications in their usual
locations. The helper saves the nonempty original assignment in ignored run
storage and checks its identity throughout delivery. Restart, takeover and
repair retain the same agreement. Only the user can [change it](#amend-the-agreement).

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

Keep `RUN` to locate saved evidence. The commands are `init`,
`roles`, `start`, `dispatch`, `integrate`, `repair`, `amend`,
`cancel`, `resume` and `complete`. Delivery commands select the checkout's
sole active run. The helper refuses ambiguous selection or incomplete records.

Open the handoff and run `dispatch` in the feature worktree to launch the
Builder, who makes
[every change to the project](../roles/coordinator.md#leave-project-changes-to-the-builder).
During building, run development diagnostics directly. Review and
commit authorised changes, then use `integrate` to pin the reviewed commit and
capture every configured check. It adopts committed changes to the project's
guides and configuration, runs the checks as they are now defined and shows each
configuration change to the Verifier and at completion. Any Builder must have
stopped. A failed handoff stays visible when its work is integrated.

If no Builder report was registered since the previous integration, or since the
start, `integrate` still goes ahead and notes the two commits. `integrate`,
`resume`, the handoff and `complete` show the note for the rest of the run, under
`unreported_changes` in the results. The Factory cannot tell who typed a change.
If a Builder reported before that integration, edits by others are not listed.

Each `integrate` that pins a candidate gets the next number, and every check and
worker invocation saves the number in force when it started. The Factory works
out what counts from the numbers, the order of results and the saved files each
time, and never saves the answer. A check counts if it belongs to the pinned
integration, is the latest execution of that check, passed with a sound capture,
has intact output and `integrate` never found that output altered. A review counts
if it is the run's latest Verifier invocation, belongs to the pinned integration
and covers the latest check executions, and `integrate` found no altered output
since it started. While the run is building, nothing counts.

Each save writes a hash of the record's whole content into `run.json`, and
commands refuse a record that was edited outside the Factory. As with every other
hashed file, this does not protect against someone who also computes a matching
hash. To get past a damaged unfinished run, restore the file, or set its `phase`
to `cancelled` in `run.json` and start again. Landing reads every run in the
checkout, so move the folder of a run that you cancelled this way out of
`.agent/runs/` before you land.

Each configured check writes under `checks/check-<execution-id>/`. Its record
includes the integration number, command, before and after checkout, output paths
and hashes. If a check fails, restore any drift and retry `integrate` on the
same candidate. This keeps the number and runs only the checks that do not count.

If `integrate` finds altered output of a current result on the pinned candidate, it
adds the execution's ID and what it found to the `alterations` list in `run.json`
before any check starts. The record of the execution stays as it was. The result and
the review of it then stop counting for good, even if the retry stops early and you
restore the file, and later changes to its files do not matter. `integrate` runs
the check again. If another current output is altered while a check runs, the
running check does not count, even after you restore the file. No further check
starts until you restore the file or run `integrate` again. After any check runs
again, you need a new review.

Use `dispatch` for the Verifier. It can start while a check fails and sees the
current results. Use `complete` once every check has passed and the review of
those results is a pass. Its result shows the Verifier's requested and observed
model, any amendments, configuration changes and changes without a Builder
report. Completion checks the registered report
at its original path together with its recorded hash and evidence.

## Pause, resume and repair

### Continue a run with a newer Factory

Any committed version of the Factory can continue a run. The run keeps the role
instructions and settings it started with, and its status and handoff list each
version that changed it. If the Factory checkout has uncommitted changes to
`neumann-factory` or `neumann_factory/`, delivery commands refuse and name the
files. Commit or restore them. You can still `cancel`.

`start` uses the version that the project selects. If yours differs, use a
Factory checkout at the commit named in the message:

```sh
git -C "$FACTORY" worktree add --detach "$MATCHING_FACTORY" "$FRAMEWORK_REV"
python3 "$MATCHING_FACTORY/neumann-factory" --project "$PROJECT" start /path/to/assignment.md
```

A run whose `run.json` lacks the `run`, `evidence` and `sessions` sections or the
integration number needs the Factory version that created it, also to land it. The
current helper refuses it while it is active and names that version. A run whose
record says that it completed or was cancelled never blocks another, whatever its
format or damage. A run folder whose phase cannot be read could be the active run,
so commands refuse and name it. Other files in `.agent/runs/` have no effect.

### Resume a run

Use `resume` to regenerate the sole active run's handoff without changing
`run.json`. It returns the saved `framework_revision` and `role_settings`.
If there is no active run, the helper reports that. If multiple runs are
active, inspect each named record and account for its workers. The helper
never selects by recency.

While another command holds the checkout, such as `integrate` running its checks,
`resume` shows the last saved state, says that another command is running and
writes nothing. Every other delivery command, including `resume --takeover`,
refuses until it ends.

For completed or cancelled work, open `handoff.md`, `run.json` and
`artifacts/` directly under `.agent/runs/$RUN/`. After cleanup, use the
[verified archive](#land-and-clean-up-your-feature) at
`~/.local/share/neumann-factory/archive/$PROJECT_ID/.agent/runs/$RUN/`.
Historical inspection leaves those files intact.

The active handoff explains outstanding checks, input and evidence drift,
repairs used and review eligibility. Use `resume --takeover` to record
replacement ownership of the active run before issuing delivery commands.
The pin, settings, evidence and pending invocations carry through takeover.
A worker that is still running can return its report as usual. An earlier Verifier approval
remains ineligible while a newer review is pending.

A check without a saved result shows its evidence ID, its process group and
whether it still runs. If no other command is running, that check was
interrupted. Resume itself starts no work and records nothing. The next
`integrate`, `repair`, `amend`, `dispatch`, `cancel` or `complete` records an
interrupted check once it has stopped, and refuses while it still runs. Stop the
process group it names, or wait. Look at any side effects before you retry.
Timeout and caught interruption stop the check's process group. A killed helper
can leave a check or worker running.

If referenced requirements drift, reconcile them with the agreement. Have the
Builder restore the agreed requirements, or ask the user to approve a change.

### Amend the agreement

When the user changes what they agreed, write the change to a file and quote
their approval:

```sh
python3 "$FACTORY/neumann-factory" amend /path/to/amendment.md --approval "Yes, drop the CSV export."
```

The original stays as it is. The run saves the amendment under `amendments/`
with its hash and goes back to building. Earlier checks and reviews stop
counting, and no repair is used. Workers read the original with every amendment,
and the Verifier judges the candidate against both. The handoff and `complete`
show each amendment with the quoted words. Only the Coordinator can amend. The
Factory refuses run changes from a worker's session, and a worker who finds the
agreement wrong says so in its report. If the project configuration changed after
integration, use `repair` before you amend.

### Repair or restore a drifted checkout

When the pinned checkout drifts, restore the candidate and guide inputs, or
use `repair` to release the pin and start another attempt within the current
assignment. Use `repair FILE` for a revised brief
within the accepted agreement. The new assignment starts at attempt one.
Each successful repair uses one of the run's ten repairs, preserves history
and withdraws previous verification. Retrying a check, inspecting a run,
taking over or submitting a refused request leaves the count unchanged.
A moved candidate and a missing guide or check directory stop integration, a
Verifier review and completion. Altered check output stops a Verifier review until
you restore it or `integrate` withdraws that result. After a withdrawal, completion
needs a new pass of that check and a new review. `repair` and Builder dispatch
go ahead and list all of these under `known_problems`. An altered agreement or
a changed project identity stops both. Have the Builder restore unavailable guides
and directories before reintegrating. A missing or unsafe directory cannot redirect
a check to the project root.

The attempt started by the tenth repair can still be integrated, verified and
completed. After that, only the user can allow more repairs in the same run.
Quote their words, and the run allows ten more:

```sh
python3 "$FACTORY/neumann-factory" repair --approval "Yes, carry on with this run."
```

The history and handoff keep the quote. Stop earlier when progress stalls.

Use `cancel` to end the run. Stop any worker that still runs.
You can include one optional explanation, for example
`cancel "The user no longer needs this"`. The helper keeps it in local
history and omits it from traces. The Observer's review includes it if the
project turned that on. Without an explanation the helper generates
a cancellation message. Integration and repair record their own history.

## Worker sessions in the installed runtime

`dispatch` applies the active run's saved runtime, model and effort through
the installed Codex or Claude Code CLI. It sends the pinned role, the agreement
and assignment. A focused task can be supplied with `--brief FILE`.

To use other settings for one turn, add `--model`, `--effort` or `--runtime`.
Another runtime needs all three. The saved settings stay the default:

```sh
python3 "$FACTORY/neumann-factory" dispatch --model claude-opus-5-6 --effort high
```

In building, default dispatch selects Builder. In verifying, it selects
Verifier, even with a failing check.

Default dispatch continues an eligible Builder or Verifier conversation within
the run if the requested settings are the same. A correction for a missing or malformed report can continue its
conversation if the preceding turn is known and reusable. Explicit
`--role builder` or `--role verifier` starts fresh. Each fresh Verifier follows the initial scenario
procedure in [the Verifier role](../roles/verifier.md).

One `dispatch` launches at most one worker. If the CLI refuses to continue the
conversation, or a continued turn ends with any other nonzero exit status, the
return fails and says that the next `dispatch` starts a fresh conversation. Run
it, and repeat any settings you chose for that turn alone.

A Verifier's opening references a local `review.diff`. It covers every
commit since the branch left local `main`, including work from before the run
started, up to the review candidate. The Verifier
gets the names, execution IDs, outcomes and output paths of
the latest required checks. The Verifier consults the diff after deriving
initial scenarios. A continued Verifier uses its earlier findings and checks
the current evidence.

A worker turn has three steps:

1. **Reserve.** `dispatch` takes the checkout lock, checks the checkout and the
   worker's inputs, writes the whole opening into the turn's folder and saves that
   this worker starts, with the hash of each file of the opening. If the opening
   cannot be written, no turn is reserved.
2. **Run.** It checks the Claude Code sign-in if needed. Then it starts the CLI with
   that opening and saves its output and outcome in the folder. The worker does not
   start if the opening changed or a report is already there. This step neither reads
   nor changes the run, and other commands can use the checkout meanwhile.
3. **Settle.** It takes the checkout lock again, checks the saved files and accepts the
   report or records why it does not count. If it could not, for example because another
   command held the lock, the next delivery command does this in the same way.

A review does not count if the checkout or its inputs differ from the reservation when
it is settled, and the next Verifier starts a fresh conversation. A review's inputs
include its opening, the assignment and attempt, and the check results. Except for the
opening, the Factory does not look at them in between. A Verifier still runs after such
a change made just before it starts, and that turn is wasted. A change that was undone
before the review is settled goes unnoticed. If the run was cancelled or replaced meanwhile, no run accepts the report.

A Builder changes the checkout itself, so its return is not compared with the checkout or
its inputs, and `integrate` checks the agreement and the inputs before anything counts. A
successful Builder turn is still not accepted if the run was cancelled or replaced, if
a repair or an amendment was recorded since the reservation, or if its opening changed.

Runtime permissions govern tool and file access, including the report path.
For Claude Code, confirm that the user's consent covers the actual batch,
recipient, material and rechecks before sending anything. Ordinary Claude Code
worker startup uses `--permission-prompts none`.
Every Claude Code session the Factory opens, including an Observer review, uses
a Claude subscription. The Factory tries the normal sign-in first with
`CLAUDE_CODE_OAUTH_TOKEN` removed. When there is no normal sign-in, set
`CLAUDE_CODE_OAUTH_TOKEN` to a subscription token from `claude setup-token`.
The Factory passes it to the session if `claude auth status` reports
`oauth_token` with Anthropic as the provider. The status check does not verify
the token with Anthropic, so an expired or revoked token can still fail when
the session starts.

For either sign-in, the Factory removes
`ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL`,
and the Bedrock, Vertex and Foundry switches from the session's environment.
Dispatch workers only in trusted projects. Unattended startup can use project
configuration and run project and user hooks or other integrations without an
interactive trust prompt. The Factory does not turn those off, and a worker still
communicates with its model provider. The one exception is `TRACE_TO_LANGSMITH=false`,
which keeps a LangSmith plugin installed for other work from uploading a Claude Code
session. Factory preserves inherited `CLAUDE_CODE_SAFE_MODE`. Report unavailable
access to the Coordinator.

A worker gets its own session identity and does not inherit the Coordinator's. If
one Codex thread is clearly the dispatching chat, the invocation records it as
`coordinator_chat_id`.

Each invocation gets an ignored
`.agent/runs/<run-id>/artifacts/<role>-<invocation-id>/` directory containing
the exact `prompt.md`, raw `stdout.jsonl` and `stderr.log`, lifecycle events
and `invocation.json`. The worker creates `report.json` there. Factory records
the original report's path and hash after a successful, attributable turn.
It interprets the output once, when the turn ends. Later commands use that record.
They refuse it if a captured file is altered or missing, or if the record does not
match its reservation and lifecycle events.
A Verifier report is a JSON object with `verdict`, `omissions` and `findings`.
The Factory compares its own record of the reviewed candidate, inputs and check
results. A Builder report can take any form. Reports are claims. Configured
checks have separate capture paths. Requested settings and runtime observations are recorded separately, with missing
observations unknown. The result, handoff and completion show any difference. It
does not disqualify the report.

### After an interrupted invocation

`resume` identifies any outstanding invocation and its observed outcome:
`running`, `finished` or `stopped`. If a worker ended and its launcher could not
record it, the next `dispatch`, `integrate`, `repair`, `amend` or `complete`
does. It validates the original capture and report, then registers the report or
records why it does not count. A worker that stopped without a trustworthy
result is recorded as lost, and its files stay. A lost or failed newer review
cannot restore an earlier pass.

The Factory checks its own lock to see if a worker still runs. A running Builder
blocks initial integration and another Builder. Use the saved diagnostic if a
launch setting fails, and choose other settings for the next dispatch if needed.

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

Tests use temporary local Git repositories with explicit identities and
isolated home directories for Factory role settings. They cover
attachment/isolation, pause/resume, drift, stale/altered/missing evidence, dirty
candidates, real interruption, timeouts with descendant cleanup, repair bounds and
non-destructive recovery. No model is simulated as a live review.

## Boundaries

The Coordinator invokes all state-changing helper commands.
Builders and reviewers write isolated reports. The Verifier can diagnose with
available tools while preserving the candidate and shared evidence. When a
diagnostic reaches a concrete blocker, the Coordinator handles the prerequisite
and requests a new review once the Verifier can resume or recheck the diagnostic.
See the [change workflow](../workflows/change.md). Completion requires captured
evidence. A checkout-wide lock serializes helper writes and run selection. The
helper releases it before starting a worker. Each checkout has one active run
and one Builder.

The Coordinator commits only assignment files. Never automatically stage, reset,
clean or stash unrelated work. Ignored test output is allowed; unignored output
makes a check diagnostic. If the ignore rules need a fix, use `repair` to release
the pin and give the edit to the Builder. The Coordinator then reviews and
commits it and integrates again. When switching checkouts, start a new run and
record the previous run ID and reason for switching in its assignment.

The gate proves evidence consistency, not requirement completeness, verifier
judgement or independent reasoning. Commands and local coordinators are trusted;
this helper is not a security boundary against malicious commands or state edits.
Ignored records are not backed up by Git. Copy a stopped run directory to your
chosen backup location when retention matters; review it for sensitive output.

## Review finished runs with the Observer

The Observer looks for problems in the Factory itself. When a run lands or is
cancelled, a fresh session reads what happened and can add to the project's list
of issues. It is off until you turn it on for a project:

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" observer on
```

This sends each finished run's agreement, timeline, failed check output and
reports to the provider in the project's [Observer settings](#choose-role-settings-before-launch).
The setting covers every linked worktree of the repository. `observer off` stops
reviews and keeps the issues.

`tools/land.py land` and `cancel` wait for the review, at most five minutes, and
print it. `cancel` prints it on standard error, after its own result. A review
that fails is reported and changes nothing else. There is no automatic retry.
Repeat it from the saved brief. The new review replaces the earlier one:

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" observer review "$RUN"
```

A landing of specs or README edits has no run, so it gets no review.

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
