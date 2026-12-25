# Compare coding agents with Harbor

Run commands from the repository root. Each [task](tasks/) supplies its own
checkout image, instructions, time budget and hidden tests. A contestant can
be a standalone agent or a Factory revision with specific worker settings.

## Prepare the host

Use Python 3.11 or later and Docker with Linux amd64 support. Install Harbor
in a separate environment. The launcher uses private Codex methods for usage
accounting, so keep the version pinned.

```sh
python3 -m venv /tmp/harbor-env
. /tmp/harbor-env/bin/activate
python -m pip install harbor==0.31.0
export HARBOR_TELEMETRY=0 PYTHONPATH="$PWD/evaluation"
mkdir -p evaluation/results
export TASK=evaluation/tasks/django-11400
```

On Apple silicon use Rosetta. Claude Code crashes under QEMU. For example,
with Colima run the following before building any images.

```sh
colima start evaluation --vm-type vz --vz-rosetta --cpu 4 --memory 6 --activate=false
export DOCKER_CONTEXT=colima-evaluation
docker info
```

Allow 3 to 7 minutes for grading under Rosetta. On four CPUs run one or two
trials at a time. Under heavier load Claude Code shell commands can hang for
over a minute.

## Check a task before counting it

Give each new task its own directory. Include the digest-pinned Dockerfile,
instruction.md, solution/solve.sh and its patch, tests/test.sh and all inputs
it uses. Set the time limits and the public command as an argument array in
`[metadata].public_check` in task.toml. Only the task folder travels to Harbor.
Keep hidden inputs out of the image and public command.

For each new or changed task, set TASK to its path and run both controls.
The oracle applies the reference fix. The nop agent leaves the checkout alone.

```sh
harbor run -p "$TASK" -a oracle -o evaluation/results
harbor run -p "$TASK" -a nop -o evaluation/results
```

Require reward 1 for the reference and 0 for the unchanged checkout. Inspect
the verifier logs for every required test, including tests that already passed
on the original revision. A missing test or an infrastructure error invalidates
the check. Repeat both controls after changing the image, tests or grading.
Record the Git revision and use a fresh output folder when inputs change.

## Sign in and run one contestant

Create a private Codex directory outside the checkout and sign in there.
Choose a model and effort explicitly on every run.

```sh
mkdir -p -m 700 "$HOME/.config/neumann-evals/codex"
CODEX_HOME="$HOME/.config/neumann-evals/codex" codex login
export CODEX_AUTH_JSON_PATH=~/.config/neumann-evals/codex/auth.json
harbor run -p "$TASK" -o evaluation/results -a codex -m openai/gpt-6.2-sol --effort high \
  --allow-agent-host chatgpt.com --allow-agent-host auth.openai.com
```

For Claude Code use `claude setup-token` and save the subscription token as
`CLAUDE_CODE_OAUTH_TOKEN=...` in a private file at
`~/.config/neumann-evals/claude.env` with mode 600. Only run this contestant
when the user has approved sending the task and checkout to Anthropic.

```sh
unset ANTHROPIC_BASE_URL
harbor run -p "$TASK" -o evaluation/results -a claude-code -m anthropic/claude-opus-5-5 --effort high \
  --env-file ~/.config/neumann-evals/claude.env --ae CLAUDE_FORCE_OAUTH=1 \
  --allow-agent-host api.anthropic.com
```

## Run the Factory

Choose a fresh export directory. The export preserves the commit ID and copies
tracked files except the evaluation, specs and tests. It omits their Git objects
and parent history. Upload only this export to keep solutions hidden.

```sh
export FACTORY_DIR="$PWD/evaluation/results/factory-export"
python evaluation/export_factory.py . HEAD "$FACTORY_DIR"
export ROLES='{"builder":{"runtime":"codex","model":"gpt-6.2-sol","effort":"high"},"verifier":{"runtime":"codex","model":"gpt-6.2-sol","effort":"high"}}'
export CHECK="$(python -c 'import json,os,tomllib,pathlib; print(json.dumps(tomllib.loads((pathlib.Path(os.environ["TASK"])/"task.toml").read_text())["metadata"]["public_check"]))')"
harbor run -p "$TASK" -o evaluation/results -a factory_agent:Factory -m openai/gpt-6.2-sol --effort high \
  --ak factory="$FACTORY_DIR" --ak roles="$ROLES" --ak check="$CHECK" \
  --allow-agent-host chatgpt.com --allow-agent-host auth.openai.com
```

The Codex Coordinator takes its model from `-m` and its effort from `--effort`. For either worker on Claude Code, use
`"runtime":"claude-code"` with its model and effort, add the Claude environment
file and allowed host above, and pass `--ak approval="..."` with the user's
actual approval covering the material sent to Anthropic.

## Run a round

Save this example as `evaluation/results/round.json`. The example sets the Factory
export path and worker roles directly in JSON. Adjust them to match your export
and chosen settings. Omit `include` to use all tasks.
Set `check` for contestants that accept the task's public command.

```json
{
  "harbor": ["harbor"],
  "tasks": "evaluation/tasks",
  "include": ["django-11400", "django-11790"],
  "jobs": 2,
  "arguments": ["--allow-agent-host", "chatgpt.com", "--allow-agent-host", "auth.openai.com"],
  "contestants": [
    {"name": "plain", "arguments": ["-a", "codex", "-m", "openai/gpt-6.2-sol", "--effort", "high"]},
    {"name": "factory", "check": true, "arguments": ["-a", "factory_agent:Factory", "-m", "openai/gpt-6.2-sol", "--effort", "high", "--ak", "factory=evaluation/results/factory-export", "--ak", "roles={\"builder\":{\"runtime\":\"codex\",\"model\":\"gpt-6.2-sol\",\"effort\":\"high\"},\"verifier\":{\"runtime\":\"codex\",\"model\":\"gpt-6.2-sol\",\"effort\":\"high\"}}"]}
  ]
}
```

```sh
python evaluation/round.py evaluation/results/round.json evaluation/results/comparison
```

Use distinct contestant names. The runner runs up to `jobs` trials at once and
waits for all contestants to finish each task before starting the next. Repeat the command to keep trials
with a result, including errors, and fill gaps. To repeat an errored trial,
move its `<contestant>--<task>` folder out of the output directory first. Use a new directory for different settings.

## Read a trial

Open the trial's `result.json` one level below the job directory. Check
`exception_info` first. An error means the trial could not be scored reliably.
A reward of 1 means pass and 0 means fail. Inspect `verifier/` for test output
and the job log for launch problems. Harbor saves logs and scores. Regrading
requires a fresh trial.

In the agent context, compare `coordinator_requested` and the worker choices with
`codex_sessions` and each turn in `factory_roles`. A false `as_chosen` flags
a different dispatch. Check observed settings separately and decide whether
unknowns or differences allow a comparison. Record errors appear in
`record_errors`. Missing records can leave worker usage incomplete.
`model_usage` groups tokens and estimated costs by model. A missing price leaves
the total cost unknown.

## Sources

The [task manifest](../openspec/changes/archive/2026-11-29-extend-delivery-evaluation-pilot/fixtures.json)
identifies the published SWE-bench Lite Django and SWE-bench Pro V2 Ansible inputs.
Each Django harness includes its licence and the parser and grading code from
SWE-bench v4.1.0 at `726c5461e2ef52d83cf1ea2107870a8bb3328d57`. The [Ansible licence](tasks/ansible-LICENSE) covers the Ansible files.
The Ansible verifiers come from `66f92766bba642462d4bbe5479e83f91f9211862`.
