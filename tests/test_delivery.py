import json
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
