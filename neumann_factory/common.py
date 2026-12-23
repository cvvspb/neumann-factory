"""Shared values and the file, process and Git operations behind the Factory commands."""
import calendar
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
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
WORKER_RUN_ENV = "NEUMANN_FACTORY_WORKER_RUN"
TERMINAL = {"complete", "cancelled"}


class Refused(Exception):
    """State a problem. The remedy is only for the caller, so it never reaches a saved record."""

    def __init__(self, problem, remedy=None):
        super().__init__(problem)
        self.remedy = remedy


PROBLEMS = (OSError, ValueError, KeyError, TypeError, AttributeError, Refused)  # What reading a damaged file can raise.


def require(condition, problem, remedy=None):
    if not condition:
        raise Refused(problem, remedy)


def explain(error):
    """Return the problem and any remedy for the caller of a refused command."""
    remedy = getattr(error, "remedy", None)
    return f"{error} {remedy}" if remedy else str(error)


@dataclass(frozen=True)
class RunFacts:
    """What a run fixes at start. Every module judges against the same values."""
    run_id: str
    project_id: str
    checkout_root: str
    created_at: str
    framework_revision: str
    starting_commit: str
    role_settings: dict


@dataclass(frozen=True)
class Progress:
    """Where a run stands now. Run builds a fresh view for each question."""
    phase: str
    candidate: dict | None
    last_integration: int           # its number, or 0 before the first
    assignment: dict
    config: dict                    # the project configuration in use
    configuration_changes: tuple    # what integration adopted after the start
    agreement: tuple                # the original assignment, then each amendment

    @property
    def integration(self):
        """Return the number of the pinned integration, or None without a pin."""
        return self.last_integration if self.candidate else None

    @property
    def required_check_ids(self):
        return tuple(sorted(check["id"] for check in self.config["checks"]))


def require_record(condition, directory, problem):
    """Refuse a saved section that its owner cannot interpret."""
    require(condition, f"Incomplete or invalid run record: {directory / 'run.json'} ({problem})")


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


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
    # Without optional locks, reading the status leaves the index alone while another command uses it.
    result = subprocess.run(["git", "--no-optional-locks", "-C", str(root), *args], input=stdin, capture_output=True)
    if ok and result.returncode:
        # Some commands explain a failure on standard output, such as commit, or not at all.
        detail = (result.stderr or result.stdout).decode(errors="replace").strip()
        raise Refused(detail or f"git {' '.join(map(str, args))} failed.")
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


@contextmanager
def hold_lock(path, busy):
    """Hold an exclusive lock. A process that inherits it or signed it keeps it held after this one ends."""
    with path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused(busy)
        require(not _signer_lives(path), busy)
        yield lock.fileno()


def sign_locks(descriptors):
    """Return a `preexec_fn` that writes the new process's ID into the locks it inherits.

    It runs before the program does. A program that closes its descriptors gives up the lock, and
    the ID still shows that it runs.
    """
    def sign():
        for descriptor in descriptors:
            os.ftruncate(descriptor, 0)
            os.write(descriptor, str(os.getpid()).encode())
    return sign


def read_signer(path):
    """Return the ID of the last process that signed the lock, or None."""
    try:
        return int(path.read_bytes())
    except (OSError, ValueError):
        return None


def _signer_lives(path):
    """Say if the process that signed the lock, or the rest of the group it led, is alive.

    The system gives its ID to no new process while either exists. A process with the ID that started
    after the signature is other work.
    """
    signer = read_signer(path)
    if signer is None:
        return False
    try:
        os.kill(signer, 0)
    except PermissionError:
        return False
    except ProcessLookupError:
        try:
            os.killpg(signer, 0)
            return True
        except (ProcessLookupError, PermissionError):
            return False
    try:
        listed = subprocess.run(["ps", "-o", "lstart=", "-p", str(signer)], capture_output=True, text=True, timeout=10,
                                env={**os.environ, "LC_ALL": "C", "TZ": "UTC"}).stdout
        started = calendar.timegm(time.strptime(listed.strip(), "%a %b %d %H:%M:%S %Y"))
    except (OSError, ValueError, subprocess.SubprocessError):
        return True  # Without a start time, nothing shows that the process is other work.
    # The start time has whole seconds and can be off by one.
    return started <= path.stat().st_mtime + 1


def is_held(path):
    """Say if a process still holds the lock or signed it and runs. A lock that was never created has no holder.

    The shared lock lets two commands look at once without either taking the other for the holder.
    """
    if not path.is_file():
        return False
    with path.open("rb") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return _signer_lives(path)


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
