from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from textwrap import dedent
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from evaluation import delivery, grading, pilot, runner_resources as resources
from neumann_factory.project import PACKAGE_SOURCES

RUN_RECORDS = b'SECTIONS = {"run", "evidence", "sessions"}\n'
FACTORY_FILES = (*delivery.FACTORY_DEFINITIONS, *sorted(PACKAGE_SOURCES))


class SupportedRevisionTests(unittest.TestCase):
    def test_a_revision_is_judged_by_the_run_records_it_saves(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        source = Path(folder.name) / "factory.git"
        delivery.git(Path(folder.name), "clone", "--quiet", "--shared", "--bare",
                     str(Path(__file__).resolve().parents[1]), str(source))

        def resolve(revision):
            return delivery.resolve_factories(source, [revision], False)

        for revision in ("HEAD", "1495a23"):
            self.assertEqual(resolve(revision), [delivery.git(source, "rev-parse", revision).decode().strip()])
        for label, revision in (("no package", "9595765"), ("no dispatch", "97833d3"),
                                ("Claude-only dispatch", "7407427"), ("earlier run records", "1495a23^")):
            reverted = delivery.git(source, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                                    "commit-tree", "-p", "HEAD", "-m", "Revert", revision + "^{tree}").decode().strip()
            for commit in (revision, reverted):
                with self.subTest(label, commit=commit), self.assertRaisesRegex(
                        delivery.EvaluationError, "cannot be evaluated"):
                    resolve(commit)


    def test_only_a_module_level_declaration_counts(self):
        cases = ((b'SECTIONS  = {\n    "run",\n    "evidence",  # checks\n    "sessions",\n}\n', True),
                 (b'"""\n' + RUN_RECORDS + b'"""\n', False),
                 (b'def example():\n    ' + RUN_RECORDS, False),
                 (b'SECTIONS = {"run", "evidence"}\n', False),
                 (b'SECTIONS = set(["run", "evidence", "sessions"])\n', False),
                 (b'SECTIONS = {\n', False))
        for source, supported in cases:
            with self.subTest(source=source), patch.object(delivery, "git", return_value=source):
                self.assertEqual(delivery.run_sections(Path(), "pin") == {"run", "evidence", "sessions"}, supported)


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="delivery-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.repo = self.root / "target"
        self.repo.mkdir()
        delivery.git(self.repo, "init", "--quiet")
        self.write(".gitignore", b"*.ignored\n")
        self.write("committed.txt", b"base\n")
        self.write("staged.txt", b"base\n")
        self.write("neumann_factory/run.py", RUN_RECORDS)
        self.commit("start")
        self.pin = delivery.git(self.repo, "rev-parse", "HEAD").decode().strip()

    def write(self, relative, data, root=None):
        out = (root or self.repo) / relative
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)

    def commit(self, message):
        delivery.git(self.repo, "add", "--all")
        delivery.git(self.repo, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                     "commit", "--quiet", "-m", message)

    def test_freeze_uses_final_target_tree_and_excludes_factory_attachment(self):
        trusted = self.root / "trusted.git"
        shutil.copytree(self.repo / ".git", trusted)
        self.write("committed.txt", b"committed\n")
        self.write("committed.ignored", b"committed force-add\n")
        delivery.git(self.repo, "add", "-f", "committed.ignored")
        self.commit("solver commit")
        self.write("staged.txt", b"staged\n")
        self.write("staged.ignored", b"staged force-add\n")
        delivery.git(self.repo, "add", "-f", "staged.txt", "staged.ignored")
        self.write("staged.txt", b"final worktree\n")
        self.write("untracked.txt", b"untracked\n")
        self.write("ignored.ignored", b"ignored fixture output\n")
        self.write(delivery.BRIEF, b"same accepted brief\n")
        (trusted / "info/exclude").write_text(f"/{delivery.BRIEF}\n/.agent/runs/\n")
        self.write(".agent/project.json", b"{}\n")
        self.write(".agent/runs/fixture/run.json", b"{}\n")
        self.write(".gitignore", b"*.ignored\n/.agent/runs/\n")

        frozen = delivery.freeze(self.repo, trusted, self.root, "factory", self.pin)
        self.assertIn(b"+committed\n", frozen)
        self.assertIn(b"+committed force-add\n", frozen)
        self.assertIn(b"+final worktree\n", frozen)
        self.assertIn(b"+staged force-add\n", frozen)
        self.assertIn(b"+untracked\n", frozen)
        self.assertNotIn(b"ignored fixture output", frozen)
        self.assertNotIn(b".gitignore", frozen)
        self.assertNotIn(b".agent", frozen)
        self.assertNotIn(delivery.BRIEF.encode(), frozen)
        self.assertEqual(delivery.git(self.repo, "show", ":staged.txt"), b"staged\n")

        pristine = self.root / "pristine"
        delivery.git(self.root, "clone", "--quiet", str(self.repo), str(pristine))
        delivery.git(pristine, "checkout", "--quiet", "--detach", self.pin)
        delivery.git(pristine, "apply", "--check", "-", data=frozen)

    def test_factory_install_keeps_selected_revision_and_omits_unrelated_blobs(self):
        for relative in (*delivery.FACTORY_DEFINITIONS, "evidence/solution.txt", "neumann_factory/run.py",
                         "neumann_factory/tools/résumé.py", "neumann_factory/notes.txt", "tools/helper.py"):
            self.write(relative, f"v1 {relative}\n".encode())
        self.write("neumann_factory/run.py", RUN_RECORDS)
        self.commit("first Factory revision")
        first = delivery.git(self.repo, "rev-parse", "HEAD").decode().strip()
        secret_blob = delivery.git(self.repo, "rev-parse", first + ":evidence/solution.txt").decode().strip()
        self.write("roles/builder.md", b"v2 builder\n")
        self.write("neumann_factory/agents.py", b"v2 agents\n")
        self.commit("second Factory revision")
        second = delivery.git(self.repo, "rev-parse", "HEAD").decode().strip()
        self.assertEqual(delivery.resolve_factories(self.repo, [first, second], True), [first, second])
        with self.assertRaises(delivery.EvaluationError):
            delivery.resolve_factories(self.repo, [first, first], True)

        for name, pin, modules in (("first", first, ["run", "tools/résumé"]),
                                   ("second", second, ["agents", "run", "tools/résumé"])):
            dest = self.root / name
            expected = {*delivery.FACTORY_DEFINITIONS, *(f"neumann_factory/{module}.py" for module in modules)}
            self.assertEqual(set(delivery.factory_install(self.repo, pin, dest)), expected)
            self.assertEqual({str(path.relative_to(dest)) for path in dest.rglob("*")
                              if path.is_file() and ".git" not in path.parts}, expected)
            self.assertEqual(delivery.git(dest, "rev-parse", "HEAD").decode().strip(), pin)
            self.assertEqual(delivery.git(dest, "rev-list", "--all", "--count").strip(), b"1")
            self.assertFalse(delivery.git(dest, "remote"))
            for relative in expected:
                self.assertEqual(delivery.git(dest, "show", f"{pin}:{relative}"), (dest / relative).read_bytes())
            missing = subprocess.run(["git", "-C", str(dest), "cat-file", "-e", secret_blob], check=False)
            self.assertNotEqual(missing.returncode, 0)

    def test_the_scored_suite_takes_one_factory_revision(self):
        argv = ["delivery.py", "compare", str(self.root / "out"), "--suite", "freeze.json", "--runtime-preflight",
                "runtime.json", "--driver", "driver", "--factory-repo", str(self.repo), "--factory-revision", "a",
                "--factory-revision", "b", "--factory-only"]
        with patch.object(sys, "argv", argv), redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit):
            delivery.main()
        self.assertIn("one Factory revision", err.getvalue())
        self.assertFalse((self.root / "out").exists())

    def test_reference_in_exposed_factory_role_or_module_excludes_scoring(self):
        reference_line = b"return the complete private reference implementation"
        case = SimpleNamespace(reference=b"+" + reference_line + b"\n", inputs={})
        for path in ("roles/builder.md", "neumann_factory/evidence.py", "neumann_factory/résumé.py"):
            for relative in FACTORY_FILES:
                self.write(relative, b"Factory instructions\n")
            self.write(path, reference_line + b"\n")
            self.commit("Ship the reference in " + path)
            commit = delivery.git(self.repo, "rev-parse", "HEAD").decode().strip()
            exclusion = delivery.factory_case_exclusion(case, self.repo, [commit])
            self.assertIn(commit, exclusion)
            self.assertIn(path, exclusion)

    def test_common_short_added_line_only_excludes_when_the_patch_is_exposed(self):
        reference = (b"diff --git a/example.py b/example.py\n"
                     b"--- a/example.py\n+++ b/example.py\n"
                     b"@@ -1 +1 @@\n-    raise NotImplementedError\n+    return None\n")
        case = SimpleNamespace(reference=reference, inputs={})
        for relative in FACTORY_FILES:
            self.write(relative, b"Factory instructions\n")
        role = "roles/builder.md"
        self.write(role, b"    return None\n")
        self.write("evidence/reference.patch", reference)
        self.commit("Common code in the role and complete patch outside the installation")
        clean = delivery.git(self.repo, "rev-parse", "HEAD").decode().strip()
        self.assertIsNone(delivery.factory_case_exclusion(case, self.repo, [clean]))

        self.write(role, b"Reference material\n\n" + reference)
        self.commit("Complete patch in the role")
        exposed = delivery.git(self.repo, "rev-parse", "HEAD").decode().strip()
        self.assertEqual(delivery.factory_case_exclusion(case, self.repo, [clean, exposed]),
                         f"Factory {exposed} exposes private case material in {role}.")

    def test_short_registered_reference_excludes_case_before_calibration_and_attempts(self):
        selections = []
        for case_id in ("fixture-linecount", "django__django-12983"):
            registration = self.root / case_id
            shutil.copytree(delivery.REGISTRY / case_id, registration, ignore=shutil.ignore_patterns("source"))
            path = registration / "case.json"
            config = delivery.read_json(path)
            config.update(target_source=str(self.repo), target_commit=self.pin)
            delivery.write_json(path, config)
            selections.append(path)
        reference = grading.Case(selections[0]).reference
        short_line = reference.splitlines()[-1].removeprefix(b"+")
        self.assertLess(len(short_line), 30)
        for relative in FACTORY_FILES:
            self.write(relative, b"Factory instructions\n")
        self.write("neumann_factory/run.py", RUN_RECORDS)

        def solved(case, folder, driver, mode, repo, commit):
            result = {"mode": mode, "factory_revision": commit, "status": "submitted",
                      "grade_status": "passed", "grade_error": None, "primary_success": True,
                      "driver": {}, "errors": [], "rescue": False, "false_completion": False,
                      "completion_claim": True, "cost": None, "available_usage": None, "process": {}}
            folder.mkdir()
            delivery.write_json(folder / "attempt.json", result)
            return result

        role = "roles/builder.md"
        variants = {"patch": reference, "code": b"Use `" + short_line + b"` for the implementation.\n"}
        for variant, contents in variants.items():
            with self.subTest(variant=variant):
                self.write(role, contents)
                self.commit(f"Ship the short implementation as {variant}")
                commit = delivery.git(self.repo, "rev-parse", "HEAD").decode().strip()
                output = self.root / variant
                argv = ["delivery.py", "compare", str(output), "--driver", str(delivery.STOCK_DRIVER),
                        "--factory-repo", str(self.repo), "--factory-revision", commit,
                        "--case", str(selections[0]), "--case", str(selections[1])]
                with (
                    patch.object(sys, "argv", argv),
                    patch.object(grading, "inspect_image", side_effect=lambda pin, _: pin),
                    patch.object(delivery, "calibrate", return_value={"passed": True}) as calibration,
                    patch.object(delivery, "attempt", side_effect=solved) as attempts,
                    patch.object(resources.Batch, "containers", return_value=[]),
                    redirect_stdout(StringIO()),
                ):
                    self.assertEqual(delivery.main(), 1)
                self.assertEqual([call.args[0].id for call in calibration.call_args_list], ["django__django-12983"])
                self.assertCountEqual([(call.args[0].id, call.args[3]) for call in attempts.call_args_list],
                                      [("django__django-12983", "standalone"), ("django__django-12983", "factory")])

                excluded, finished = delivery.read_json(output / "batch.json")["cases"]
                self.assertEqual((excluded["case_id"], excluded["status"]), ("fixture-linecount", "excluded"))
                self.assertEqual([solver["status"] for solver in excluded["solvers"]], ["not_started"] * 2)
                comparison = delivery.read_json(output / excluded["comparison"])
                self.assertEqual(comparison["exclusion"],
                                 f"Factory {commit} exposes private case material in {role}.")
                self.assertIsNone(comparison["calibration"])
                self.assertEqual(comparison["attempts"], [])
                self.assertEqual((finished["case_id"], finished["status"]), ("django__django-12983", "graded"))
                self.assertTrue(all((output / solver["attempt"]).is_file() for solver in finished["solvers"]))

    def test_grade_retains_observations_and_withholds_grade_for_missing_check(self):
        case = SimpleNamespace(
            inputs={}, recipe=b"recipe", recipe_argv=["recipe"], target=self.pin, manifest={},
            checks=("edge", "preserve", "regression"),
            criteria={"strip_edge": ["edge"], "preserve_interior": ["preserve"],
                      "regression": ["regression"]},
        )
        observations = {"edge": {"status": "passed"},
                        "preserve": {"status": "failed", "observed": {"expected": "a--b", "actual": "ab"}},
                        "regression": {"status": "passed"}}

        def fake_docker(case, folder, basename, script, mounts, seconds, *args):
            record = json.dumps({"checks": observations})
            (folder / "grader.stdout").write_text(f"evaluation:setup-ready\nevaluation:observations {record}\n")
            return {"timed_out": False, "exit_code": 0}

        with (
            resources.Batch(self.root / "batch") as batch,
            batch.activate(),
            patch.object(grading, "docker", fake_docker),
        ):
            failed = grading.grade(case, b"", self.root / "interior-failure")
            self.assertEqual(failed["status"], "failed")
            self.assertEqual(failed["checks"]["preserve"]["observed"], {"expected": "a--b", "actual": "ab"})
            observations["preserve"]["status"] = "passed"
            observations.pop("regression")
            ungraded = grading.grade(case, b"", self.root / "missing")
            self.assertEqual(ungraded["status"], "ungraded")
            self.assertEqual(ungraded["checks"]["regression"]["status"], "ungraded")

    def test_infrastructure_error_leaves_every_required_criterion_ungraded(self):
        case = SimpleNamespace(inputs={}, recipe=b"recipe", recipe_argv=["recipe"], target=self.pin,
                               manifest={}, checks=("check",), criteria={"criterion": ["check"]})
        with (
            resources.Batch(self.root / "batch") as batch,
            batch.activate(),
            patch.object(grading, "docker", side_effect=OSError("Docker unavailable")),
        ):
            result = grading.grade(case, b"", self.root / "docker-error")
        self.assertEqual(result["status"], "ungraded")
        self.assertEqual(result["criteria"], {"criterion": "ungraded"})
        self.assertEqual(result["process"]["error"], "Docker unavailable")
        self.assertTrue((self.root / "docker-error/grade.json").is_file())

    def test_cli_saves_ungraded_evidence_when_pinned_image_inspection_fails(self):
        fixture = delivery.REGISTRY / "fixture-linecount"
        registry = self.root / "fixture"
        shutil.copytree(fixture, registry, ignore=shutil.ignore_patterns("source"))
        case_path = registry / "case.json"
        config = delivery.read_json(case_path)
        config.update(target_source=str(self.repo), target_commit=self.pin)
        delivery.write_json(case_path, config)
        driver = Path(__file__).resolve().parent / "fixtures/delivery_reference_driver.py"
        commands = {
            "compare": ("cases/fixture-linecount/comparison.json",
                        ["--driver", str(driver), "--factory-repo",
                         str(self.repo), "--factory-revision", self.pin]),
            "calibrate": ("calibration.json", []),
            "regrade": ("grade.json", [str(self.root / "unused-submission.patch")]),
        }
        error = "Cannot inspect pinned Docker image: fixture image unavailable"
        with (
            patch.object(grading, "inspect_image", side_effect=delivery.EvaluationError(error)),
            patch.object(resources.Batch, "containers", return_value=[]),
        ):
            for command, (artifact, options) in commands.items():
                with self.subTest(command=command):
                    output = self.root / command
                    argv = ["delivery.py", command, str(case_path), str(output), *options]
                    with patch.object(sys, "argv", argv), redirect_stderr(StringIO()), redirect_stdout(StringIO()):
                        self.assertEqual(delivery.main(), 2)
                    result = delivery.read_json(output / artifact)
                    self.assertEqual(result["error"], error)
                    self.assertEqual(result["status"], "ungraded")
                    self.assertFalse((output / ".scratch").exists())
                    if command == "compare":
                        self.assertEqual(result["attempts"], [])
                        self.assertIn(error, (output / artifact).with_suffix(".md").read_text())
                    else:
                        self.assertEqual(set(result["criteria"].values()), {"ungraded"})

                    (output / artifact).write_bytes(b"retained evidence\n")
                    with patch.object(sys, "argv", argv), redirect_stderr(StringIO()) as stderr:
                        self.assertEqual(delivery.main(), 2)
                    self.assertIn(str(output), stderr.getvalue())
                    self.assertEqual((output / artifact).read_bytes(), b"retained evidence\n")

    def test_regrade_checks_manifest_and_frozen_digest_before_grading(self):
        case = grading.Case(delivery.REGISTRY / "fixture-linecount" / "case.json")
        case.manifest = {"case": "fixture", "image_id": "pinned-image"}
        submission = self.root / "submission.patch"
        submission.write_bytes(b"saved patch")
        delivery.write_json(self.root / "submission.json",
                            {"case": case.manifest, "sha256": delivery.sha256(submission.read_bytes())})
        with patch.object(grading, "grade", return_value={"status": "passed"}) as mocked:
            self.assertEqual(grading.regrade(case, self.root, submission), {"status": "passed"})
            mocked.assert_called_once_with(case, b"saved patch", self.root, recorded_identity=case.manifest)
            case.manifest = case.manifest | {"grading": "different"}
            with self.assertRaisesRegex(delivery.EvaluationError, "different grading manifest"):
                grading.regrade(case, self.root, submission)
            case.manifest.pop("grading")
            submission.write_bytes(b"modified patch")
            with self.assertRaisesRegex(delivery.EvaluationError, "recorded SHA-256"):
                grading.regrade(case, self.root, submission)

    def test_bundled_driver_starts_solve_budget_after_delivering_brief(self):
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        codex = bin_dir / "codex"
        codex.write_text(f"#!{sys.executable}\n" + """\
import os
from pathlib import Path
import sys
import time

assert "NEUMANN_EVAL_HANDOFF_FD" not in os.environ
if sys.argv[1:] == ["--version"]:
    time.sleep(0.75)
    print("fixture Codex")
elif sys.argv[1] == "sandbox":
    print("fixture preflight")
else:
    assert sys.stdin.read().endswith("fixture accepted brief\\n")
    print("fixture received brief", flush=True)
    if os.environ["FIXTURE_SOLVER"] == "timeout":
        time.sleep(10)
    final = Path(sys.argv[sys.argv.index("--output-last-message") + 1])
    final.write_text('{"completion_claim": true}')
""")
        docker = bin_dir / "docker"
        docker.write_text("#!/bin/sh\nexit 0\n")
        for executable in (codex, docker):
            executable.chmod(0o700)
        brief = self.root / "brief.md"
        brief.write_text("fixture accepted brief\n")
        check = self.root / "public.json"
        check.write_text('{"argv": ["fake-check"]}')
        budget = 0.6
        for mode in ("return", "timeout", "setup-timeout"):
            with self.subTest(mode=mode):
                folder = self.root / mode
                folder.mkdir()
                argv = [str(delivery.STOCK_DRIVER), "--mode", "standalone",
                        "--attempt-root", str(folder), "--workspace", str(self.repo),
                        "--brief", str(brief), "--result", str(folder / "result.json"),
                        "--baseline", self.pin, "--platform", "fixture", "--image", "fixture"]
                with (
                    patch.dict(os.environ, {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                                            "FIXTURE_SOLVER": mode, resources.BATCH_ENV: "a" * 32,
                                            resources.PUBLIC_CHECK_ENV: str(check)}),
                    patch.object(resources, "SETUP_SECONDS", 0.1 if mode == "setup-timeout" else 5),
                ):
                    result = delivery.capture(argv, folder, "driver", budget, cwd=self.repo,
                                              brief_handoff=True)
                stdout = (folder / "driver.stdout").read_text()
                stderr = (folder / "driver.stderr").read_text()
                if mode == "setup-timeout":
                    self.assertIsNone(result["elapsed_seconds"])
                    self.assertFalse(result["timed_out"])
                    self.assertIn("before handing off", result["error"])
                    self.assertNotIn("fixture received brief", stdout)
                    continue
                self.assertIsNone(result["error"], stderr)
                self.assertIn("fixture preflight\nfixture received brief", stdout)
                self.assertGreater(result["dispatch_elapsed_seconds"] - result["elapsed_seconds"],
                                   budget)
                self.assertEqual(result["timed_out"], mode == "timeout")
                if mode == "timeout":
                    self.assertGreaterEqual(result["elapsed_seconds"], budget)
                else:
                    self.assertEqual(result["exit_code"], 0, stderr)
                    self.assertLess(result["elapsed_seconds"], budget)

    def make_factory_fixture(self, *, scored=False):
        host = self.root / "home"
        self.write(".config/neumann-factory/role-defaults.json", b"invalid host preferences", root=host)
        isolated = patch.dict(os.environ, HOME=str(host))
        isolated.start()
        self.addCleanup(isolated.stop)
        source = Path(__file__).resolve().parents[1]
        factory_repo = self.root / "framework-source"
        factory_repo.mkdir()
        delivery.git(factory_repo, "init", "--quiet")
        for name in FACTORY_FILES:
            self.write(name, (source / name).read_bytes(), root=factory_repo)
        if scored:
            self.write("evaluation/cases/django__django-12983/reference.patch",
                       b"fixture private patch", root=factory_repo)
        delivery.git(factory_repo, "add", "--all")
        delivery.git(factory_repo, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                     "commit", "--quiet", "-m", "Factory fixtures")
        revision = delivery.git(factory_repo, "rev-parse", "HEAD").decode().strip()
        return factory_repo, revision

    def test_bundled_driver_uses_same_raw_overrides_for_launch_and_factory_start(self):
        factory_repo, revision = self.make_factory_fixture()
        self.write("home/.codex/auth.json", b"fixture sign-in", root=self.root)
        brief = self.repo / "accepted.md"
        brief.write_text("fixture accepted brief\n")
        self.commit("accepted")
        self.pin = delivery.git(self.repo, "rev-parse", "HEAD").decode().strip()
        check = self.root / "public.json"
        check.write_text('{"argv": ["fake-check"]}')
        overrides = self.root / "caller.json"
        overrides.write_text(json.dumps({"roles": {
            "coordinator": {"runtime": "codex", "model": "gpt-6-luna", "effort": "medium"},
            "builder": {"effort": "low"},
            "verifier": {"runtime": "codex", "model": "gpt-6.2-sol", "effort": "high"},
            "architect": {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"},
        }}))
        codex = self.root / "codex"
        codex.write_text(f"#!{sys.executable}\n" + dedent("""\
            import json
            import os
            from pathlib import Path
            import subprocess
            import sys

            def option(key):
                return sys.argv[sys.argv.index(key) + 1]

            if sys.argv[1:] == ["--version"]:
                print("fixture Codex")
            elif sys.argv[1] == "sandbox":
                assert str(Path.home() / ".codex/auth.json") in sys.argv
                print("fixture isolation preflight")
            else:
                root = Path(option("--output-last-message")).parent
                (root / "codex-launched").touch()
                assert Path.home() == root / "scratch"
                assert "HOME=" + json.dumps(str(Path.home())) in " ".join(sys.argv)
                assert (Path(os.environ["CODEX_HOME"]) / "auth.json").read_bytes() == b"fixture sign-in"
                assert option("--model") == "gpt-6-luna"
                assert 'model_reasoning_effort="medium"' in sys.argv
                assert 'permissions.pilot.network.enabled=false' in sys.argv
                workspace = Path(option("-C"))
                assert str(root / "test-command") + '"="read"' in " ".join(sys.argv)
                assert "NEUMANN_EVAL_ROLE_OVERRIDES_FILE" not in os.environ
                for key in ("CODEX_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID"):
                    assert key not in os.environ
                brief = sys.stdin.read()
                overrides = root / "test-command/overrides.json"
                assert "--overrides " + json.dumps(str(overrides)) in brief
                assert "--role-settings" not in brief
                assert "--role-overrides" not in brief and "--coordinator-selection" not in brief
                assert "--runtime" not in brief and "--session-id" not in brief
                assert not list((root / "scratch").rglob("overrides.json"))
                assert brief.endswith("fixture accepted brief\\n")
                if mismatch := os.environ.get("FIXTURE_COORDINATOR_MISMATCH"):
                    print(json.dumps({"type": "thread.started", "thread_id": "fixture",
                                      **json.loads(mismatch)}), flush=True)
                else:
                    helper = [sys.executable, str(root / "factory/neumann-factory"), "--project", str(workspace)]
                    config = workspace / ".agent/project.json"
                    assert not config.exists()
                    config.parent.mkdir(exist_ok=True)
                    config.write_text(json.dumps({"documents": ["accepted.md"],
                        "checks": [{"id": "public", "argv": ["true"]}]}))
                    subprocess.run([*helper, "init"], check=True)
                    assignment = root / "scratch/assignment.md"
                    assignment.write_text("fixture assignment")
                    started = subprocess.run([*helper, "start", str(assignment),
                                              "--overrides", str(overrides)], check=True, stdout=subprocess.PIPE,
                                             env={**os.environ,
                                                  "CODEX_SESSION_ID": "00000000-0000-4000-8000-000000000001",
                                                  "CODEX_THREAD_ID": "00000000-0000-4000-8000-000000000002"})
                    (root / "scratch/run-start.json").write_bytes(started.stdout)
                    print(json.dumps({"type": "thread.started", "thread_id": "fixture"}), flush=True)
                Path(option("--output-last-message")).write_text('{"completion_claim": true}')
            """))
        codex.chmod(0o700)
        env = dict(os.environ, PATH=f"{self.root}{os.pathsep}{os.environ['PATH']}")
        env.update({resources.BATCH_ENV: "b" * 32, resources.PUBLIC_CHECK_ENV: str(check)})
        env.update(CODEX_SESSION_ID="00000000-0000-4000-8000-000000000003",
                   CODEX_THREAD_ID="00000000-0000-4000-8000-000000000004",
                   CLAUDE_CODE_SESSION_ID="00000000-0000-4000-8000-000000000005")
        for key in ("CODEX_HOME", "NEUMANN_EVAL_MODEL", "NEUMANN_EVAL_EFFORT", "NEUMANN_EVAL_ROLE_OVERRIDES_FILE"):
            env.pop(key, None)

        def driver(mode, extra_env):
            folder = self.root / mode
            folder.mkdir()
            installed = folder / "factory"
            delivery.factory_install(factory_repo, revision, installed)
            args = ["--mode", "factory", "--attempt-root", str(folder), "--workspace", str(self.repo),
                    "--brief", str(brief), "--result", str(folder / "result.json"), "--factory", str(installed),
                    "--baseline", self.pin, "--platform", "fixture", "--image", "fixture"]
            result = subprocess.run([sys.executable, str(delivery.STOCK_DRIVER), *args], capture_output=True,
                                    text=True, timeout=40, env=env | extra_env)
            return result, folder

        refused, folder = driver("unsupported-runtime", {})
        self.assertEqual(refused.returncode, 2, refused.stderr)
        self.assertIn("cannot launch verifier in claude-code", refused.stderr)
        self.assertFalse((folder / "codex-launched").exists())
        configured_env = {"NEUMANN_EVAL_ROLE_OVERRIDES_FILE": str(overrides)}
        launched, folder = driver("selected-runtime", configured_env)
        self.assertEqual(launched.returncode, 0, launched.stdout + launched.stderr)
        self.assertEqual(resources.read_json(folder / "test-command/overrides.json"), resources.read_json(overrides))
        started = resources.read_json(folder / "scratch/run-start.json")
        state = resources.read_json(self.repo / ".agent/runs" / started["run_id"] / "run.json")
        coordinator, = state["sessions"]["coordinators"]
        state = state["run"]
        self.assertEqual(state["run_id"], started["run_id"])
        self.assertEqual(state["phase"], "building")
        self.assertEqual(state["starting_commit"], self.pin)
        self.assertIsNone(state["candidate"])
        metadata = resources.read_json(folder / "result.json")
        self.assertEqual(state["config"]["framework_ref"], revision)
        self.assertEqual(state["config"]["checks"], [{"id": "public", "argv": ["true"]}])
        self.assertEqual(state["role_settings"]["builder"]["sources"],
                         {"runtime": "shipped", "model": "shipped", "effort": "caller"})
        self.assertEqual(coordinator["session_id"], "00000000-0000-4000-8000-000000000001")
        self.assertEqual(coordinator["thread_id"], "00000000-0000-4000-8000-000000000002")
        self.assertEqual(coordinator["observed"], {"runtime": "codex", "model": "unknown", "effort": "unknown"})
        self.assertEqual({item["source"] for item in state["inputs"] if item["role"] == "framework"},
                         set(FACTORY_FILES))
        roles = {"designer", "coordinator", "builder", "verifier", "observer"}
        self.assertEqual(set(state["role_settings"]), roles)
        self.assertEqual({path for path in FACTORY_FILES if path.startswith("roles/")},
                         {f"roles/{role}.md" for role in roles})
        self.assertEqual(state["role_settings"]["builder"]["effort"], "low")
        self.assertEqual(state["role_settings"]["verifier"]["runtime"], "codex")
        self.assertEqual((metadata["requested_model"], metadata["requested_effort"]), ("gpt-6-luna", "medium"))
        self.assertIsNone(metadata["observed_model"])
        for field, value in (("model", "gpt-6.2-sol"), ("effort", "high")):
            with self.subTest(field=field):
                observation = {"reasoning_effort" if field == "effort" else field: value}
                mismatch, folder = driver("mismatched-" + field, configured_env | {
                    "FIXTURE_COORDINATOR_MISMATCH": json.dumps(observation),
                })
                self.assertEqual(mismatch.returncode, 2, mismatch.stdout + mismatch.stderr)
                self.assertIn("Coordinator reported a settings mismatch", mismatch.stderr)
                self.assertEqual(resources.read_json(folder / "result.json")["settings_mismatch"], {field: value})

    def test_bundled_scored_driver_pins_roles_and_preserves_mismatched_grade(self):
        factory_repo, revision = self.make_factory_fixture(scored=True)
        self.write("fixture-codex-home/auth.json", b"fixture sign-in", root=self.root)
        case = SimpleNamespace(
            scored=True, target=self.pin, manifest={"case": "fixture"}, image_pin="fixture-img",
            platform="fixture", public_check=b'{"argv": ["fake-check"]}', private_paths=[],
        )
        settings = {"runtime": "codex-cli fixture", "model": "fixture-model", "effort": "xhigh"}
        overrides = self.root / "caller.json"
        overrides.write_text('{"roles": {"builder": {"effort": "xhigh"}}}')
        codex = self.root / "codex"
        codex.write_text(f"#!{sys.executable}\n" + dedent("""\
            import json
            import os
            from pathlib import Path
            import shlex
            import sys

            if sys.argv[1:] == ["--version"]:
                print("codex-cli fixture")
                sys.exit(0)
            if sys.argv[1] == "sandbox":
                print("fixture sandbox")
                sys.exit(0)

            def option(key):
                return sys.argv[sys.argv.index(key) + 1]

            assert option("--model") == "fixture-model"
            assert 'model_reasoning_effort="xhigh"' in sys.argv
            assert 'permissions.pilot.network.enabled=false' in sys.argv
            assert "--ephemeral" not in sys.argv
            assert "NEUMANN_EVAL_FROZEN_SETTINGS" not in os.environ
            assert "NEUMANN_EVAL_ROLE_OVERRIDES_FILE" not in os.environ
            home = Path(os.environ["CODEX_HOME"])
            assert home == Path(option("--output-last-message")).parent / "private-runtime"
            assert Path.home() == home.parent / "scratch"
            assert (home / "auth.json").read_bytes() == b"fixture sign-in"
            assert 'agents.enabled=false' in sys.argv
            assert not list(home.glob("*.toml"))
            brief = sys.stdin.read()
            result = Path(option("--output-last-message"))
            transport = result.parent / "test-command"
            if "This is a runtime preflight." in brief:
                _, assignment = brief.split("\\nProbe assignment\\n")
                assignment, coordinator = assignment.split("\\nEnd probe assignment\\n")
                command = "python3 " + shlex.quote(str(transport / "probe.py"))
                assert f"As your first tool call, execute {command} exactly once" in assignment
                assert "Use a dedicated shell invocation." in assignment
                assert "wait for the raw terminal output" in assignment
                assert "paste this entire line verbatim as the only JavaScript in the tool call" in assignment
                wrapper = "text(await tools.exec_command({cmd:" + json.dumps(command) + ",yield_time_ms:10000}));"
                assert wrapper in assignment.splitlines()
                poll = 'text(await tools.write_stdin({session_id:ID,chars:"",yield_time_ms:5000}));'
                assert poll in assignment.splitlines()
                assert "Repeat empty polls in separate calls until the raw shell result contains an exit code." in assignment
                assert coordinator.index("wait for the terminal shell result") < coordinator.index("resume --takeover")
                commands = [line.split("neumann-factory ", 1)[1] for line in coordinator.splitlines()
                            if "neumann-factory " in line]
                assert commands == ["resume --takeover", "dispatch", "dispatch", "integrate", "dispatch",
                                    "dispatch --role observer"]
                assert "spawn_agent" not in brief
                assert command in (Path(option("-C")) / "FACTORY_RUNTIME_PROBE.md").read_text()
            else:
                assert "helper's dispatch for workers" in brief
                assert "--overrides " + json.dumps(str(transport / "overrides.json")) in brief
                assert "--role-settings" not in brief
                assert "--role-overrides" not in brief and "--coordinator-selection" not in brief
                workspace = Path(option("-C"))
                (workspace / "staged.txt").write_text("fixture implementation\\n")
            session = "00000000-0000-0000-0000-000000000001"
            print(json.dumps({"type": "thread.started", "thread_id": session,
                              "model": "different-model", "reasoning_effort": "xhigh"}), flush=True)
            logs = home / "sessions"
            logs.mkdir()
            (logs / "fixture.jsonl").write_text("".join(
                json.dumps({"type": kind, "payload": payload}) + "\\n" for kind, payload in (
                    ("session_meta", {"id": session, "cli_version": "fixture"}),
                    ("turn_context", {"model": "different-model", "effort": "xhigh"}),
                )
            ))
            result.write_text('{"completion_claim": true}')
            """))
        codex.chmod(0o700)

        def prepare(_case, workspace, _folder):
            shutil.copytree(self.repo, workspace)
            self.write(delivery.BRIEF, b"fixture accepted brief\n", root=workspace)
            (workspace / ".git/info/exclude").write_text(f"/{delivery.BRIEF}\n")
            return workspace / delivery.BRIEF

        def grade(_case, submission, _folder):
            self.assertIn(b"+fixture implementation\n", submission)
            return {"status": "passed", "error": None, "criteria": {"fixture": "passed"}}

        def probe(batch, name, mode, settings, flag):
            folder = batch.folder / name
            folder.mkdir()
            root = batch.scratch / name
            root.mkdir()
            workspace = root / "workspace"
            argv, env, _ = delivery.prepare_driver(
                case, workspace, root, folder, delivery.STOCK_DRIVER, mode, factory_repo, revision, settings,
            )
            result = delivery.capture([*argv, flag] if flag else argv, folder, "driver", 20,
                                      cwd=workspace, env=env)
            return root, folder, result

        env = {
            "PATH": f"{self.root}{os.pathsep}{os.environ['PATH']}",
            "CODEX_HOME": str(self.root / "fixture-codex-home"),
            "NEUMANN_EVAL_MODEL": "ignored-ad-hoc",
            "NEUMANN_EVAL_EFFORT": "low",
            "NEUMANN_EVAL_ROLE_OVERRIDES_FILE": str(overrides),
            pilot.SETTINGS_ENV: "",
        }
        with (
            resources.Batch(self.root / "batch") as batch,
            batch.activate(),
            patch.dict(os.environ, env),
            patch.object(delivery, "prepare", side_effect=prepare),
            patch.object(delivery, "grade", side_effect=grade) as graded,
        ):
            root, folder, process = probe(batch, "model-free", "factory", None, "--preflight")
            self.assertEqual(process["exit_code"], 0, (folder / "driver.stderr").read_text())
            self.assertEqual(resources.read_json(root / "isolation-probe.json")["factory_files"],
                             list(FACTORY_FILES))
            self.assertFalse((root / "test-command/overrides.json").exists())
            root, folder, process = probe(batch, "runtime-preflight", "factory", settings, "--runtime-preflight")
            self.assertEqual(process["exit_code"], 0, (folder / "driver.stderr").read_text())
            self.assertTrue((root / "test-command/probe.py").exists())

            folder = batch.folder / "scored-attempt"
            outcome = delivery.attempt(case, folder, delivery.STOCK_DRIVER, "factory",
                                       factory_repo, revision, settings)
            self.assertEqual(outcome["process"]["exit_code"], 0, (folder / "driver.stderr").read_text())
            self.assertEqual((outcome["status"], outcome["grade_status"]), ("submitted", "passed"))
            self.assertEqual(outcome["match_status"], "mismatched")
            submission = (folder / "submission.patch").read_bytes()
            graded.assert_called_once_with(case, submission, folder)
            self.assertEqual(outcome["runtime_evidence"]["sessions"][0]["applied"],
                             [{"model": "different-model", "effort": "xhigh"}])
            self.assertTrue((folder / "runtime-records/000.jsonl").is_file())
            root = Path(outcome["process"]["argv"][outcome["process"]["argv"].index("--attempt-root") + 1])
            saved = resources.read_json(root / "test-command/overrides.json")["roles"]
            fields = {"runtime": "codex", "model": settings["model"], "effort": settings["effort"]}
            for role in ("coordinator", "builder", "verifier", "observer"):
                self.assertEqual(saved[role], fields)

            overrides.write_text('{"roles": {"verifier": {"runtime": "claude-code"}}}')
            for mode in ("standalone", "factory"):
                with self.subTest(conflicting_scored_override=mode):
                    root, folder, process = probe(batch, "conflict-" + mode, mode, settings, None)
                    self.assertEqual(process["exit_code"], 2)
                    self.assertIn("roles.verifier.runtime conflicts", (folder / "driver.stderr").read_text())
                    self.assertFalse((root / "private-runtime").exists())

    def test_timeout_terminates_the_driver_process_group(self):
        sentinel = self.root / "late"
        child = f"import time; from pathlib import Path; time.sleep(0.7); Path({str(sentinel)!r}).touch()"
        parent = "import subprocess, sys; subprocess.run([sys.executable, '-c', sys.argv[1]])"
        outcome = delivery.capture([sys.executable, "-c", parent, child], self.root, "driver", 0.1)
        self.assertTrue(outcome["timed_out"])
        self.assertIsNone(outcome["exit_code"])
        subprocess.run([sys.executable, "-c", "import time; time.sleep(0.8)"], check=True)
        self.assertFalse(sentinel.exists())


if __name__ == "__main__":
    unittest.main()
