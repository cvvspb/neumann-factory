"""The operating guide's cleanup recipe."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from textwrap import dedent
import unittest

from factory_case import SOURCE, commit, git, make_repo, plant_other_package, plant_stray_modules
from run_records import write_run


class FeatureCleanupTests(unittest.TestCase):
    """Exercise the operating guide's cleanup commands in disposable repositories."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="feature-cleanup-")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.primary = self.home / "primary"
        self.project = self.home / "feature checkout"
        make_repo(self.primary)
        (self.primary / ".gitignore").write_text("/.agent/runs/\n")
        commit(self.primary)
        git(self.primary, "worktree", "add", "-b", "codex/example", self.project)
        (self.project / "feature").write_text("verified")
        commit(self.project)
        self.tip = git(self.project, "rev-parse", "HEAD")
        git(self.primary, "branch", "unrelated", self.tip)
        self.save_run("complete", self.tip)
        self.archive = self.home / ".local/share/neumann-factory/archive/project/.agent/runs/example"

    def save_run(self, phase, candidate):
        config = {"project_id": "project", "checks": [{"id": "unit", "argv": ["true"]}]}
        write_run(self.project / ".agent/runs/example", project=self.project, config=config, base=candidate,
                  candidate=candidate, phase=phase)

    def cleanup_feature(self, **overrides):
        guide = (SOURCE / "docs/OPERATING_GUIDE.md").read_text()
        blocks = (part.partition("```")[0] for part in guide.split("```sh\n")[1:])
        recipe, = (block for block in blocks if 'git worktree remove "$PROJECT"' in block)
        landed = git(self.primary, "rev-parse", "main")
        env = dict(os.environ, HOME=str(self.home), PRIMARY=str(self.primary), PROJECT=str(self.project),
                   FACTORY=str(SOURCE), PROJECT_ID="project", RUN="example", TARGET_REF="refs/heads/main",
                   FEATURE_BRANCH="codex/example", FEATURE_COMMIT=self.tip,
                   CANDIDATE=landed, INTEGRATED_COMMIT=landed)
        env.update(overrides)
        result = subprocess.run(["sh", "-c", dedent(recipe)], cwd=self.primary,
                                env=env, capture_output=True, text=True)
        self.assertEqual(git(self.primary, "rev-parse", "main"), landed)
        self.assertEqual(git(self.primary, "rev-parse", "unrelated"), self.tip)
        return result

    def test_stray_files_in_the_factory_folder_never_replace_a_module(self):
        git(self.primary, "merge", "--ff-only", self.tip)
        factory = self.home / "factory"
        shutil.copytree(SOURCE / "neumann_factory", factory / "neumann_factory")
        plant_stray_modules(factory)
        result = self.cleanup_feature(FACTORY=str(factory), PYTHONPATH=plant_other_package(self.home))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.project.exists())

    def test_delivery_removes_only_the_landed_branch_and_worktree(self):
        git(self.primary, "merge", "--ff-only", self.tip)
        result = self.cleanup_feature()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.archive / "run.json").is_file())
        self.assertFalse(self.project.exists())
        self.assertFalse(git(self.primary, "branch", "--list", "codex/example"))

    def test_replayed_source_can_be_recovered_from_archive(self):
        (self.primary / "other").touch()
        commit(self.primary)
        git(self.primary, "cherry-pick", self.tip)
        result = self.cleanup_feature()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(git(self.primary, "branch", "--list", "codex/example"))
        restored = self.home / "restored"
        git(self.home, "clone", "--no-local", "--single-branch", self.primary, restored)
        self.assertNotIn(self.tip, git(restored, "rev-list", "--all"))
        git(restored, "fetch", self.archive / "artifacts/feature.bundle", "refs/heads/codex/example")
        self.assertEqual(git(restored, "rev-parse", "FETCH_HEAD"), self.tip)

    def test_failed_prerequisites_preserve_worktree_and_branch(self):
        self.assertNotEqual(self.cleanup_feature(INTEGRATED_COMMIT=self.tip, CANDIDATE=self.tip).returncode, 0)
        git(self.primary, "merge", "--ff-only", self.tip)
        self.assertNotEqual(self.cleanup_feature(FEATURE_BRANCH="main").returncode, 0)
        git(self.primary, "worktree", "lock", self.project)
        self.assertNotEqual(self.cleanup_feature().returncode, 0)
        git(self.primary, "worktree", "unlock", self.project)
        (self.archive / "run.json").write_text("different")
        self.assertNotEqual(self.cleanup_feature().returncode, 0)
        self.assertEqual(git(self.project, "symbolic-ref", "HEAD"), "refs/heads/codex/example")

    def test_incomplete_or_stale_run_cannot_authorize_cleanup(self):
        git(self.primary, "merge", "--ff-only", self.tip)
        for phase, commit_id in [("verifying", self.tip), ("complete", git(self.primary, "rev-parse", "HEAD^"))]:
            self.save_run(phase, commit_id)
            self.assertIn("must cover the recorded feature tip", self.cleanup_feature().stderr)
            self.assertEqual(git(self.project, "rev-parse", "HEAD"), self.tip)

    def test_new_work_on_the_branch_survives(self):
        git(self.primary, "merge", "--ff-only", self.tip)
        (self.project / "new").touch()
        self.assertNotEqual(self.cleanup_feature().returncode, 0)
        commit(self.project)
        self.assertNotEqual(self.cleanup_feature().returncode, 0)
        self.assertTrue((self.project / "new").exists())
        self.assertNotEqual(git(self.primary, "rev-parse", "codex/example"), self.tip)

    def test_another_checkout_keeps_the_branch(self):
        git(self.primary, "merge", "--ff-only", self.tip)
        other = self.home / "second"
        git(self.primary, "worktree", "add", "--force", other, "codex/example")
        self.assertNotEqual(self.cleanup_feature().returncode, 0)
        self.assertEqual(git(other, "rev-parse", "HEAD"), self.tip)
