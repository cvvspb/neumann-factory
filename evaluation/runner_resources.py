"""Process and Docker ownership for one local delivery batch."""

from contextlib import ExitStack, contextmanager, nullcontext
from contextvars import ContextVar
import fcntl
import json
import os
import re
import select
import shutil
import signal
import subprocess
import threading
import time
import uuid


SETUP_SECONDS = 180
HANDOFF_FD_ENV = "NEUMANN_EVAL_HANDOFF_FD"
OWNERSHIP_LABEL = "org.neumann-factory.delivery.batch"
BATCH_ENV = "NEUMANN_EVAL_BATCH_ID"
PUBLIC_CHECK_ENV = "NEUMANN_EVAL_PUBLIC_CHECK"
ACTIVE_BATCH = ContextVar("active_delivery_batch", default=None)


class EvaluationError(Exception):
    pass


class Interrupted(EvaluationError):
    pass


EVALUATION_FAILURES = (OSError, EvaluationError, ValueError, subprocess.TimeoutExpired)


def require(condition, message):
    if not condition:
        raise EvaluationError(message)


def write_json(path, value):
    temporary = path.with_name("." + path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")
    temporary.replace(path)


def read_json(path):
    try:
        value = json.loads(path.read_bytes(), parse_constant=lambda value: None)
    except (OSError, ValueError) as exc:
        raise EvaluationError(f"Cannot read {path}: {exc}") from exc
    require(isinstance(value, dict), f"Expected a JSON object in {path}.")
    return value


def stop_group(pid):
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def group_is_live(pid):
    try:
        os.killpg(pid, 0)
    except ProcessLookupError:
        return False
    return True


@contextmanager
def worker(argv, **kwargs):
    """Preserve a worker's process group and lock until it is safe to clean up."""
    batch = ACTIVE_BATCH.get()
    if batch:
        batch.check_interrupted()
        kwargs["pass_fds"] = (*kwargs.get("pass_fds", ()), batch.lock_fd)
    with subprocess.Popen(argv, start_new_session=True, **kwargs) as process:
        record = batch.record_worker(process.pid) if batch else nullcontext()
        try:
            with record:
                try:
                    if batch:
                        batch.check_interrupted()
                    yield process
                finally:
                    stop_group(process.pid)
                    process.wait()
        except BaseException:
            if process.returncode is None:
                stop_group(process.pid)
                process.wait()
            raise


def wait_until_finished(operation, timeout):
    batch = ACTIVE_BATCH.get()
    if not batch:
        return operation(timeout)
    deadline = time.monotonic() + timeout
    while True:
        batch.check_interrupted()
        try:
            return operation(max(0, min(0.1, deadline - time.monotonic())))
        except subprocess.TimeoutExpired:
            if time.monotonic() >= deadline:
                raise


def run(argv, *, timeout, input=None, env=None):
    with worker(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL) as process:
        def communicate(seconds):
            nonlocal input
            data, input = input, None
            return process.communicate(data, timeout=seconds)

        stdout, stderr = wait_until_finished(communicate, timeout)
        if batch := ACTIVE_BATCH.get():
            batch.check_interrupted()
        return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)


def docker_owner(batch_id):
    require(isinstance(batch_id, str) and re.fullmatch(r"[0-9a-f]{32}", batch_id),
            "Invalid delivery batch identity.")
    return f"{OWNERSHIP_LABEL}={batch_id}"


