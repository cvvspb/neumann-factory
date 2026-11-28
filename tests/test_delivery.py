from contextlib import redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from evaluation import delivery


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

        with patch.object(delivery, "TARGET", self.pin):
            frozen = delivery.freeze(self.repo, trusted, self.root, "factory")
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
        for relative in delivery.FACTORY_FILES:
            self.write(relative, f"v1 {relative}\n".encode())
        self.write("evidence/solution.txt", b"unrelated implementation\n")
        self.commit("first Factory revision")
        first = delivery.git(self.repo, "rev-parse", "HEAD").decode().strip()
        secret_blob = delivery.git(self.repo, "rev-parse", first + ":evidence/solution.txt").decode().strip()
        self.write("roles/builder.md", b"v2 builder\n")
        self.commit("second Factory revision")
        second = delivery.git(self.repo, "rev-parse", "HEAD").decode().strip()
        self.assertEqual(delivery.resolve_factories(self.repo, [first, second], True), [first, second])
        with self.assertRaises(delivery.EvaluationError):
            delivery.resolve_factories(self.repo, [first, first], True)

        for name, pin in (("first", first), ("second", second)):
            dest = self.root / name
            delivery.factory_install(self.repo, pin, dest)
            self.assertEqual(delivery.git(dest, "rev-parse", "HEAD").decode().strip(), pin)
            self.assertEqual(delivery.git(dest, "rev-list", "--all", "--count").strip(), b"1")
            self.assertFalse(delivery.git(dest, "remote"))
            self.assertEqual(delivery.git(dest, "show", pin + ":roles/builder.md"),
                             (dest / "roles/builder.md").read_bytes())
            self.assertFalse((dest / "evidence/solution.txt").exists())
            missing = subprocess.run(["git", "-C", str(dest), "cat-file", "-e", secret_blob], check=False)
            self.assertNotEqual(missing.returncode, 0)

    def test_reference_in_exposed_factory_role_excludes_scoring(self):
        reference_line = b"return the complete private reference implementation"
        for relative in delivery.FACTORY_FILES:
            self.write(relative, b"Factory instructions\n")
        self.write("roles/builder.md", reference_line + b"\n")
        self.commit("Builder ships the reference")
        commit = delivery.git(self.repo, "rev-parse", "HEAD").decode().strip()
        case = SimpleNamespace(reference=b"+" + reference_line + b"\n", official=b"")
        exclusion = delivery.factory_case_exclusion(case, self.repo, [commit])
        self.assertIn(commit, exclusion)
        self.assertIn("roles/builder.md", exclusion)

    def test_grade_uses_observed_interior_result_and_withholds_grade_for_missing_check(self):
        interior = [
            {"input": "left__center---right", "allow_unicode": False,
             "expected": "left__center-right", "observed": "leftcenterright"},
            {"input": "uğur__orta--söz", "allow_unicode": True,
             "expected": "uğur__orta-söz", "observed": "uğurortasöz"},
        ]
        baseline = ["evaluation:setup-ready", "evaluation:official-exit=0", "evaluation:interior-exit=0"] + [
            "evaluation:interior " + json.dumps(row) for row in interior
        ]
        tests = [f"{name} ({delivery.TEST_CLASS}) ... ok" for name in delivery.TESTS]
        case = SimpleNamespace(official=b"test patch", manifest={})
        output = self.root / "interior-failure"

        def fake_docker(case, folder, basename, script, mounts, seconds, *args):
            (folder / "grader.stdout").write_text("\n".join(baseline))
            (folder / "grader.stderr").write_text("\n".join(tests))
            return {"timed_out": False, "exit_code": 0}

        with patch.object(delivery, "docker", fake_docker):
            failed = delivery.grade(case, b"", output)
            self.assertEqual(failed["status"], "failed")
            self.assertEqual(failed["checks"][delivery.INTERIOR]["observed"], interior)
            for row in interior:
                row["observed"] = row["expected"]
            baseline[3:] = ["evaluation:interior " + json.dumps(row) for row in interior]
            tests.pop()
            ungraded = delivery.grade(case, b"", self.root / "missing")
            self.assertEqual(ungraded["status"], "ungraded")
            self.assertEqual(ungraded["checks"][delivery.TESTS[-1]]["status"], "ungraded")

    def test_infrastructure_error_leaves_every_required_criterion_ungraded(self):
        case = SimpleNamespace(official=b"test patch", manifest={})
        with patch.object(delivery, "docker", side_effect=OSError("Docker unavailable")):
            result = delivery.grade(case, b"", self.root / "docker-error")
        self.assertEqual(result["status"], "ungraded")
        self.assertEqual(set(result["criteria"]), set(delivery.CRITERIA))
        self.assertEqual(set(result["criteria"].values()), {"ungraded"})
        self.assertEqual(result["process"]["error"], "Docker unavailable")
        self.assertTrue((self.root / "docker-error/grade.json").is_file())

    def test_cli_saves_ungraded_evidence_when_pinned_image_inspection_fails(self):
        case_path = self.root / "case.json"
        self.write("brief.md", b"accepted brief", self.root)
        self.write("test.patch", b"official tests", self.root)
        self.write("reference.patch", b"known fix", self.root)
        image = "sha256:" + "a" * 64
        delivery.write_json(case_path, {
            "target_source": "target", "brief": "brief.md", "test_patch": "test.patch",
            "reference_patch": "reference.patch", "image": image, "platform": "linux/arm64",
        })
        run = subprocess.run

        def run_with_missing_image(argv, **kwargs):
            if argv == ["docker", "image", "inspect", image]:
                return subprocess.CompletedProcess(argv, 1, b"", b"fixture image unavailable\n")
            return run(argv, **kwargs)

        commands = {
            "compare": ("comparison.json", ["--driver", "unused-driver", "--factory-repo",
                                            str(self.repo), "--factory-revision", self.pin]),
            "calibrate": ("calibration.json", []),
            "regrade": ("grade.json", [str(self.root / "unused-submission.patch")]),
        }
        error = "Cannot inspect pinned Docker image: fixture image unavailable"
        with (
            patch.object(delivery, "TARGET", self.pin),
            patch.object(delivery, "OFFICIAL_TEST_SHA256", delivery.sha256(b"official tests")),
            patch.object(delivery, "REFERENCE_SHA256", delivery.sha256(b"known fix")),
            patch.object(subprocess, "run", side_effect=run_with_missing_image),
        ):
            for command, (artifact, options) in commands.items():
                with self.subTest(command=command):
                    output = self.root / command
                    argv = ["delivery.py", command, str(case_path), str(output), *options]
                    with patch.object(sys, "argv", argv), redirect_stderr(StringIO()) as stderr:
                        self.assertEqual(delivery.main(), 2)
                    self.assertEqual(stderr.getvalue(), f"Evaluation error: {error}\n")
                    result = delivery.read_json(output / artifact)
                    self.assertEqual(result["error"], error)
                    self.assertEqual(result["status"], "ungraded")
                    self.assertEqual(result["criteria"], dict.fromkeys(delivery.CRITERIA, "ungraded"))
                    filenames = {entry.name for entry in output.iterdir()}
                    if command == "compare":
                        self.assertEqual(result["attempts"], [])
                        summary = (output / "comparison.md").read_text()
                        self.assertIn(error, summary)
                        self.assertIn("ungraded", summary)
                        self.assertEqual(filenames, {artifact, "comparison.md"})
                    else:
                        self.assertEqual(filenames, {artifact})

                    for name in filenames:
                        (output / name).write_bytes(b"retained evidence\n")
                    with patch.object(sys, "argv", argv), redirect_stderr(StringIO()) as stderr:
                        self.assertEqual(delivery.main(), 2)
                    self.assertIn(str(output), stderr.getvalue())
                    self.assertEqual({entry.name for entry in output.iterdir()}, filenames)
                    for name in filenames:
                        self.assertEqual((output / name).read_bytes(), b"retained evidence\n")

    def test_regrade_checks_manifest_and_frozen_digest_before_grading(self):
        case = SimpleNamespace(manifest={"case": "fixture", "image_id": "pinned-image"})
        submission = self.root / "submission.patch"
        submission.write_bytes(b"saved patch")
        delivery.write_json(self.root / "submission.json",
                            {"case": case.manifest, "sha256": delivery.sha256(submission.read_bytes())})
        with patch.object(delivery, "grade", return_value={"status": "passed"}) as grade:
            self.assertEqual(delivery.regrade(case, self.root, submission), {"status": "passed"})
            grade.assert_called_once_with(case, b"saved patch", self.root)
            submission.write_bytes(b"modified patch")
            with self.assertRaisesRegex(delivery.EvaluationError, "recorded SHA-256"):
                delivery.regrade(case, self.root, submission)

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
                                            "FIXTURE_SOLVER": mode}),
                    patch.object(delivery, "SETUP_SECONDS", 0.1 if mode == "setup-timeout" else 5),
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
