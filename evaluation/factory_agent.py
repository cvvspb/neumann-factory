"""Run Neumann Factory as a Harbor agent.

    harbor run -p TASK -a factory_agent:Factory -m openai/MODEL --effort high \
        --ak factory=DIR --ak 'roles={"builder": {...}, "verifier": {...}}'

DIR is an export of the Factory's runtime files. It is prepared outside the
task because the repository also holds the evaluation's reference solutions.
The Factory's Coordinator is an ordinary Codex session, so Harbor's own Codex
agent supplies installation, sign-in, logs and token counts. Any other role can
use Claude Code, with a subscription token in CLAUDE_CODE_OAUTH_TOKEN (pass
`--env-file`) and the CLI already in the task image.
"""
import json
from pathlib import Path
import tempfile

from harbor.agents.installed.codex import Codex, CodexOptions
from harbor.models.agent.context import ModelUsage

FACTORY, PYTHON = "/opt/factory", "/usr/local/bin/python3.12"
CLAUDE_TOKEN = "CLAUDE_CODE_OAUTH_TOKEN"
BRIEF, OVERRIDES = "docs/accepted-brief.md", "/opt/factory-overrides.json"
PROMPT = """\
Act as the Neumann Factory Coordinator for the accepted brief {brief} in this
checkout ({base}). The Factory is at {factory}. Read its roles/coordinator.md
and workflows/change.md first. Run the helper as
`{python} {factory}/neumann-factory`. This dedicated checkout is your feature
worktree. The project is already attached and the brief is committed. Use the
brief as the original assignment and pass `--overrides {overrides}` to `start`.
Dispatch a Builder for the code and a Verifier for the review, repair what the
Verifier finds, and finish with `complete`. Skip landing and cleanup. Nobody is
available to answer questions. The run compares fixed settings, so never pass
`--runtime`, `--model` or `--effort` to `dispatch`. If a role cannot run with its
settings, stop and say why.
"""


class FactoryOptions(CodexOptions):
    factory: str
    roles: dict
    approval: str = ""  # What the user approved, in words the Coordinator can rely on.
    check: list[str]


