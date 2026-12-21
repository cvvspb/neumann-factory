"""Shared values and the file, process and Git operations behind the Factory commands."""
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time
import uuid

FACTORY_ROOT = Path(__file__).resolve().parents[1]
FEEDBACK_CHAT_ENV = "NEUMANN_FACTORY_FEEDBACK_CHAT"
RUNTIME_IDENTITY_ENV = ("CODEX_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID")
TERMINAL = {"complete", "cancelled"}


class Refused(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Refused(message)


@dataclass(frozen=True)
class RunFacts:
    """What a run fixes at start. Every module judges against the same values."""
    run_id: str
    project_id: str
    checkout_root: str
    created_at: str
    framework_revision: str
    starting_commit: str
    config: dict
    required_check_ids: tuple
    role_settings: dict
    original_assignment: dict


@dataclass(frozen=True)
class Progress:
    """Where a run stands now. Run builds a fresh view for each question."""
    phase: str
    candidate: dict | None
    accepted_input_fingerprint: str
    assignment: dict
    integration: int


def require_record(condition, directory, problem):
    """Refuse a saved section that its owner cannot interpret."""
    require(condition, f"Incomplete or invalid run record: {directory / 'run.json'} ({problem})")


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def _environment_uuid(key):
    raw = os.environ.get(key, "")
    try:
        normalized = str(uuid.UUID(raw))
    except ValueError:
        return None
    return normalized if normalized == raw.lower() else None


def runtime_identity():
    """Return the unambiguous runtime, session and thread from native identifiers."""
    codex_session, codex_thread, claude_session = map(_environment_uuid, RUNTIME_IDENTITY_ENV)
    if claude_session and not (codex_session or codex_thread):
        return "claude-code", claude_session, None
    if not claude_session and (codex_session or codex_thread):
        return "codex", codex_session, codex_thread
    return None, None, None


def session_identity(value):
    """Group alternate spellings of the same UUID without folding opaque runtime IDs."""
    try:
        return uuid.UUID(value)
    except ValueError:
        return value


def slug(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", value),
            "IDs must be 1–80 letters, digits, underscores or hyphens.")
    return value


def local(root, relative):
    """Refuse escape paths and symlinks, including intermediate components."""
    p = Path(relative)
    require(str(relative) and not p.is_absolute() and ".." not in p.parts,
            "Expected a project-relative path: " + str(relative))
    cursor = root
    for part in p.parts:
        cursor = cursor / part
        require(not cursor.is_symlink(), "Symlink is not a managed path: " + str(cursor))
    return cursor


def git(root, *args, ok=True, stdin=None):
    result = subprocess.run(["git", "-C", str(root), *args], input=stdin, capture_output=True)
    if ok:
        require(result.returncode == 0, result.stderr.decode(errors="replace").strip())
    return result


def checkout(path):
    """Discover the current worktree or verify an explicitly named root."""
    start = Path.cwd() if path is None else Path(path).resolve(strict=True)
    output = git(start, "rev-parse", "--show-toplevel").stdout
    root = Path(os.fsdecode(output.removesuffix(b"\n"))).resolve()
    require(path is None or start == root, f"Expected a Git checkout root: {start}")
    return root


def atomic(path, data):
    require(not path.is_symlink(), "Refusing to replace a symlink: " + str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".save-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def read_json(path):
    return json.loads(path.read_bytes())


def read_intact(run, artifact):
    """Return the verified bytes of a managed regular file, or None."""
    try:
        path = local(run, artifact["path"])
        if not path.is_file():
            return None
        data = path.read_bytes()
        return data if digest(data) == artifact["sha256"] else None
    except (OSError, Refused, ValueError):
        return None


def intact(run, artifact):
    return read_intact(run, artifact) is not None


def _signal_group(process, sig):
    """Signal a process group, allowing for macOS, which denies it while every member awaits collection."""
    deadline = time.monotonic() + 1
    while True:
        process.poll()
        try:
            return os.killpg(process.pid, sig)
        except ProcessLookupError:
            return None
        except PermissionError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.01)


def stop_group(process):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        _signal_group(process, sig)
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            pass
    process.wait(timeout=1)
