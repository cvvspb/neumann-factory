from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CHECK = Path(__file__).resolve().parents[1] / "tools/check_readme.py"


class ReadmeLandingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "test@example.org")
        self.git("config", "user.name", "Test")
        self.readme = self.root / "README.md"
        self.readme.write_text("# Project\n")
        (self.root / "docs").mkdir()
        (self.root / "docs/README.md").write_text("## Try it!\n## Try it!\n```\n# Hidden\n```\n")
        (self.root / "docs/a b.png").write_bytes(b"png")
        (self.root / ".gitignore").write_text("ignored.md\n")
        self.tip = self.commit()
        self.git("switch", "--detach", "-q")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def commit(self, text=None):
        if text is not None:
            self.readme.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "Fixture")
        return self.git("rev-parse", "HEAD")

    def check(self, expected, candidate=None):
        result = subprocess.run([sys.executable, CHECK, self.tip, candidate or self.git("rev-parse", "HEAD")],
                                cwd=self.root, capture_output=True, text=True)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, expected, output)
        return output

    def test_only_diff_and_local_links_for_multiple_readme_edits(self):
        self.commit("# Revised\n")
        candidate = self.commit(
            "# Revised\n[Home](#revised) [Docs](docs/) [See][guide]\n"
            "[guide]: ./docs/README.md#try-it-1\n![image](docs/a%20b.png)\n"
            "[External](https://example.invalid) `[ignore](missing)`\n"
            "~~~md\n[example](missing)\n~~~\n")
        output = self.check(0)
        self.assertIn(f"git diff --check {self.tip} {candidate}", output)
        self.assertIn("4 local links checked", output)
        self.assertIn("Skipping unit and OpenSpec", output)
        self.assertEqual(self.git("rev-parse", "main"), self.tip)
        self.assertFalse(self.git("status", "--porcelain"))

    def test_broken_links_block_even_if_the_target_exists_locally(self):
        (self.root / "ignored.md").write_text("# Exists\n")
        self.commit("[ignored](ignored.md) [case](docs/readme.md) [bad](#absent)\n"
                    "[guide]: docs/README.md#hidden\n![image](../image.png)\n")
        output = self.check(1)
        for link in ("ignored.md", "docs/readme.md", "#absent", "docs/README.md#hidden", "../image.png"):
            self.assertIn(link, output)

    def test_whitespace_failure_blocks_landing(self):
        self.commit("New line  \n")
        self.assertIn("trailing whitespace", self.check(1))

    def test_reference_without_a_definition_blocks_landing(self):
        self.commit("[Guide][instructions]\n")
        self.assertIn("missing reference [instructions]", self.check(1))

    def test_full_checks_for_nested_mixed_and_reverted_changes(self):
        self.check(3)  # No change.
        nested = self.root / "docs/README.md"
        original = nested.read_bytes()
        nested.write_text("Nested\n")
        self.commit()
        self.check(3)
        self.commit("Top level too\n")
        self.check(3)
        nested.write_bytes(original)
        self.commit()
        self.check(3)

    def test_full_checks_for_rename_and_file_type_change(self):
        self.readme.rename(self.root / "readme-old.md")
        self.commit()
        self.check(3)
        self.git("switch", "--detach", "-q", self.tip)
        self.readme.unlink()
        self.readme.symlink_to("docs/README.md")
        self.commit()
        self.check(3)

    def test_changed_checkout_and_moved_target_block_the_old_check(self):
        candidate = self.commit("Updated\n")
        self.check(0)
        self.readme.write_text("Dirty\n")
        self.check(1)
        self.commit()
        self.check(1, candidate)
        self.git("branch", "-f", "main", candidate)
        self.assertIn("recorded tip", self.check(1))
        self.tip = candidate
        self.check(0)

    def test_merge_commit_cannot_qualify(self):
        candidate = self.commit("Updated\n")
        self.git("switch", "--detach", "-q", self.tip)
        self.git("merge", "-q", "--no-ff", "-m", "Merge", candidate)
        self.assertIn("merge commit", self.check(1))