class Factory(Codex):
    options_model = FactoryOptions
    options: FactoryOptions

    def __init__(self, *args, **kwargs):
        # Workers are nested Codex sessions, and the container is the sandbox.
        config = {"sandbox_mode": "danger-full-access", "approval_policy": "never",
                  "shell_environment_policy": {"inherit": "all", "ignore_default_excludes": True}}
        super().__init__(*args, config=config, **kwargs)
        model = (self.model_name or "").removeprefix("openai/")
        effort = getattr(self.options, "reasoning_effort", None)
        if not model.strip() or not effort or not effort.strip():
            raise ValueError("Choose a Coordinator model with -m and effort with --effort")
        self._coordinator = {"runtime": "codex", "model": model, "effort": effort}
        self._workers = self.options.roles.copy()
        if self._workers.pop("coordinator", self._coordinator) != self._coordinator:
            raise ValueError("Coordinator settings in roles conflict with the launch")
        for role in ("builder", "verifier"):
            if not all(self._workers.get(role, {}).get(key) for key in ("runtime", "model", "effort")):
                raise ValueError(f"Choose runtime, model and effort for {role}")
        self._claude_env = {}
        if any(role["runtime"] == "claude-code" for role in self._workers.values()):
            token = self._get_env(CLAUDE_TOKEN)
            if not token:
                raise ValueError(f"A Claude Code role needs {CLAUDE_TOKEN}. Pass it with --env-file.")
            # Claude Code refuses to work unattended as root unless told that it is in a sandbox.
            self._claude_env = {CLAUDE_TOKEN: token, "IS_SANDBOX": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}

    @staticmethod
    def name():
        return "neumann-factory"

    async def exec_as_agent(self, environment, command, env=None, **kwargs):
        return await super().exec_as_agent(environment, command, env={**(env or {}), **self._claude_env}, **kwargs)

    async def install(self, environment):
        await super().install(environment)
        await self.exec_as_root(environment, command=(
            f"set -e; [ -x {PYTHON} ] && exit 0; "
            "curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh; "
            "UV_PYTHON_INSTALL_DIR=/opt/python uv python install 3.12; "
            f"ln -sf \"$(UV_PYTHON_INSTALL_DIR=/opt/python uv python find 3.12)\" {PYTHON}; {PYTHON} --version"))
        await environment.upload_dir(Path(self.options.factory), FACTORY)
        await self.exec_as_root(environment, command=f"chown -R 0:0 {FACTORY}")  # Git refuses other owners.
        await self._upload(environment, OVERRIDES, json.dumps({"roles": {**self._workers, "coordinator": self._coordinator}}))
        if self._claude_env:
            await self.exec_as_agent(environment, command=(
                "set -e; claude --version; mkdir -p ~/.claude; "
                """echo '{"permissions": {"defaultMode": "bypassPermissions"}}' > ~/.claude/settings.json"""))

    async def run(self, instruction, environment, context):
        base = (await self.exec_as_agent(environment, command="git rev-parse HEAD")).stdout.strip()
        project = {"project_id": "evaluation", "documents": [BRIEF],
                   "checks": [{"id": "public", "argv": self.options.check}]}
        await self._upload(environment, "/tmp/brief.md", instruction)
        await self._upload(environment, "/tmp/project.json", json.dumps(project))
        await self.exec_as_agent(environment, command=(
            "set -e; mkdir -p .agent docs; "
            f"cp /tmp/brief.md {BRIEF}; cp /tmp/project.json .agent/project.json; "
            "git config user.name Evaluation; git config user.email evaluation@localhost; "
            f"{PYTHON} {FACTORY}/neumann-factory init; "
            f"git add -f {BRIEF} .agent/project.json .gitignore; git commit -qm 'Attach the Factory'"))
        prompt = PROMPT.format(brief=BRIEF, base=base, factory=FACTORY, python=PYTHON, overrides=OVERRIDES)
        prompt += self.options.approval
        try:
            await super().run(prompt, environment, context)
        finally:
            # Graders compare the checkout with the original commit, so hand back
            # the Factory's commits as plain edits and keep its records as logs.
            logs = self.environment_logs_dir.as_posix()
            await self.exec_as_agent(environment, command=(
                f"cp -R .agent {logs}/factory-records; cp -R \"$HOME/.local/share/neumann-factory\" {logs}/factory-archive 2>/dev/null; "
                f"git log --oneline {base}..HEAD > {logs}/factory-commits.txt; "
                f"git reset -q --mixed {base}; rm -rf .agent {BRIEF}; git checkout -q -- .gitignore; git status --short"))

    def populate_context_post_run(self, context):
        # Harbor counts one Codex session. The Factory opens one for each role.
        super().populate_context_post_run(context)
        metadata = {**(context.metadata or {}), "factory_roles": [], "codex_sessions": [], "record_errors": [],
                    "coordinator_requested": {"model": self.model_name, "effort": getattr(self.options, "reasoning_effort", None) or "unknown"}}
        used = {}
        for path in sorted(self.logs_dir.glob("sessions/**/*.jsonl")):
            settings = {"session": path.name, "model": "unknown", "effort": "unknown"}
            metadata["codex_sessions"].append(settings)
            rollout = self._read_rollout(path)
            if not rollout:
                continue
            for event in rollout.events:
                if event.get("type") == "turn_context":
                    payload = event.get("payload") or {}
                    settings["model"] = payload.get("model") or "unknown"
                    settings["effort"] = payload.get("effort") or payload.get("reasoning_effort") or "unknown"
            metrics = self._convert_session_events(rollout.events, rollout.thread_id).final_metrics
            model = "openai/" + settings["model"].removeprefix("openai/")
            used.setdefault(model, []).append(ModelUsage(
                n_input_tokens=metrics.total_prompt_tokens or 0, n_cache_tokens=metrics.total_cached_tokens or 0,
                n_output_tokens=metrics.total_completion_tokens or 0, cost_usd=metrics.total_cost_usd))

        records = sorted(self.logs_dir.glob("factory-records/runs/*/run.json"))
        if not records:
            metadata["record_errors"].append("No Factory run record found")
        for record in records:
            try:
                read_roles(record, self._workers, metadata["factory_roles"], used)
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                metadata["record_errors"].append(f"Cannot read {record.parent.name}: {error}")
        context.metadata = metadata
        context.model_usage = {model: add(each) for model, each in used.items()}
        total = add(context.model_usage.values())
        context.n_input_tokens, context.n_cache_tokens = total.n_input_tokens, total.n_cache_tokens
        context.n_output_tokens, context.cost_usd = total.n_output_tokens, total.cost_usd

    async def _upload(self, environment, target, text):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "file"
            source.write_text(text)
            await environment.upload_file(source, target)


def read_roles(record, choices, roles, used):
    turns = json.loads(record.read_text())["sessions"]["invocations"]
    if not isinstance(turns, list):
        raise ValueError("Expected a list of worker turns")
    for turn in turns:
        role, requested = turn["role"], turn["requested"]
        chosen = choices.get(role)
        observed = turn.get("observed") or {}
        roles.append({"role": role, "requested": requested, "chosen": chosen,
                      "observed": {key: observed.get(key) or "unknown" for key in ("runtime", "model", "effort")},
                      "as_chosen": requested == chosen if chosen else None})
        if requested["runtime"] == "claude-code":
            output = record.parent / "artifacts" / f"{role}-{turn['id']}" / "stdout.jsonl"
            model = observed.get("model")
            if not model or model == "unknown":
                model = requested["model"]
            used.setdefault("anthropic/" + model, []).append(claude_usage(output))


def claude_usage(output):
    """Read the tokens of one Claude Code turn. Harbor's input count includes cached tokens."""
    lines = output.read_text().splitlines() if output.exists() else []
    results = [event for event in map(json.loads, lines) if event.get("type") == "result"]
    return add(ModelUsage(
        n_input_tokens=sum(each["usage"].get(key) or 0 for key in (
            "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
        n_cache_tokens=each["usage"].get("cache_read_input_tokens") or 0,
        n_output_tokens=each["usage"].get("output_tokens") or 0, cost_usd=each.get("total_cost_usd")) for each in results)


def add(parts):
    parts = list(parts)
    costs = [each.cost_usd for each in parts]
    return ModelUsage(
        n_input_tokens=sum(each.n_input_tokens for each in parts), n_cache_tokens=sum(each.n_cache_tokens for each in parts),
        n_output_tokens=sum(each.n_output_tokens for each in parts), cost_usd=sum(costs) if costs and None not in costs else None)
