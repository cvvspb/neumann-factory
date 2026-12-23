"""Shared fixtures for tests that run the Factory CLI in temporary Git checkouts."""
from contextlib import redirect_stderr, redirect_stdout
import fcntl
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from textwrap import dedent
import time
import unittest
from unittest.mock import patch

from commands import write_python_command
from neumann_factory.run import Run
from run_records import seal

SOURCE = Path(__file__).resolve().parents[1]
VERSION_POLICY_KEY = "neumannFactory.versionPolicy"
STANDALONE_ROLES = ("explorer", "architect", "observer")
RUNTIME_IDENTITY_ENV = ("CODEX_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID")


def load_cli():
    """Load the CLI script of this checkout as a module."""
    loader = SourceFileLoader("factory_cli", str(SOURCE / "neumann-factory"))
    module = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


CLI = load_cli()


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True).stdout.decode().strip()


def make_repo(root):
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.name", "Fixture")
    git(root, "config", "user.email", "fixture@example.invalid")
    git(root, "config", "commit.gpgsign", "false")


def commit(root):
    git(root, "add", ".")
    git(root, "commit", "-qm", "fixture candidate")


def plant_stray_modules(*folders):
    """Put a file named like each standard-library module in the folders. Importing any of them ends the process."""
    for folder in folders:
        for name in sys.stdlib_module_names - set(sys.builtin_module_names):
            (folder / f"{name}.py").write_text("import os\nos.write(2, b'A stray module ran.')\nos._exit(99)\n")


def name_factory_folder(factory, folder):
    """Yield each environment, with a working folder, that puts the Factory folder on Python's search path.

    The folder gets stray modules that Python itself does not need before the command starts.
    """
    for name in ("argparse", "json", "subprocess", "hashlib"):
        (factory / f"{name}.py").write_text("import os\nos.write(2, b'A stray module ran.')\nos._exit(99)\n")
    paths = [(".", factory), (os.path.relpath(factory, folder), folder),
             (os.pathsep.join((str(factory / "missing"), str(factory))), folder)]
    if (other_case := factory.with_name(factory.name.swapcase())).is_dir():     # The file system ignores case.
        paths.append((str(other_case), folder))
    for path, cwd in paths:
        for safe in ({}, {"PYTHONSAFEPATH": "1"}):
            yield {"PYTHONPATH": path, **safe}, cwd


def plant_other_package(folder):
    """Return a search path entry holding a different neumann_factory package, which fails to import."""
    package = folder / "elsewhere/neumann_factory"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("raise SystemExit('Another package was loaded.')\n")
    return str(package.parent)


def read_run(directory):
    """Read a saved run as one mapping. The section names are only spelled out here."""
    record = json.loads((directory / "run.json").read_bytes())
    return {**record["run"], **record["evidence"], **record["sessions"]}


def run_record(state):
    """Return a mapping from read_run to its owned sections, ready to write with a matching hash."""
    evidence, sessions = ({key: state[key] for key in keys if key in state}
                          for keys in (("checks", "alterations"), ("coordinators", "invocations")))
    run = {key: value for key, value in state.items() if key not in evidence.keys() | sessions.keys()}
    return seal({"run": run, "evidence": evidence, "sessions": sessions})


def registered_reports(state):
    """Return each registered report of a mapping from read_run, with the invocation that wrote it."""
    return [{**item["settlement"]["report"], "invocation_id": item["id"]} for item in state["invocations"]
            if item.get("settlement", {}).get("outcome") == "registered"]


