"""Stand-ins for the Codex and Claude Code CLIs that record how they were called."""
import json
import os
import sys
from unittest.mock import patch

CHAT = "00000000-0000-0000-0000-000000000002"
SIGNED_IN = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty"}
STAND_IN = """#!{python}
import json, os, pathlib, sys, time
here = pathlib.Path(__file__).parent
if sys.argv[1:3] == ["auth", "status"]:
    print((here / "account").read_text())
    sys.exit(0)
call = {{"argv": [pathlib.Path(sys.argv[0]).name, *sys.argv[1:]], "cwd": os.getcwd(), "env": dict(os.environ),
        "files": os.listdir(), "prompt": sys.stdin.read() if {{"exec", "-p"}} & set(sys.argv) else ""}}
(here / "call").write_text(json.dumps(call))
print((here / "stdout").read_text(), end="", flush=True)
time.sleep(float((here / "delay").read_text()))
sys.exit(int((here / "status").read_text()))
"""
# Everything a child agent must not inherit from the chat that starts it.
INHERITED = {"CODEX_THREAD_ID": CHAT, "CODEX_SESSION_ID": CHAT, "CLAUDE_CODE_SESSION_ID": CHAT,
             "NEUMANN_FACTORY_FEEDBACK_CHAT": "{}"}
OTHER_ACCOUNTS = dict.fromkeys((
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_OAUTH_TOKEN",
    "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY"), "set")


class StandInAgents:
    """Put `codex` and `claude` commands in a folder. Each call prints the prepared answer."""

    def __init__(self, folder):
        self.folder = folder
        folder.mkdir()
        for name in ("codex", "claude"):
            script = folder / name
            script.write_text(STAND_IN.format(python=sys.executable))
            script.chmod(0o755)
        self.answer()
        self.sign_in(SIGNED_IN)

    def installed(self):
        """Put the stand-ins first on PATH, in a process that is itself a chat with other accounts set."""
        return patch.dict(os.environ, {**INHERITED, **OTHER_ACCOUNTS, "UNRELATED": "kept",
                                       "PATH": f"{self.folder}:{os.environ['PATH']}"})

    def answer(self, stdout="", status=0, delay=0):
        for name, value in (("stdout", stdout), ("status", str(status)), ("delay", str(delay))):
            (self.folder / name).write_text(value)

    def sign_in(self, account):
        (self.folder / "account").write_text(json.dumps(account))

    def call(self):
        """Return the latest call, except for sign-in checks."""
        saved = self.folder / "call"
        return json.loads(saved.read_text()) if saved.exists() else None
