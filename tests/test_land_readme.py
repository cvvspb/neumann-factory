"""Landing edits to the root README with tools/land.py --readme, checked by their diff and links alone."""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import json
from pathlib import Path
import subprocess
import unittest

from commands import write_command
from factory_case import plant_stray_modules
from landing_case import SOURCE, LandingFixture


# Each text with the links to check and the headings that a link can lead to. Links named "code" stand in code.
# Links named "unsure" and the headings beside them may be code, so the links are checked and the headings do not count.
TEXTS = (
    # Quotes
    ("> ```md\n> # Demo\n> [x](code)\n> ```\n", "", ""),
    ("> # Real\n> [x](target)\n", "target", "real"),
    ("> > ~~~\n> > # Demo\n> > ~~~\n> > # Real\n", "", "real"),
    ("> ```\n> # Demo\n> [x](unsure)\n\n# Real\n", "unsure", "real"),
    ("> [x](\ntarget)\n", "target", ""),
    # Lists
    ("- Section\n\n    [x](target)\n", "target", ""),
    ("- Section\n\n      [x](code)\n      # Demo\n", "", ""),
    ("- Section\n\nText\n\n    [x](code)\n", "", ""),
    ("10. Section\n\n    [x](target)\n\n        [y](code)\n", "target", ""),
    ("1. a\n2. b\n\n   # Real\n", "", "real"),
    ("Text\n14. no list\n\n    # Demo\n", "", ""),
    ("-\n\n    # Demo\n", "", ""),
    ("-\n  >\n\n    [x](target)\n", "target", ""),
    ("- a\n  1. b\n\n      [x](target)\n\n         [y](code)\n", "target", ""),
    ("- > # Real\n  > ```\n  > # Demo\n  > ```\n", "", "real"),
    ("> - a\n>\n>     [x](target)\n>\n>       [y](code)\n", "target", ""),
    # Fences and indented code
    ("Text\n\n    [x](code)\n    # Demo\n", "", ""),
    ("- a\n\n    ```\n    [x](code)\n    # Demo\n    ```\n\n  [y](target)\n  # Real\n", "target", "real"),
    ("- ```\n  # Demo\n  [x](unsure)\n[y](target)\n", "unsure target", ""),
    ("```\n# Demo\n[x](unsure)\n", "unsure", ""),
    ("~~~ a`b\n```\n# Demo\n[x](code)\n~~~\n# Real\n", "", "real"),
    ("````\n```\n# Demo\n````\n[x](target)\n", "target", ""),
    ("``` [x](code) ```\n[y](target)\n", "target", ""),
    # Tabs
    ("-\ta\n\n\t[x](target)\n\n\t\t[y](code)\n", "target", ""),
    (">\t# Real\n\n>\t\t[x](code)\n", "", "real"),
    # HTML
    ("<details>\n# Demo\n[x](unsure)\n\n# Real\n", "unsure", "real"),
    ("<!--\n\n# Demo\n-->\n# Real\n", "", "real"),
    ("<div>\n```\n\n[x](target)\n```\n\n# Unsure\n", "target", ""),
    ("<div>\n- ```\n[x](unsure)\n- ```\n", "unsure", ""),
    ("- <b>a</b>\n- b\n\n# Real\n", "", "real"),
    # Code spans
    ("a | b\n--- | ---\n` | [x](target)\n` | c\n", "target", ""),
    ("\\\\`[x](code)` [y](target) `[z](code)`\n", "target", ""),
)


# The files that tell agents and contributors what to do.
INSTRUCTIONS = ("AGENTS.md", "README.md", "GLOSSARY.md", "docs/*.md", "evaluation/README.md", "roles/*.md",
                "skills/**/*.md", "workflows/*.md")


class LinkCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        loader = SourceFileLoader("readme_links", str(SOURCE / "tools/readme_links.py"))
        cls.checker = module_from_spec(spec_from_loader(loader.name, loader))
        loader.exec_module(cls.checker)

    def test_code_and_prose_are_told_apart_and_doubt_refuses(self):
        for text, links, anchors in TEXTS:
            with self.subTest(text=text):
                found, undefined = self.checker.references(text)
                self.assertEqual((" ".join(name for _, name in found), undefined), (links, []))
                self.assertEqual(" ".join(sorted(self.checker.headings(text))), anchors)

    def test_links_start_in_the_folder_of_their_file(self):
        files = {"docs/a.md": "# A\n[b](b.md#b) [up](../README.md#top) [own](#a) [folder](../docs/)\n",
                 "docs/b.md": "# B\n[a](docs/a.md)\n[up](../README.md#gone)\n", "README.md": "# Top\n"}
        paths = {"docs", *files}
        self.assertEqual(self.checker.check_links("docs/a.md", paths, files.get), 4)
        with self.assertRaises(ValueError) as raised:
            self.checker.check_links("docs/b.md", paths, files.get)
        self.assertEqual(str(raised.exception), "docs/b.md:2: missing target docs/a.md\n"
                                                "docs/b.md:3: missing heading ../README.md#gone")

    def test_links_in_the_instruction_files_lead_somewhere(self):
        listed = subprocess.check_output(["git", "ls-files", "-coz", "--exclude-standard"], cwd=SOURCE).decode()
        files = {name for name in listed.split("\0") if name and (SOURCE / name).exists()}
        paths = files | {str(parent) for name in files for parent in Path(name).parents}
        for pattern in INSTRUCTIONS:
            names = sorted({path.relative_to(SOURCE).as_posix() for path in SOURCE.glob(pattern)} & files)
            self.assertTrue(names, pattern)
            for name in names:
                with self.subTest(name=name):
                    self.checker.check_links(name, paths, lambda path: (SOURCE / path).read_text())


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
        landed = self.land(attempt)
        request, = attempt.parent.glob("checks-*/request.json")
        self.assertEqual([check["id"] for check in json.loads(request.read_bytes())["checks"]], ["diff", "links"])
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
            # Links that go on in the next line of their paragraph. Code stays out, and the two lone ` marks are in
            # different blocks, so they are no code either.
            "A [split](\nnext-line) link, a [split\ntext](text-line), `code\n[span](code-1)` and a ` mark\n"
            "- An [item](\n    item-line)\n    ```\n    [fenced](code-2)\n    ```\n- Another ` mark\n\n"
            "> A [quoted](\n> <quote-line> \"With\n> a title\")\n\n![image](\n  image-line)\n\n"
            "[definition]:\n  definition-line\n\n    [indented](\n    code-3)\n\n[Use][the\nlabel]\n":
                ("links", ("README.md:1: missing target next-line", "README.md:3: missing target text-line",
                           "README.md:5: missing target item-line", "README.md:12: missing target quote-line",
                           "README.md:16: missing target image-line", "README.md:19: missing target definition-line",
                           "README.md:25: missing reference [the label]")),
            "> ```md\n> # Demo\n> ```\n\n[See](#demo)\n": ("links", ("README.md:5: missing heading #demo",)),
            "- Section\n\n    [See](missing.md)\n": ("links", ("README.md:3: missing target missing.md",)),
        }
        for text, (check, problems) in cases.items():
            with self.subTest(text=text):
                self.edit(text)
                attempt = self.prepare()
                self.land(attempt, error=f"Required checks failed: {check} (failed")
                for problem in problems:
                    self.assertIn(problem, self.outputs(attempt))
                self.assertNotIn("code-", self.outputs(attempt))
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
        for empty in ("--run", "--specs"):
            self.prepare(empty, "", error="letters, digits" if empty == "--run" else "invalid change name")
        self.assertFalse(self.landings.exists())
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

    def test_a_record_changed_by_hand_lands_nothing_else(self):
        self.edit("[Broken](missing)\n")
        attempt = self.prepare()
        saved = [key for key in self.prepared(attempt) if key.endswith("checks")]
        with self.damage(attempt, **{key: [] for key in saved}):
            self.land(attempt, error="Required checks failed: links (failed")
        candidate = Path(self.prepared(attempt)["worktree"])
        self.write(candidate, "README.md", "Fixed\n")
        self.write(candidate, "docs/README.md", "Another change\n")
        head = self.commit(candidate)
        observed = {**self.prepared(attempt)["candidate"], "head": head}
        with self.damage(attempt, candidate=observed):
            self.land(attempt, error="Any other change needs a run")
        with self.damage(attempt, candidate=observed, scope=None):
            self.land(attempt, error="fits no kind of landing")
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), self.base)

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