def remove_container(name):
    try:
        subprocess.run(["docker", "rm", "--force", name], capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        pass  # Batch cleanup verifies ownership and removal after all workers return.


class Batch:
    def __init__(self, folder, *, recover=False):
        self.folder = folder
        self.scratch = folder / ".scratch"
        self.recover = recover
        self.interrupted = None
        self.stopping = False
        self.groups = self.scratch / ".worker-groups"
        self.lock_fd = None
        self._workers_lock = threading.Lock()
        self._workers = set()

    def __enter__(self):
        if not self.recover:
            self.folder.mkdir(mode=0o700)
        flags = os.O_RDWR | os.O_NOFOLLOW
        if not self.recover:
            flags |= os.O_CREAT | os.O_EXCL
        fd = os.open(self.folder / ".batch.lock", flags, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise EvaluationError(
                    f"Batch {self.folder} is active or still has a running worker."
                ) from exc
            if self.recover:
                self.id = read_json(self.folder / "batch-state.json").get("batch_id")
                docker_owner(self.id)
            else:
                self.id = uuid.uuid4().hex
                write_json(self.folder / "batch-state.json", {"batch_id": self.id})
                self.scratch.mkdir(mode=0o700)
                self.groups.mkdir(mode=0o700)
        except BaseException:
            os.close(fd)
            raise
        self.lock_fd = fd
        return self

    def __exit__(self, *_):
        os.close(self.lock_fd)
        self.lock_fd = None

    @contextmanager
    def activate(self):
        token = ACTIVE_BATCH.set(self)
        try:
            yield
        finally:
            ACTIVE_BATCH.reset(token)

    @contextmanager
    def handle_signals(self):
        def interrupt(number, _):
            self.interrupted = self.interrupted or number

        previous = {number: signal.signal(number, interrupt)
                    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        try:
            yield
        finally:
            for number, handler in previous.items():
                signal.signal(number, handler)

    def check_interrupted(self):
        if self.interrupted:
            raise Interrupted(f"Batch interrupted by {signal.Signals(self.interrupted).name}.")
        if self.stopping:
            raise Interrupted("Batch stopped before all work completed.")

    def stop_workers(self):
        for pid in self.worker_groups():
            stop_group(pid)

    def worker_groups(self):
        with self._workers_lock:
            return tuple(self._workers)

    @contextmanager
    def record_worker(self, pid):
        marker = self.groups / str(pid)
        with self._workers_lock:
            marker.touch(exist_ok=False)
            self._workers.add(pid)
        try:
            yield
        finally:
            with self._workers_lock:
                self._workers.discard(pid)
                if not group_is_live(pid):
                    marker.unlink()

    def remaining_groups(self):
        if not self.groups.exists():
            return []
        deadline = time.monotonic() + 1
        while True:
            live = []
            for marker in self.groups.iterdir():
                require(re.fullmatch(r"[1-9][0-9]*", marker.name), "Invalid saved worker group.")
                if group_is_live(int(marker.name)):
                    live.append(marker.name)
                else:
                    marker.unlink()
            if not live or time.monotonic() >= deadline:
                return live
            time.sleep(0.05)

    def containers(self):
        command = ["docker", "ps", "-aq", "--no-trunc", "--filter",
                   "label=" + docker_owner(self.id)]
        result = subprocess.run(command, capture_output=True, timeout=15, check=False, text=True)
        require(result.returncode == 0,
                "Cannot list batch-owned containers: " + result.stderr.strip())
        names = result.stdout.split()
        require(all(re.fullmatch(r"[0-9a-f]{64}", name) for name in names),
                "Docker returned invalid container IDs while listing the batch.")
        return names

    def cleanup(self):
        remaining = None
        groups = None
        error = None
        try:
            require(not self.worker_groups(), "Batch still has running workers.")
            groups = self.remaining_groups()
            require(not groups, "Cannot confirm stopped worker groups: " + ", ".join(groups))
            remaining = self.containers()
            for name in remaining:
                remove_container(name)
            if remaining:
                remaining = self.containers()
            require(not remaining, "Batch-owned Docker containers remain.")
            if self.scratch.exists() or self.scratch.is_symlink():
                shutil.rmtree(self.scratch)
        except EVALUATION_FAILURES as exc:
            error = str(exc)
        result = {
            "batch_id": self.id, "status": "pending" if error else "complete",
            "error": error, "containers_remaining": remaining, "worker_groups_remaining": groups,
            "scratch_retained": self.scratch.exists() or self.scratch.is_symlink(),
        }
        write_json(self.folder / "cleanup.json", result)
        return result


def wait_for_handoff(fd, dispatched):
    deadline = dispatched + SETUP_SECONDS
    while True:
        batch = ACTIVE_BATCH.get()
        if batch:
            batch.check_interrupted()
        remaining = deadline - time.monotonic()
        require(remaining > 0, "Bundled Codex driver timed out before handing off the brief.")
        readable, _, _ = select.select([fd], [], [], min(0.1, remaining))
        if readable:
            break
    timestamp = os.read(fd, 9)
    require(timestamp, "Bundled Codex driver exited without acknowledging the brief handoff.")
    started = int.from_bytes(timestamp, "big") / 1_000_000_000
    require(len(timestamp) == 8 and dispatched <= started <= min(deadline, time.monotonic()),
            "Bundled Codex driver sent an invalid brief handoff timestamp.")
    return started


def capture(argv, folder, basename, timeout, cwd=None, *, brief_handoff=False, env=None):
    """Record process evidence outside any path supplied to the driver."""
    stdout = folder / (basename + ".stdout")
    stderr = folder / (basename + ".stderr")
    status = {"exit_code": None, "timed_out": False, "error": None}
    with stdout.open("wb") as out, stderr.open("wb") as err, ExitStack() as handoff:
        dispatched = time.monotonic()
        started = None if brief_handoff else dispatched
        try:
            launch = {"env": os.environ | (env or {})}
            if brief_handoff:
                read_fd, write_fd = os.pipe()
                handoff.callback(os.close, read_fd)
                writer = handoff.enter_context(os.fdopen(write_fd, "wb"))
                launch["pass_fds"] = (write_fd,)
                launch["env"][HANDOFF_FD_ENV] = str(write_fd)
            with worker(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                        **launch) as process:
                if brief_handoff:
                    writer.close()
                    started = wait_for_handoff(read_fd, dispatched)
                status["exit_code"] = wait_until_finished(
                    process.wait, max(0, started + timeout - time.monotonic()))
            if batch := ACTIVE_BATCH.get():
                batch.check_interrupted()
        except subprocess.TimeoutExpired:
            status["timed_out"] = True
        except Interrupted:
            status["interrupted"] = True
        except (OSError, EvaluationError) as exc:
            status["error"] = str(exc)
    ended = time.monotonic()
    status.update(argv=argv, dispatch_monotonic=dispatched,
                  start_monotonic=started, end_monotonic=ended)
    status["elapsed_seconds"] = None if started is None else round(ended - started, 3)
    if brief_handoff:
        status["dispatch_elapsed_seconds"] = round(ended - dispatched, 3)
    return status


def bind(source, target, readonly=True):
    require("," not in str(source), f"Docker bind source may not contain a comma: {source}")
    suffix = ",readonly" if readonly else ""
    return ["--mount", f"type=bind,source={source},target={target}{suffix}"]


def docker(case, folder, basename, script, mounts, timeout, *args, as_host_user=False, native=False):
    batch = ACTIVE_BATCH.get()
    name = "neumann-delivery-" + uuid.uuid4().hex
    argv = ["docker", "run", "--rm", "--name", name, "--label", docker_owner(batch.id),
            "--pull", "never",
            "--network", "none", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--platform", case.platform, "--entrypoint", "/bin/sh",
            *mounts]
    if native:
        argv.extend(["-e", "GIT_TERMINAL_PROMPT=0"])
    else:
        argv.extend([
            "-e", "HOME=/tmp", "-e", "GIT_CONFIG_NOSYSTEM=1", "-e", "GIT_CONFIG_GLOBAL=/tmp/eval-gitconfig",
            "-e", "GIT_TERMINAL_PROMPT=0", "-e", "PYTHONDONTWRITEBYTECODE=1",
            "-e", "PYTHONHASHSEED=0", "-e", "TZ=UTC", *bind(case.source, "/target-source"),
        ])
    if as_host_user:
        argv.extend(["--user", f"{os.getuid()}:{os.getgid()}"])
    image = case.image_pin if getattr(case, "scored", False) else case.image
    argv.extend([image, "-eu", "-c", script, "delivery-evaluation", *args])
    try:
        return capture(argv, folder, basename, timeout)
    finally:
        if not batch.interrupted:
            remove_container(name)
