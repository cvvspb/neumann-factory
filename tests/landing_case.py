"""A completed feature checkout beside its primary one, ready to land. All commands use an isolated home."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

from commands import write_command
from run_records import write_run

SOURCE = Path(__file__).resolve().parents[1]
SCRIPT = SOURCE / "tools/land.py"
BRANCH = "codex/example"
RETIRED_SPEC = "openspec/specs/retired/spec.md"


class LandingFixture(unittest.TestCase):
    change = "example"
    archive_name = "2026-12-19-example"
    script = SCRIPT
    branch = BRANCH
    kind = ("--run", "run")

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="local-landing-")
        self.addCleanup(temporary.cleanup)
        self.area = Path(temporary.name).resolve()
        self.home = self.area / "home"
        self.home.mkdir()
        self.primary = self.area / "primary"
        self.project = self.area / "feature checkout"
        self.bin = self.area / "bin"
        self.bin.mkdir()
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        self.env.update(HOME=str(self.home), XDG_CONFIG_HOME=str(self.home), TMPDIR=str(self.area),
                        GIT_CONFIG_NOSYSTEM="1", PATH=str(self.bin) + os.pathsep + os.environ["PATH"])
        self.primary.mkdir()
        self.git(self.primary, "init", "-q", "-b", "main")
        self.git(self.primary, "config", "user.name", "Fixture")
        self.git(self.primary, "config", "user.email", "fixture@example.invalid")
        self.git(self.primary, "config", "core.hooksPath", str(self.area / "hooks"))
        self.write(self.primary, ".gitignore", "/.agent/runs/\n/node_modules/\n*.ignored\n")
        self.write(self.primary, "shared", "base\n")
        self.checks = [
            {"id": "first", "argv": ["fixture-check", "first"], "cwd": "checks", "timeout_seconds": 2},
            {"id": "second", "argv": ["fixture-check", "second"], "timeout_seconds": 2},
        ]
        self.config = {"project_id": "factory-fixture", "framework_ref": "0" * 40, "documents": ["shared"],
                       "checks": self.checks}
        self.write(self.primary, ".agent/project.json", json.dumps(self.config))
        self.write(self.primary, "checks/file", "directory for the configured check")
        self.write(self.primary, RETIRED_SPEC, "## Requirements\n\n### Requirement: Retire me\n")
        self.base = self.commit(self.primary)
        self.git(self.primary, "worktree", "add", "-b", BRANCH, self.project)
        active = f"openspec/changes/{self.change}"
        self.proposal = f"{active}/proposal.md"
        self.write(self.project, self.proposal, "accepted")
        self.write(self.project, f"{active}/specs/cap/spec.md", "delta")
        self.write(self.project, f"{active}/specs/retired/spec.md",
                   "## REMOVED Requirements\n\n### Requirement: Retire me\n")
        self.write(self.project, "shared", "feature\n")
        self.write(self.project, "new.ignored", "committed feature output")
        self.git(self.project, "add", "-f", "new.ignored")
        self.feature = self.commit(self.project)
        self.make_run("run", "complete", self.feature)
        write_command(self.bin / "pnpm", f"""#!/bin/sh
set -eu
test "$pnpm_config_verify_deps_before_run" = false
test "$1 $2 $4" = 'spec archive --yes'
openspec "$@"
""")
        self.openspec = self.primary / "node_modules/.bin/openspec"
        self.openspec.parent.mkdir(parents=True)
        write_command(self.openspec, f"""#!/bin/sh
set -eu
mkdir -p openspec/changes/archive openspec/specs/cap
if [ "$3" != {self.change} ]; then mv "openspec/changes/$3" "openspec/changes/archive/2026-12-19-$3"; exit 0; fi
cp {active}/specs/cap/spec.md openspec/specs/cap/spec.md
rm {RETIRED_SPEC}
mv {active} openspec/changes/archive/{self.archive_name}
""")
        lock = shlex.quote(str(self.primary / ".git/neumann-factory/refs/heads/main.lock"))
        self.checker = write_command(self.bin / "fixture-check", f"""#!/bin/sh
set -eu
test ! -d {lock} || exit 89
if [ "$1" = first ]; then test -f file; fi
printf 'checked %s\n' "$1"
""")
        self.archive = self.home / ".local/share/neumann-factory/archive/factory-fixture/.agent/runs"
        self.landings = self.archive.parents[1] / "landings"
        self.lock = self.primary / ".git/neumann-factory/refs/heads/main.lock"

    def write(self, root, name, body):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
        return path

    def git(self, root, *args):
        return subprocess.run(["git", "-C", str(root), *args], env=self.env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, root):
        self.git(root, "add", "-A")
        self.git(root, "commit", "-qm", "fixture commit")
        return self.git(root, "rev-parse", "HEAD")

    def make_run(self, run, phase, candidate, **extra):
        agreement = extra.pop("agreement", f"Deliver the accepted change at {self.proposal}.\n")
        return write_run(self.project / ".agent/runs" / run, project=self.project, config=self.config,
                         base=self.base, candidate=candidate, phase=phase, agreement=agreement, **extra)

    def advance(self, name="other", value="other feature\n"):
        self.write(self.primary, name, value)
        return self.commit(self.primary)

    def copy_factory(self, into):
        """Run the script from a copy that a test can change. Return the copy's root."""
        factory = into / "factory"
        for folder in ("tools", "neumann_factory", "roles"):
            shutil.copytree(SOURCE / folder, factory / folder, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(SOURCE / "neumann-factory", factory)
        self.script = factory / "tools/land.py"
        return factory

    def invoke(self, *args, error=None):
        result = subprocess.run([sys.executable, self.script, *args], cwd=self.area,
                                env=self.env, capture_output=True, text=True, timeout=30)
        if error is None:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn(error, result.stderr)
        return result.stdout

    def prepare(self, *kind, error=None):
        output = self.invoke("prepare", "--project", self.project, "--feature-branch", self.branch,
                             *(kind or self.kind), error=error)
        return next((Path(line.removeprefix("Attempt: ")) for line in output.splitlines()
                     if line.startswith("Attempt: ")), None)

    def prepared(self, attempt):
        return json.loads(attempt.read_text())

    @contextmanager
    def damage(self, attempt, **changes):
        """Change values of the attempt record by hand for a while."""
        original = attempt.read_text()
        attempt.write_text(json.dumps({**json.loads(original), **changes}))
        try:
            yield
        finally:
            attempt.write_text(original)

    def land(self, attempt, *, candidate=None, error=None):
        prepared = self.prepared(attempt)["candidate"]["head"]
        self.invoke("land", attempt, "--candidate", candidate or prepared, error=error)
        return prepared

    def archived(self, attempt):
        return self.archive / "run/artifacts" / attempt.parent.name / "attempt.json"

    def assert_prepared_archive(self, attempt, prior, tip):
        prepared = self.prepared(attempt)
        candidate = Path(prepared["worktree"])
        proposal = f"openspec/changes/archive/{self.archive_name}/proposal.md"
        self.assertEqual(self.git(candidate, "show", f"HEAD:{proposal}"), "accepted")
        self.assertFalse(self.git(candidate, "ls-files", "--", self.proposal))
        self.assertFalse(self.git(candidate, "diff", "--name-only", prepared["replayed"], "HEAD", "--", prior))
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), tip)
