"""Landing edits to the root README with tools/land.py --readme, checked by their diff and links alone."""
import json
from pathlib import Path
import unittest

from commands import write_command
from factory_case import plant_stray_modules
from landing_case import LandingFixture


class ReadmeLandingTests(LandingFixture):
    kind = ("--readme",)
    branch = "codex/readme"

    def setUp(self):
        super().setUp()
        self.write(self.primary, "README.md", "# Project\n")
        self.write(self.primary, "docs/README.md", "## Try it!\n## Try it!\n```\n# Hidden\n```\n")
        self.write(self.primary, "docs/a b.png", "png")
        self.base = self.commit(self.primary)
        self.project = self.area / "readme checkout"
        self.git(self.primary, "worktree", "add", "-q", "-b", self.branch, self.project)
        # Neither the configured checks nor OpenSpec have a part in this landing.
        for name in ("fixture-check", "pnpm"):
            write_command(self.bin / name, "#!/bin/sh\nexit 1\n")

    def edit(self, text, name="README.md"):
        self.write(self.project, name, text)
        return self.commit(self.project)

    def restart(self):
        self.git(self.project, "reset", "-q", "--hard", self.base)

    def outputs(self, attempt):
        return "".join(path.read_text() for path in attempt.parent.glob("checks-*/*/std*"))

    def test_edits_land_with_the_diff_and_link_checks_and_the_branch_goes(self):
        factory = self.copy_factory(self.area)
        plant_stray_modules(factory, factory / "tools")
        self.edit("# Revised\n")
        feature = self.edit(
            "# Revised\n[Home](#revised) [Docs](docs/) [See][guide]\n"
            "[guide]: ./docs/README.md#try-it-1\n![image](docs/a%20b.png)\n"
            "[External](https://example.invalid) `[ignore](missing)`\n"
            "~~~md\n[example](missing)\n~~~\n")
        tip = self.advance()
        attempt = self.prepare()
        prepared = self.prepared(attempt)
        self.assertEqual([check["id"] for check in prepared["checks"]], ["diff", "links"])
        landed = self.land(attempt)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD~2"), tip)
        self.assertIn("4 local links checked", self.outputs(attempt))
        self.assertEqual(attempt.parents[1], self.landings)
        self.assertFalse(self.archive.exists())
        self.assertFalse(self.project.exists() or Path(prepared["worktree"]).exists())
        self.assertFalse(self.git(self.primary, "branch", "--list", self.branch))
        self.assertIn(feature, self.git(self.primary, "bundle", "list-heads", attempt.with_name("feature.bundle")))
        self.invoke("cleanup", attempt)

    def test_broken_links_references_and_whitespace_block_landing(self):
        self.write(self.project, "exists.ignored", "# Exists\n")
        cases = {
            "[ignored](exists.ignored) [case](docs/readme.md) [bad](#absent)\n"
            "[guide]: docs/README.md#hidden\n![image](../image.png)\n":
                ("links", ("exists.ignored", "docs/readme.md", "#absent", "docs/README.md#hidden", "../image.png")),
            "New line  \n": ("diff", ("trailing whitespace",)),
            "[Guide][instructions]\n": ("links", ("missing reference [instructions]",)),
        }
        for text, (check, problems) in cases.items():
            with self.subTest(text=text):
                self.edit(text)
                attempt = self.prepare()
                self.land(attempt, error=f"Required checks failed: {check} (failed")
                for problem in problems:
                    self.assertIn(problem, self.outputs(attempt))
                self.restart()
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), self.base)

    def test_any_other_change_in_the_history_is_refused(self):
        refused = "Any other change needs a run"
        self.prepare(error=refused)  # No change.
        original = (self.project / "docs/README.md").read_text()
        self.edit("Nested\n", "docs/README.md")
        self.prepare(error=refused)
        self.edit("Top level too\n")
        self.prepare(error=refused)
        self.edit(original, "docs/README.md")  # The net change is the root README again.
        self.prepare(error=refused)
        self.restart()
        (self.project / "README.md").rename(self.project / "readme-old.md")
        self.commit(self.project)
        self.prepare(error=refused)
        self.restart()
        (self.project / "README.md").unlink()
        (self.project / "README.md").symlink_to("docs/README.md")
        self.commit(self.project)
        self.prepare(error=refused)
        self.restart()
        edited = self.edit("Updated\n")
        self.restart()
        self.git(self.project, "merge", "-q", "--no-ff", "-m", "Merge", edited)
        merge = self.git(self.project, "rev-parse", "HEAD")
        self.prepare(error=f"Merge commit {merge} is not on local main")
        self.assertFalse(self.landings.exists())
        self.restart()
        self.edit("Updated\n")
        self.edit("# Project\n")
        self.prepare(error="The README edits cancel out")

    def test_a_checkout_with_runs_or_other_work_is_refused(self):
        self.edit("Updated\n")
        run = self.project / ".agent/runs/run/run.json"
        self.write(self.project, run.relative_to(self.project), "{}")
        self.prepare(error="This checkout holds runs")
        run.unlink()
        run.parent.rmdir()
        dirty = self.write(self.project, "untracked", "keep")
        self.prepare(error="dirty or has drifted")
        dirty.unlink()
        attempt = self.prepare()
        run.parent.mkdir()
        self.land(attempt, error="A run was added to or removed from the feature checkout")
        run.parent.rmdir()
        self.edit("Updated again\n")
        self.land(attempt, error="dirty or has drifted")
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), self.base)

    def test_a_moved_target_needs_a_new_candidate_and_a_resolution_stays_in_scope(self):
        self.edit("# Project\nMine\n")
        first = self.prepare()
        tip = self.advance("README.md", "# Project\nTheirs\n")
        self.land(first, error="Target moved")
        attempt = self.prepare(error="rebase failed")
        candidate = Path(self.prepared(attempt)["worktree"])
        self.write(candidate, "README.md", "# Project\nTheirs\nMine\n")
        self.write(candidate, "docs/README.md", "Another change\n")
        self.git(candidate, "add", "-A")
        self.git(candidate, "-c", "core.editor=true", "rebase", "--continue")
        self.invoke("finish-prepare", attempt, error="Any other change needs a run")
        self.git(candidate, "reset", "-q", "--soft", tip)
        self.git(candidate, "restore", "--staged", "--worktree", "docs/README.md")
        self.git(candidate, "commit", "-qm", "Resolved")
        self.invoke("finish-prepare", attempt)
        landed = self.land(attempt)
        self.assertEqual((self.primary / "README.md").read_text(), "# Project\nTheirs\nMine\n")
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)
        # The candidate of the first attempt went too.
        self.assertFalse(Path(self.prepared(first)["worktree"]).exists())

    def test_an_interrupted_cleanup_continues_from_the_same_record(self):
        self.edit("Updated\n")
        attempt = self.prepare()
        hook = self.area / "hooks/reference-transaction"
        hook.parent.mkdir()
        write_command(hook, f"#!/bin/sh\ntest \"$1\" != prepared || ! grep -q refs/heads/{self.branch}\n")
        landed = self.land(attempt, error="Cleanup incomplete")
        self.assertFalse(self.project.exists())
        self.assertTrue(self.git(self.primary, "branch", "--list", self.branch))
        hook.unlink()
        self.invoke("cleanup", attempt)
        self.assertFalse(self.git(self.primary, "branch", "--list", self.branch))
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)
        self.assertEqual(json.loads(attempt.with_name("update.json").read_bytes())["after"]["head"], landed)


if __name__ == "__main__":
    unittest.main()
