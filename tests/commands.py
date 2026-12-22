"""Commands that tests put on PATH, and the processes they leave.

macOS inspects every new executable for about a quarter of a second when it first runs. All these
commands are links to one launcher, which runs the script saved beside the link.
"""
from pathlib import Path
import subprocess
import sys
import time

LAUNCHER = Path(__file__).with_name("fixtures") / "launch"


def script_of(path):
    return path.with_name(path.name + ".script")


def write_command(path, script):
    """Make `path` run a script with a first line naming its interpreter. Return the path."""
    script_of(path).write_text(script)
    path.unlink(missing_ok=True)
    path.symlink_to(LAUNCHER)
    return path


def write_python_command(path, script):
    return write_command(path, f"#!{sys.executable}\n{script}")


def wait_until_gone(pid):
    """Fail if a process that should have been stopped is still there after five seconds."""
    deadline = time.monotonic() + 5
    while subprocess.run(["ps", "-p", str(pid)], capture_output=True).returncode == 0:
        assert time.monotonic() < deadline, f"Process {pid} is still running."
        time.sleep(.02)
