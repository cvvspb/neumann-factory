"""Stand-ins for the Codex and Claude Code CLIs that record how they were called."""
import json
import os
from unittest.mock import patch

from commands import write_python_command

CHAT = "00000000-0000-0000-0000-000000000002"
SIGNED_IN = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty"}
TOKEN_ENV = "CLAUDE_CODE_OAUTH_TOKEN"
FIXTURE_TOKEN = "fixture-subscription-token"
STAND_IN = """import json, os, pathlib, sys, time
here = pathlib.Path(__file__).parent
if sys.argv[1:3] == ["auth", "status"]:
    source = "token" if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") else "normal"
    with (here / "auth_checks").open("a") as checks:
        print(source, file=checks)
    account = json.loads((here / source).read_text())
    print(json.dumps(account))
    sys.exit(1 if isinstance(account, dict) and account.get("loggedIn") is False else 0)
call = {"argv": [pathlib.Path(sys.argv[0]).stem, *sys.argv[1:]], "cwd": os.getcwd(), "env": dict(os.environ),
        "files": os.listdir(), "prompt": sys.stdin.read() if {"exec", "-p"} & set(sys.argv) else ""}
(here / "call").write_text(json.dumps(call))
print((here / "stdout").read_text(), end="", flush=True)
time.sleep(float((here / "delay").read_text()))
sys.exit(int((here / "status").read_text()))
"""
# Everything a child agent must not inherit from the chat that starts it.
INHERITED = {"CODEX_THREAD_ID": CHAT, "CODEX_SESSION_ID": CHAT, "CLAUDE_CODE_SESSION_ID": CHAT}
OTHER_ACCOUNTS = dict.fromkeys((
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY"), "set")


class StandInAgents:
    """Put `codex` and `claude` commands in a folder. Each call prints the prepared answer."""

    def __init__(self, folder):
        self.folder = folder
        folder.mkdir()
        for name in ("codex", "claude"):
            write_python_command(folder / name, STAND_IN)
        self.answer()
        self.sign_in(SIGNED_IN)

    def installed(self):
        """Put the stand-ins first on PATH, in a process that is itself a chat with other accounts set."""
        return patch.dict(os.environ, {**INHERITED, **OTHER_ACCOUNTS, TOKEN_ENV: FIXTURE_TOKEN, "UNRELATED": "kept",
                                       "PATH": f"{self.folder}:{os.environ['PATH']}"})

    def answer(self, stdout="", status=0, delay=0):
        for name, value in (("stdout", stdout), ("status", str(status)), ("delay", str(delay))):
            (self.folder / name).write_text(value)

    def sign_in(self, account, *, token_account=None):
        (self.folder / "normal").write_text(json.dumps(account))
        (self.folder / "token").write_text(json.dumps(token_account))

    def auth_checks(self):
        saved = self.folder / "auth_checks"
        return saved.read_text().splitlines() if saved.exists() else []

    def call(self):
        """Return the latest call, except for sign-in checks."""
        saved = self.folder / "call"
        return json.loads(saved.read_text()) if saved.exists() else None
