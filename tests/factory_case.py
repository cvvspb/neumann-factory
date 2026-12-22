"""Shared fixtures for tests that run the Factory CLI in temporary Git checkouts."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1]
VERSION_POLICY_KEY = "neumannFactory.versionPolicy"
STANDALONE_ROLES = ("explorer", "architect")
RUNTIME_IDENTITY_ENV = ("CODEX_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID")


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
    """Return a mapping from read_run to its owned sections, ready to write."""
    evidence, sessions = ({key: state[key] for key in keys if key in state}
                          for keys in (("checks", "reports", "review"), ("coordinators", "invocations")))
    run = {key: value for key, value in state.items() if key not in evidence.keys() | sessions.keys()}
    return json.dumps({"run": run, "evidence": evidence, "sessions": sessions})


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
            for folder in ("roles", "workflows", "tracing", "neumann_factory"):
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
        env.pop("CLAUDE_CODE_SAFE_MODE", None)
        return patch.dict(os.environ, {**env, "HOME": str(home)}, clear=True)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="factory-risk-")
        self.addCleanup(temp.cleanup)
        self.area = Path(temp.name)
        home = self.area / "home"
        isolated = self.isolated_home(home)
        isolated.start()
        self.addCleanup(isolated.stop)
        self.user_defaults = home / ".config/neumann-factory/role-defaults.json"
        self.root = shutil.copytree(self.project_seed, self.area / "project")
        self.assignment = self.area / "assignment.md"
        self.assignment.write_text("Implement R1 in code.py; no external actions. Next: builder.\n")
        self.config_path = self.root / ".agent/project.json"
        self.config = json.loads(self.config_path.read_bytes())
        self.runs = self.root / ".agent/runs"

    def call(self, *args, expected=0, root=None):
        return self.invoke("--project", str(root or self.root), *args, expected=expected)

    def invoke(self, *args, cwd=None, expected=0):
        process = subprocess.run([sys.executable, str(self.framework / "neumann-factory"), *args],
                                 cwd=cwd, capture_output=True, text=True)
        self.assertEqual(process.returncode, expected, process.stdout + process.stderr)
        return json.loads(process.stdout) if expected == 0 else process

    def state(self):
        return read_run(self.directory)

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

    def assert_next_action(self, expected, *, result=None):
        record = self.directory / "run.json"
        before = record.read_bytes()
        saved = self.state()["next_action"]
        self.assertIn(expected, saved)
        if result is not None:
            self.assertEqual(result["next_action"], saved)
        handoff = self.directory / "handoff.md"
        self.assertIn("\n" + saved + "\n", handoff.read_text())
        if self.state()["phase"] in {"complete", "cancelled"}:
            self.assertIn("No active run", self.call("resume", expected=2).stderr)
        else:
            self.assertEqual(self.call("resume")["next_action"], saved)
        self.assertIn("\n" + saved + "\n", handoff.read_text())
        self.assertEqual(record.read_bytes(), before)
        return saved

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

    def hold_checkout_lock_on_return(self, executable):
        text = executable.read_text()
        # Keep the checkout lock held briefly after the worker exits, so capture succeeds
        # but automatic reconciliation cannot write. All activity is in the fixture.
        executable.write_text(text.replace("sys.exit(int(os.environ", r"""if os.environ.get("FACTORY_HOLD_LOCK"):
    import subprocess
    code = (
        "import fcntl, sys, time; lock=open(sys.argv[1], 'a'); "
        "fcntl.flock(lock, fcntl.LOCK_EX); print('locked', flush=True); time.sleep(1)"
    )
    locker = subprocess.Popen([sys.executable, "-c", code, ".agent/runs/.coordinator.lock"],
                              stdout=subprocess.PIPE)
    assert locker.stdout.readline() == b"locked\n"
sys.exit(int(os.environ"""))

    def wait_for_fixture_lock(self):
        deadline = time.monotonic() + 5
        with (self.runs / ".coordinator.lock").open("a") as lock:
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return
                except BlockingIOError:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.05)

    def fixture_executable(self, name):
        executable = self.area / name
        executable.write_text(f"#!{sys.executable}\n" + (SOURCE / f"tests/fixtures/{name}.py").read_text())
        executable.chmod(0o700)
        return executable

    def copy_helper(self, directory):
        directory.mkdir(exist_ok=True)
        shutil.copytree(SOURCE / "neumann_factory", directory / "neumann_factory")
        return shutil.copyfile(SOURCE / "neumann-factory", directory / "neumann-factory")

    def dispatch(self, *args, expected, helper=None, cwd=None, env=None):
        process = subprocess.run([sys.executable, str(helper or self.framework / "neumann-factory"),
                                  "--project", str(self.root), "dispatch", *args],
                                 cwd=cwd, env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(process.returncode, expected, process.stdout + process.stderr)
        return process
