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

## Run a bounded change

An assignment is an execution brief, not a new specification. State the outcome,
canonical sources, allowed files, invariants, exclusions and next action in a
temporary text file. `start` copies it into ignored run storage.

```sh
python3 "$FACTORY/neumann-factory" --project "$PROJECT" start --run change-001 \
  --change docs/accepted-change.md --assignment /path/to/assignment.md \
  --next 'Launch a fresh builder for the bounded assignment'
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
  --assignment /path/to/assignment.md --next 'Launch the Builder'
```

`start` checks each selected file's bytes against that commit. An unrelated
commit can advance HEAD. A missing or changed selected file must be resolved
before dispatch. Keep `tasks.md` as editable delivery guidance and leave the
shared project configuration as it stands. A single Markdown handoff can use
just `--change` and `--accepted-revision` for the same check.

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

The live demonstration uses Codex's native fresh subagents (`fork_turns: "none"`).
Each brief supplies the target and Factory checkout paths, run ID, the worker's
own pinned role and relevant canonical sources. Give the Builder its assignment,
the Verifier requirements and evidence before Builder conclusions, and the
Observer its bounded question and staged reading order. Give a resumed
Coordinator the checkout, run and its pinned role pointers. The Coordinator
imports returns and captures checks.

For an installed Codex CLI, the inspected local help supports this equivalent
manual launch recipe (the CLI recipe itself is not the live demonstration):

```sh
codex exec -C "$PROJECT" --sandbox workspace-write - < /path/to/fresh-builder-brief.txt
codex exec -C "$PROJECT" --sandbox read-only - < /path/to/fresh-verifier-brief.txt
```

Start a new session for each role; do not use resume/fork of the builder for
verification. A resumed coordinator means a **fresh session reading run files**,
not a runtime continuation with the old conversation. If native fresh sessions
are unavailable, open one manually and provide these same pointers; label that
route accurately. Tool permissions remain the runtime's responsibility.

## Dispatch a Claude Code worker

For Claude assignments, dispatch through the Factory launcher from the
coordinator. Use an existing run and subscription sign-in. Pass the target
checkout and run ID from any working directory.

```sh
python3 "$FACTORY/capture-claude" --project "$PROJECT" --run "$RUN" \
  --coordinator-chat-id "$COORDINATOR_CHAT_ID"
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
its role's missing-skill rule and reports any missing evidence. Use `--model`
and `--effort` to select the review model and effort when needed.

Each invocation prints its capture path under
`.agent/runs/<run-id>/artifacts/claude-<session-id>/`. It writes raw stdout and
stderr along with the exact supplied `prompt.md`, `invocation.json` and
`events.jsonl`. To check what entered context, inspect that prompt and the file
reads observed in the local stream. A runtime inventory can list skill names.
The launcher records `worker_dispatched` before starting Claude and
`worker_outcome` when the process returns or the launcher catches a failure. The events and invocation
record share the dispatch, project, run, assignment, attempt and Claude session
IDs. A dispatch without an outcome event indicates an incomplete event record.

The launcher reads `run.json`, and the coordinator records workflow decisions
through the Factory helper.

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
