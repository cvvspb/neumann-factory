"""Offline checks for the Harbor tasks, revision export and round command."""
import asyncio
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from evaluation.export_factory import export
from evaluation.round import public_check

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / "evaluation/tasks"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args])


class CodexStub:
    async def install(self, environment):
        pass

    async def exec_as_root(self, environment, command):
        pass

    def __init__(self, model_name, reasoning_effort, roles, config):
        self.model_name = model_name
        self.options = SimpleNamespace(reasoning_effort=reasoning_effort, roles=roles, factory="factory")


def factory_launcher():
    modules = {
        "harbor.agents.installed.codex": SimpleNamespace(Codex=CodexStub, CodexOptions=object),
        "harbor.models.agent.context": SimpleNamespace(ModelUsage=object),
    }
    with patch.dict(sys.modules, modules):
        return runpy.run_path(str(ROOT / "evaluation/factory_agent.py"))["Factory"]


class EvaluationTests(unittest.TestCase):
    def test_launch_settings(self):
        Factory = factory_launcher()
        workers = {role: {"runtime": "codex", "model": "gpt-6.2-sol", "effort": "high"}
                   for role in ("builder", "verifier")}
        coordinator = {"runtime": "codex", "model": "gpt-6.1-terra", "effort": "medium"}
        roles = {**workers, "coordinator": coordinator}
        model = "openai/" + coordinator["model"]
        for choice, effort, settings in [
            (None, "medium", workers),
            ("openai/", "medium", workers),
            (model, None, workers),
            (model, "high", roles),
        ]:
            with self.subTest(choice=choice, effort=effort), self.assertRaises(ValueError):
                Factory(choice, effort, settings)
        self.assertEqual(Factory(model, "medium", roles)._workers, workers)

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            overrides = root / "overrides.json"

            async def upload(source, target):
                self.assertEqual(target, "/opt/factory-overrides.json")
                overrides.write_bytes(source.read_bytes())

            agent = Factory(model, "medium", workers)
            asyncio.run(agent.install(SimpleNamespace(upload_dir=AsyncMock(), upload_file=upload)))
            factory = root / "factory"
            export(ROOT, "HEAD", factory)
            project = root / "project"
            git(ROOT, "init", "-q", str(project))
            git(project, "config", "user.name", "Evaluation")
            git(project, "config", "user.email", "evaluation@localhost")
            (project / ".agent").mkdir()
            (project / ".agent/project.json").write_text(json.dumps({
                "project_id": "evaluation", "documents": ["brief.md"],
                "checks": [{"id": "public", "argv": ["git", "status"]}]}))
            (project / "brief.md").write_text("Example")
            cli = factory / "neumann-factory"
            subprocess.check_output([cli, "init"], cwd=project)
            git(project, "add", "-f", ".agent/project.json", "brief.md", ".gitignore")
            git(project, "commit", "-qm", "Attach the Factory")
            subprocess.check_output([cli, "start", "brief.md", "--overrides", overrides], cwd=project)
            run = json.loads(next(project.glob(".agent/runs/*/run.json")).read_text())
            self.assertEqual(run["sessions"]["coordinators"][0]["requested"], coordinator)
            for role, expected in roles.items():
                saved = run["run"]["role_settings"][role]
                self.assertEqual({key: saved[key] for key in expected}, expected)
                self.assertEqual(set(saved["sources"].values()), {"caller"})

    def test_export(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "factory"
            commit = git(ROOT, "rev-parse", "HEAD").decode().strip()
            self.assertEqual(export(ROOT, "HEAD", target), commit)
            self.assertEqual(git(target, "rev-parse", "HEAD").decode().strip(), commit)
            project = Path(folder) / "project"
            git(ROOT, "init", "-q", str(project))
            (project / ".agent").mkdir()
            (project / ".agent/project.json").write_text(json.dumps({
                "project_id": "fixture", "documents": ["brief.md"],
                "checks": [{"id": "public", "argv": ["git", "status"]}]}))
            (project / "brief.md").write_text("Example")
            subprocess.run([target / "neumann-factory", "init"], cwd=project, check=True, stdout=subprocess.PIPE)
            self.assertEqual(json.loads((project / ".agent/project.json").read_text())["framework_ref"], commit)
            objects = set(git(target, "cat-file", "--batch-all-objects", "--batch-check=%(objectname)").splitlines())
            for entry in git(ROOT, "ls-tree", "-r", "HEAD").splitlines():
                header, name = entry.split(b"\t", 1)
                path = Path(name.decode())
                if path.parts[0] in {"evaluation", "tests", "openspec"}:
                    self.assertFalse((target / path).exists())
                    if path.suffix in {".patch", ".diff"} or "tests" in path.parts and "evaluation" in path.parts:
                        self.assertNotIn(header.split()[2], objects, path)
                else:
                    self.assertEqual((target / path).read_bytes(), git(ROOT, "cat-file", "blob", header.split()[2]))

    def test_django_reward(self):
        wrappers = [path.read_text() for path in TASKS.glob("django-*/tests/test.sh")]
        self.assertEqual(len(wrappers), 3)
        self.assertEqual(len(set(wrappers)), 1)
        decision = wrappers[0].split("<<'P'\n", 1)[1].split("\nP", 1)[0]
        with tempfile.TemporaryDirectory() as folder:
            decision = decision.replace("/logs/verifier/", "")
            for statuses, reward in [
                (["passed", "passed"], "1"),
                (["passed", "failed"], "0"),
                (["passed", "ungraded"], "0"),
                (["passed", None], "0"),
                ([], "0"),
            ]:
                with self.subTest(statuses=statuses):
                    checks = {str(i): {"status": status} if status else {}
                              for i, status in enumerate(statuses)}
                    result = {"upstream_resolved": True, "checks": checks}
                    (Path(folder) / "observations.txt").write_text("evaluation:observations " + json.dumps(result))
                    subprocess.run([sys.executable, "-c", decision], cwd=folder, check=True)
                    self.assertEqual((Path(folder) / "reward.txt").read_text().strip(), reward)

    @unittest.skipIf(sys.version_info < (3, 11), "Reading task metadata requires tomllib (Python 3.11+)")
    def test_tasks(self):
        tasks = [path for path in TASKS.iterdir() if path.is_dir()]
        self.assertEqual(sum(task.name.startswith("django-") for task in tasks), 3)
        self.assertEqual(sum(task.name.startswith("ansible-") for task in tasks), 3)
        for task in tasks:
            with self.subTest(task=task.name):
                for name in ("instruction.md", "solution/gold_patch.diff", "solution/solve.sh", "tests/test.sh"):
                    self.assertTrue((task / name).read_bytes())
                inputs = ("harness/LICENSE", "eval.sh", "test.patch", "tests.json", "grade_django.py") if task.name.startswith(
                    "django-") else ("config.json", "parser.py", "run_script.sh", "test_patch.patch")
                for name in inputs:
                    self.assertTrue((task / "tests" / name).read_bytes())
                self.assertIn("@sha256:", (task / "environment/Dockerfile").read_text())
                check = public_check(task)
                self.assertIsInstance(check, list)
                self.assertTrue(check and all(isinstance(arg, str) and arg for arg in check))

    @unittest.skipIf(sys.version_info < (3, 11), "Passing public checks requires tomllib (Python 3.11+)")
    def test_resume_and_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fake = root / "standin.py"
            fake.write_text("""
import sys, time, json
from pathlib import Path
job = sys.argv[sys.argv.index('--job-name')+1]
output = Path(sys.argv[sys.argv.index('-o')+1])
with (output / 'events').open('a') as log:
    print('start', job, file=log, flush=True)
    time.sleep(.3 if job.startswith('error') else .05)
    result = output / job / 'attempt'
    assert json.loads(sys.argv[sys.argv.index("--ak")+1].removeprefix("check="))
    result.mkdir(parents=True)
    data = {'exception_info': {'type': 'launch'}} if job.startswith('error') else {'verifier_result': {'rewards': {'reward': 0}}}
    (result / 'result.json').write_text(json.dumps(data))
    print('end', job, file=log)
""")
            settings = root / "settings.json"
            settings.write_text(json.dumps({"harbor": [sys.executable, str(fake)], "tasks": str(TASKS),
                "include": ["django-11400", "django-11790"], "jobs": 2, "arguments": [],
                "contestants": [{"name": name, "arguments": [], "check": True} for name in ("error", "fail", "kept")]}))
            saved = root / "kept--django-11400/attempt/result.json"
            saved.parent.mkdir(parents=True)
            saved.write_text('{"verifier_result":{"rewards":{"reward":1}}}')
            command = [sys.executable, ROOT / "evaluation/round.py", settings, root]
            summary = subprocess.check_output(command, text=True)
            self.assertIn("kept--django-11400 kept pass", summary)
            self.assertIn("error--django-11400 error", summary)
            self.assertIn("fail--django-11790 fail", summary)
            subprocess.check_output(command)
            active = starts = first_finished = 0
            for line in (root / "events").read_text().splitlines():
                if line.startswith("start"):
                    if line.endswith("--django-11790"):
                        self.assertEqual(first_finished, 2)
                    active += 1
                    starts += 1
                    self.assertLessEqual(active, 2)
                else:
                    active -= 1
                    if line.endswith("--django-11400"):
                        first_finished += 1
            self.assertEqual(starts, 5)
