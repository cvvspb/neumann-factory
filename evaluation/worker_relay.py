"""Launch the installed Codex worker with the evaluator's existing tool policy."""
from contextlib import contextmanager
import json
import os
import re
import stat
import subprocess
import sys
import threading


CLIENT = """import json
from pathlib import Path
import shutil
import sys
import time
import uuid

root = Path(__file__).resolve().parent
key = uuid.uuid4().hex
request = root / "requests" / key
pending = request.with_suffix(".tmp")
pending.write_text(json.dumps({"argv": sys.argv[1:], "prompt": sys.stdin.read()}))
pending.rename(request)
answer = root / "replies" / key
status = answer.with_suffix(".status")
while not status.is_file():
    time.sleep(0.05)
for suffix, stream in ((".stdout", sys.stdout.buffer), (".stderr", sys.stderr.buffer)):
    with answer.with_suffix(suffix).open("rb") as captured:
        shutil.copyfileobj(captured, stream)
sys.exit(int(status.read_text()))
"""
SESSION_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
REQUEST_ID = re.compile(r"[0-9a-f]{32}")
REQUEST_LIMIT = 1024 * 1024


def worker_arguments(request, selections):
    """Accept only the exact Factory worker CLI shape and a configured selection."""
    argv = request["argv"]
    prompt = request["prompt"]
    if not isinstance(argv, list) or not isinstance(prompt, str):
        raise ValueError("Invalid worker invocation")
    role_line = next(line for line in prompt.splitlines() if line.startswith("Factory role: "))
    role = role_line.removeprefix("Factory role: ")
    selected = selections[role]
    prefix = ["exec"]
    if argv[:2] == ["exec", "resume"] and len(argv) > 2:
        if not isinstance(argv[2], str) or not SESSION_ID.fullmatch(argv[2]):
            raise ValueError("Invalid worker session identity")
        prefix.extend(argv[1:3])
    tail = ["--json", "--model", selected["model"], "-c",
            "model_reasoning_effort=" + json.dumps(selected["effort"]), "-"]
    if argv != prefix + tail:
        raise ValueError("Worker arguments differ from the Factory launcher or saved selection")
    return prefix[1:], tail, prompt


def read_request(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("Worker request must be a regular file")
        raw = stream.read(REQUEST_LIMIT + 1)
    if len(raw) > REQUEST_LIMIT:
        raise ValueError("Worker request exceeds the size limit")
    data = json.loads(raw)
    if not isinstance(data, dict) or data.keys() != {"argv", "prompt"}:
        raise ValueError("Invalid worker request fields")
    return data


def launched_session(stdout):
    """Take the worker identity from the installed CLI's own event stream."""
    threads = []
    with stdout.open("rb") as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except ValueError:
                return None
            if not isinstance(event, dict):
                return None
            if event.get("type") == "thread.started":
                threads.append(event.get("thread_id"))
    if len(threads) == 1 and isinstance(threads[0], str) and SESSION_ID.fullmatch(threads[0]):
        return threads[0]
    return None


class WorkerRelay:
    def __init__(self, root, selections):
        self.directory = root / "workers"
        self.requests = self.directory / "requests"
        self.replies = self.directory / "replies"
        self.requests.mkdir(parents=True)
        self.replies.mkdir()
        script = self.directory / "codex"
        script.write_text(f"#!{sys.executable}\n" + CLIENT)
        script.chmod(0o755)
        self.selections = {name: selections[name] for name in ("builder", "verifier", "observer")}
        self.stop = threading.Event()
        self.sessions = set()

    def execute(self, request, codex, workspace, options, env):
        answer = self.replies / request.name
        resume = None
        with answer.with_suffix(".stdout").open("xb") as out, answer.with_suffix(".stderr").open("xb") as err:
            status = 2
            try:
                resume, settings, prompt = worker_arguments(read_request(request), self.selections)
                if resume and resume[1] not in self.sessions:
                    raise ValueError("Worker session was not opened by this attempt")
                command = [codex, "-a", "never", "exec", "--ignore-user-config", "--ignore-rules",
                           "-C", str(workspace), *options, *resume, *settings]
                status = subprocess.run(command, cwd=workspace, env=env, input=prompt.encode(),
                                        stdout=out, stderr=err, check=False).returncode
            except (OSError, ValueError, TypeError, KeyError, StopIteration) as exc:
                err.write(f"Worker launch refused: {exc}\n".encode())
        if resume == [] and status == 0:
            session = launched_session(answer.with_suffix(".stdout"))
            if session:
                self.sessions.add(session)
        pending = answer.with_suffix(".tmp")
        pending.write_text(str(status if status >= 0 else 128 - status))
        pending.rename(answer.with_suffix(".status"))

    def serve(self, codex, workspace, options, env):
        seen = set()
        while not self.stop.wait(0.05):
            for path in sorted(self.requests.iterdir()):
                if self.stop.is_set():
                    return
                if REQUEST_ID.fullmatch(path.name) and path.name not in seen:
                    seen.add(path.name)
                    self.execute(path, codex, workspace, options, env)

    @contextmanager
    def run(self, codex, workspace, options, env):
        thread = threading.Thread(target=self.serve, args=(codex, workspace, options, env), daemon=True)
        thread.start()
        try:
            yield
        finally:
            self.stop.set()
            thread.join(timeout=2)