class FactoryCase(unittest.TestCase):
    """Drive the real CLI against a disposable copy of an attached project."""

    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix="factory-definitions-")
        cls.addClassCleanup(temp.cleanup)
        area = Path(temp.name)
        cls.framework = area / "framework"
        cls.project_seed = area / "project"
        with cls.isolated_home(area / "home"):
            make_repo(cls.framework)
            for name in ("neumann-factory", "AGENTS.md"):
                shutil.copyfile(SOURCE / name, cls.framework / name)
            for folder in ("roles", "workflows", "tools", "neumann_factory"):
                shutil.copytree(SOURCE / folder, cls.framework / folder,
                                ignore=shutil.ignore_patterns("__pycache__"))
            commit(cls.framework)

            root = cls.project_seed
            make_repo(root)
            (root / "requirements.md").write_text("R1: a bounded verified change.\n")
            (root / "AGENTS.md").write_text("Preserve unrelated work.\n")
            (root / ".gitignore").write_text("keep-this-entry\n__pycache__/\n")
            (root / "code.py").write_text("print('candidate')\n")
            config_path = root / ".agent/project.json"
            config_path.parent.mkdir()
            config = {"project_id": "fixture-one",
                      "framework_ref": git(cls.framework, "rev-parse", "HEAD"),
                      "documents": ["requirements.md"],
                      "checks": [{"id": "unit", "argv": [sys.executable, "-B", "-c", "print('captured')"]}]}
            config_path.write_text(json.dumps(config))
            # Attach a clean project once through the real CLI. Each test copies
            # the entire repository, including the Git index and object store.
            json.loads(subprocess.check_output([sys.executable, str(cls.framework / "neumann-factory"),
                                                "--project", str(root), "init"]))
            commit(root)

    @staticmethod
    def isolated_home(home):
        home.mkdir()
        env = {key: value for key, value in os.environ.items() if key not in RUNTIME_IDENTITY_ENV}
        for name in ("CLAUDE_CODE_SAFE_MODE", "CODEX_HOME"):     # No test reads this computer's Codex session logs.
            env.pop(name, None)
        return patch.dict(os.environ, {**env, "HOME": str(home)}, clear=True)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="factory-risk-")
        self.addCleanup(temp.cleanup)
        self.area = Path(temp.name)
        home = self.area / "home"
        isolated = self.isolated_home(home)
        isolated.start()
        self.addCleanup(isolated.stop)
        # Tests that call the package directly load it from this checkout, which can hold uncommitted work.
        direct = patch("neumann_factory.project._committed_files", return_value=None)
        direct.start()
        self.addCleanup(direct.stop)
        self.user_defaults = home / ".config/neumann-factory/role-defaults.json"
        self.root = shutil.copytree(self.project_seed, self.area / "project")
        self.assignment = self.area / "assignment.md"
        self.assignment.write_text("Implement R1 in code.py; no external actions. Next: builder.\n")
        self.config_path = self.root / ".agent/project.json"
        self.config = json.loads(self.config_path.read_bytes())
        self.runs = self.root / ".agent/runs"

    def call(self, *args, expected=0, root=None):
        """Run a CLI command, inside this process unless the test has a Factory checkout of its own."""
        args = ("--project", str(root or self.root), *args)
        if self.framework != type(self).framework:
            return self.invoke(*args, expected=expected)
        return self.answer(self.run_here(args), expected)

    def run_here(self, args, env=None):
        """Run the CLI inside this process with the fixture's Factory checkout."""
        argv, out, err = ["neumann-factory", *args], io.StringIO(), io.StringIO()
        mask = os.umask(0o022)
        try:
            with patch.object(sys, "argv", argv), patch.object(CLI, "FACTORY_ROOT", self.framework), \
                    patch.dict(os.environ, env or {}, clear=env is not None), \
                    redirect_stdout(out), redirect_stderr(err):
                try:
                    status = CLI.main()
                except SystemExit as stopped:
                    status = stopped.code
        finally:
            os.umask(mask)
        return subprocess.CompletedProcess(argv, status, out.getvalue(), err.getvalue())

    def invoke(self, *args, cwd=None, expected=0):
        """Run a CLI command from the fixture's own Factory checkout, as a user does."""
        process = subprocess.run([sys.executable, str(self.framework / "neumann-factory"), *args],
                                 cwd=cwd, capture_output=True, text=True)
        return self.answer(process, expected)

    def answer(self, process, expected):
        self.assertEqual(process.returncode, expected, process.stdout + process.stderr)
        return json.loads(process.stdout) if expected == 0 else process

    def state(self):
        return read_run(self.directory)

    def counting_checks(self):
        """Say for each saved check, in order, if the Factory counts it now."""
        results = Run.read(self.root.resolve(), self.run_id).captured.current_checks.values()
        counting = {result["id"] for result in results if result["eligible"]}
        return [check["id"] in counting for check in self.state()["checks"]]

    def counting_review(self):
        """Return the report ID of the review that lets the run complete now, or None."""
        run = Run.read(self.root.resolve(), self.run_id)
        return None if run.completion.problem else run.sessions.summary().latest("verifier")["report_id"]

    @property
    def directory(self):
        return self.runs / self.run_id

    def start_args(self):
        return ("start", str(self.assignment))

    def create_run(self, *extra):
        result = self.call(*self.start_args(), *extra)
        self.run_id = result["run_id"]
        return result

    def start(self, *extra):
        self.create_run(*extra)
        self.call("integrate")

    def report(self, *, expected=0, **overrides):
        self.fixture_executable("claude")
        process = self.dispatch("--role", "verifier", expected=expected,
                                env=self.worker_env(FACTORY_FIXTURE_REPORT_FIELDS=json.dumps(overrides)))
        return json.loads(process.stdout) if expected == 0 else process

    def worker_env(self, **extra):
        return dict(os.environ, PATH=str(self.area) + os.pathsep + os.environ["PATH"],
                    **({"FACTORY_FIXTURE_EXIT": "0"} | extra))

    def role_file(self, roles, name="role-overrides.json"):
        path = self.area / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"roles": roles}))
        return str(path)

    def start_settings(self, overrides):
        return "--overrides", self.role_file(overrides)

    def project_roles(self, roles):
        path = self.root / ".agent/project.json"
        config = json.loads(path.read_text())
        config["roles"] = roles
        path.write_text(json.dumps(config))
        commit(self.root)

    def release_checkout_lock(self):
        """End the hold that FACTORY_HOLD_LOCK put on the checkout lock when the worker returned."""
        release = self.area / "release-lock"
        release.touch()
        deadline = time.monotonic() + 5
        with (self.runs / ".coordinator.lock").open("a") as lock:
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.01)
        release.unlink()

    def fixture_executable(self, name, before="", after=""):
        """Put a fixture on PATH, with extra code that runs before or after its own."""
        body = (SOURCE / f"tests/fixtures/{name}.py").read_text()
        return write_python_command(self.area / name, "\n".join((dedent(before), body, dedent(after))))

    def copy_helper(self, directory):
        directory.mkdir(exist_ok=True)
        shutil.copytree(SOURCE / "neumann_factory", directory / "neumann_factory")
        return shutil.copyfile(SOURCE / "neumann-factory", directory / "neumann-factory")

    def dispatch(self, *args, expected, helper=None, cwd=None, env=None):
        args = ("--project", str(self.root), "dispatch", *args)
        if helper or cwd or self.framework != type(self).framework:
            process = subprocess.run([sys.executable, str(helper or self.framework / "neumann-factory"), *args],
                                     cwd=cwd, env=env, capture_output=True, text=True, timeout=20)
        else:
            process = self.run_here(args, env)
        self.assertEqual(process.returncode, expected, process.stdout + process.stderr)
        return process
