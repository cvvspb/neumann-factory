"""Repository delivery fixtures. All Git and check commands use isolated homes."""
import fcntl
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

from factory_case import plant_other_package, plant_stray_modules
from run_records import REVIEW, write_run
from stand_in_agents import StandInAgents

SOURCE = Path(__file__).resolve().parents[1]
SCRIPT = SOURCE / "tools/land.py"
BRANCH = "codex/example"
RETIRED_SPEC = "openspec/specs/retired/spec.md"


class LandingFixture(unittest.TestCase):
    change = "example"
    archive_name = "2026-12-19-example"
    script = SCRIPT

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
        self.write(self.bin, "pnpm", f"""#!/bin/sh
set -eu
test "$pnpm_config_verify_deps_before_run" = false
test "$1 $2 $4" = 'spec archive --yes'
openspec "$@"
""").chmod(0o755)
        self.write(self.primary, "node_modules/.bin/openspec", f"""#!/bin/sh
set -eu
mkdir -p openspec/changes/archive openspec/specs/cap
if [ "$3" != {self.change} ]; then mv "openspec/changes/$3" "openspec/changes/archive/2026-12-19-$3"; exit 0; fi
cp {active}/specs/cap/spec.md openspec/specs/cap/spec.md
rm {RETIRED_SPEC}
mv {active} openspec/changes/archive/{self.archive_name}
""").chmod(0o755)
        lock = shlex.quote(str(self.primary / ".git/neumann-factory/refs/heads/main.lock"))
        self.write(self.bin, "fixture-check", f"""#!/bin/sh
set -eu
test ! -d {lock} || exit 89
if [ "$1" = first ]; then test -f file; fi
printf 'checked %s\n' "$1"
""").chmod(0o755)
        self.archive = self.home / ".local/share/neumann-factory/archive/factory-fixture/.agent/runs"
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

    def invoke(self, *args, error=None):
        result = subprocess.run([sys.executable, self.script, *args], cwd=self.area,
                                env=self.env, capture_output=True, text=True, timeout=30)
        if error is None:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn(error, result.stderr)
        return result.stdout

    def prepare(self, *, error=None):
        output = self.invoke("prepare", "--project", self.project, "--feature-branch", BRANCH,
                             "--run", "run", error=error)
        return next((Path(line.removeprefix("Attempt: ")) for line in output.splitlines()
                     if line.startswith("Attempt: ")), None)

    def prepared(self, attempt):
        return json.loads(attempt.read_text())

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


class LandingTests(LandingFixture):
    def test_prepare_reads_original_assignment_when_specs_were_already_landed(self):
        self.git(self.primary, "merge", "--ff-only", self.feature)
        self.base = self.feature
        self.write(self.project, "implementation", "feature implementation")
        self.feature = self.commit(self.project)
        self.make_run("run", "complete", self.feature)
        self.assert_prepared_archive(self.prepare(), "implementation", self.base)

    def test_stray_files_beside_the_script_never_replace_a_module(self):
        factory = self.area / "factory"
        for folder in ("tools", "neumann_factory"):
            shutil.copytree(SOURCE / folder, factory / folder)
        plant_stray_modules(factory, factory / "tools")
        self.script = factory / "tools/land.py"
        self.assertTrue(self.prepare().is_file())
        self.env.update(PYTHONSAFEPATH="1", PYTHONPATH=plant_other_package(self.area))
        self.assertTrue(self.prepare().is_file())

    def test_prepare_refuses_to_archive_target_edits_to_the_verified_change(self):
        self.git(self.primary, "merge", "--ff-only", self.feature)
        self.base = self.feature
        self.write(self.project, "implementation", "feature implementation")
        self.feature = self.commit(self.project)
        self.make_run("run", "complete", self.feature)
        tip = self.advance(self.proposal, "New target requirements")
        self.prepare(error="replayed OpenSpec change differs from the verified feature")
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), tip)
        self.assertEqual(self.git(self.project, "rev-parse", "HEAD"), self.feature)

    def test_prepare_rejects_a_tampered_original_assignment(self):
        record = self.project / ".agent/runs/run/run.json"
        original = record.parent / "assignments/001.md"
        original.write_text("Altered original assignment.\n")
        self.prepare(error="Saved assignment altered or missing")
        self.assertFalse(list((record.parent / "artifacts").glob("landing-*")))

    def test_prepare_judges_the_run_with_the_factory_completion_rules(self):
        record = self.project / ".agent/runs/run/run.json"
        report = record.parent / f"artifacts/verifier-{REVIEW}/report.json"
        for path, problem in ((report, "Verifier report hash mismatch"),
                              (report.with_name("stdout.jsonl"), "Worker capture was altered"),
                              (record.parent / "checks/first/stdout", "Check output hash mismatch")):
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.write_text("altered")
                self.prepare(error=problem)
                path.write_bytes(original)
        saved = json.loads(record.read_bytes())
        reviewed, = saved["evidence"]["reports"]
        complete = reviewed["capture"]
        for capture in ([], complete[:1], complete[1:]):
            with self.subTest(capture=len(capture)):
                reviewed["capture"] = capture
                record.write_text(json.dumps(saved))
                self.prepare(error="Worker capture was altered, removed or left incomplete")
        reviewed["capture"] = complete
        invocation, = saved["sessions"]["invocations"]
        for identity, problem in (("broken-id", "(invocations)"),
                                  ("0b0b9a52-6f0e-4c39-a3c3-64f6a1f7a1d5", "(report producers)")):
            with self.subTest(identity=identity):
                invocation["id"] = identity
                record.write_text(json.dumps(saved))
                self.prepare(error=problem)
        invocation["id"] = REVIEW
        saved["evidence"]["review"] = {"pending": REVIEW, "report": None}
        record.write_text(json.dumps(saved))
        self.prepare(error="awaiting reconciliation")
        self.make_run("run", "building", self.feature, helper="0" * 64)
        self.prepare(error="Incomplete or invalid run record")
        record.write_text(json.dumps({"phase": "complete", "framework_revision": self.base}))
        self.prepare(error="does not use the sectioned run format")
        self.assertFalse(list(report.parents[1].glob("landing-*")))

    def test_prepare_accepts_a_run_pinned_to_another_factory_revision(self):
        self.make_run("run", "complete", self.feature, helper="0" * 64)
        attempt = self.prepare()
        landed = self.land(attempt)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)

    def test_evidence_changed_after_preparation_blocks_landing_and_cleanup(self):
        attempt = self.prepare()
        output = self.project / ".agent/runs/run/checks/first/stdout"
        original = output.read_bytes()
        output.write_text("altered")
        self.land(attempt, error="Run evidence missing or changed")
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), self.base)
        output.write_bytes(original)
        kept = self.write(self.project, "notes.ignored", "keep")
        landed = self.land(attempt, error="Ignored files prevent removal")
        kept.unlink()
        output.write_text("altered")
        self.invoke("cleanup", attempt, error="Run evidence missing or changed")
        self.assertTrue(self.project.exists())
        output.write_bytes(original)
        self.invoke("cleanup", attempt)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)

    def test_landing_that_changes_the_factory_sources_can_finish(self):
        script = self.area / "factory/tools/land.py"
        for name in ("tools", "neumann_factory"):
            shutil.copytree(SOURCE / name, script.parents[1] / name, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(SOURCE / "neumann-factory", script.parents[1])
        self.script = script
        attempt = self.prepare()
        for path in (script.parents[1] / "neumann_factory").glob("*.py"):
            path.write_text("raise RuntimeError('newer Factory sources')\n")
        self.land(attempt)
        self.assertFalse(self.project.exists())

    def test_a_delivery_can_have_no_openspec_change_or_several(self):
        self.make_run("run", "complete", self.feature, agreement="Fix the export. See openspec/changes/gone/proposal.md.\n")
        attempt = self.prepare()
        prepared = self.prepared(attempt)
        self.assertEqual((prepared["changes"], prepared["candidate"]["head"]), ([], self.feature))
        self.assertTrue((Path(prepared["worktree"]) / self.proposal).is_file())
        other = "openspec/changes/other/proposal.md"
        self.write(self.project, other, "also accepted")
        self.feature = self.commit(self.project)
        self.make_run("run", "complete", self.feature, agreement=f"Deliver {self.proposal} and `./{other}`.\n")
        attempt = self.prepare()
        self.assertEqual(list(self.prepared(attempt)["archived"]), ["example", "other"])
        landed = self.land(attempt)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)
        self.assertEqual(self.git(self.primary, "log", "--format=%s", "-2"),
                         "Archive OpenSpec change other\nArchive OpenSpec change example")
        self.assertFalse(self.project.exists())

    def test_finish_prepare_repeats_an_archive_that_a_resolution_dropped(self):
        other = "openspec/changes/other/proposal.md"
        self.write(self.primary, other, "accepted")
        base = self.commit(self.primary)
        self.git(self.project, "rebase", "-q", base)
        self.write(self.project, "openspec/changes/other/tasks.md", "tasks")
        self.feature = self.commit(self.project)
        self.make_run("run", "complete", self.feature, agreement=f"Deliver {self.proposal} and {other}.\n")
        self.advance(other, "edited on main")
        attempt = self.prepare(error="replayed OpenSpec change differs from the verified feature")
        prepared = self.prepared(attempt)
        candidate = Path(prepared["worktree"])
        first = prepared["archived"]["example"]
        self.assertFalse((candidate / self.proposal).exists())
        self.git(candidate, "checkout", "-q", "--detach", prepared["replayed"])
        self.write(candidate, other, "accepted")
        self.commit(candidate)
        self.invoke("finish-prepare", attempt)
        repeated = self.prepared(attempt)["archived"]
        self.assertNotEqual(repeated["example"]["commit"], first["commit"])
        landed = self.land(attempt)
        for active, archived in ((self.proposal, repeated["example"]), (other, repeated["other"])):
            self.assertEqual(self.git(self.primary, "ls-tree", "--name-only", landed, "--", active), "")
            self.assertTrue((self.primary / archived["archive"] / "proposal.md").is_file())

    def test_a_run_with_an_observer_turn_can_land(self):
        observer = {"id": "b7a1d1a0-6c1c-4a6e-9a55-0c0f6f0e7d11", "role": "observer", "context": {}, "requested": {},
                    "settlement": {"outcome": "lost", "report_id": None}}
        self.make_run("run", "complete", self.feature, invocations=(observer,))
        self.land(self.prepare())

    def test_prepare_refuses_work_that_main_already_contains(self):
        self.make_run("run", "complete", self.feature, agreement="Fix the export.\n")
        self.git(self.primary, "merge", "--ff-only", self.feature)
        self.prepare(error="Local main already contains the verified feature")

    def test_landing_shows_commits_that_the_verifier_did_not_see(self):
        attempt = self.prepare()
        self.assertEqual(self.prepared(attempt)["unseen"], [])
        tip = self.advance()
        output = self.invoke("prepare", "--project", self.project, "--feature-branch", BRANCH, "--run", "run")
        unseen = f"{tip[:7]} fixture commit"
        self.assertIn(f"Commits on local main that the Verifier did not see: 1\n  {unseen}", output)
        attempt = Path(output.split("Attempt: ")[-1].strip())
        output = self.invoke("land", attempt, "--candidate", self.prepared(attempt)["candidate"]["head"])
        self.assertIn(unseen, output)
        request, = self.archived(attempt).parent.glob("checks-*/request.json")
        self.assertEqual(json.loads(request.read_bytes())["unseen"], [unseen])

    def test_prepare_ignores_prior_archive_with_same_slug(self):
        prior = "openspec/changes/archive/2026-12-18-example/proposal.md"
        tip = self.advance(prior, "earlier proposal")
        self.assert_prepared_archive(self.prepare(), prior, tip)

    def test_replayed_delivery_archives_linked_runs_and_recovers_original_tip(self):
        tree = self.git(self.primary, "rev-parse", self.base + "^{tree}")
        linked = self.git(self.primary, "commit-tree", tree, "-p", self.base, "-m", "linked run")
        worker = {"id": "0b0b9a52-6f0e-4c39-a3c3-64f6a1f7a1d5", "role": "builder", "context": {}, "requested": {}}
        self.make_run("linked", "cancelled", linked, helper="0" * 64, invocations=[worker])
        lock = self.write(self.project, f".agent/runs/linked/artifacts/builder-{worker['id']}/worker.lock", "")
        with lock.open() as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            self.prepare(error="Run linked must be complete or cancelled")
        combined_checks = [*self.checks, {"id": "merged", "argv": ["fixture-check", "merged"]}]
        tip = self.advance(".agent/project.json", json.dumps({**self.config, "checks": combined_checks}))
        unrelated = self.git(self.primary, "rev-parse", "HEAD")
        self.git(self.primary, "branch", "unrelated", unrelated)
        attempt = self.prepare()
        prepared = self.prepared(attempt)
        self.assertEqual(prepared["tip"], tip)
        self.assertEqual(self.git(self.project, "rev-parse", "HEAD"), self.feature)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), tip)
        self.land(attempt, candidate=self.feature, error="exact prepared candidate")
        landed = self.land(attempt)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)
        self.assertTrue((self.primary / "openspec/specs/cap/spec.md").is_file())
        self.assertFalse(self.git(self.primary, "ls-files", "--", RETIRED_SPEC))
        archived = self.archived(attempt)
        self.assertFalse(self.project.exists())
        self.assertFalse(Path(prepared["worktree"]).exists())
        self.assertTrue((self.archive / "linked/run.json").is_file())
        receipt = json.loads(archived.with_name("update.json").read_text())
        evidence = archived.parent / receipt["checks"]
        self.assertEqual((evidence / "01-first/stdout").read_text(), "checked first\n")
        self.assertEqual((evidence / "03-merged/stdout").read_text(), "checked merged\n")
        observed = json.loads((evidence / "02-second/result.json").read_text())
        self.assertEqual(observed["before"], observed["after"])
        self.assertEqual(observed["after"]["head"], landed)
        self.assertFalse(self.git(self.primary, "branch", "--list", BRANCH))
        restored = self.area / "restored"
        self.git(self.area, "clone", "--no-local", "--single-branch", self.primary, restored)
        self.git(restored, "fetch", archived.with_name("feature.bundle"), "refs/heads/" + BRANCH)
        self.assertEqual(self.git(restored, "rev-parse", "FETCH_HEAD"), self.feature)
        self.git(restored, "fetch", archived.with_name("feature.bundle"), "refs/neumann-factory/landing/" + linked)
        self.assertEqual(self.git(restored, "rev-parse", "FETCH_HEAD"), linked)
        self.assertEqual(self.git(self.primary, "rev-parse", "unrelated"), unrelated)
        self.invoke("cleanup", archived)

    def test_stale_target_reprepare_and_conflicting_rebase(self):
        original = self.prepare()
        checker = self.bin / "fixture-check"
        check_script = checker.read_text()
        primary = shlex.quote(str(self.primary))
        checker.write_text(f"""#!/bin/sh
set -eu
if [ "$1" = first ]; then
    touch {primary}/other
    git -C {primary} add other
    git -C {primary} commit -qm 'competing delivery'
fi
""")
        self.land(original, error="Target moved")
        self.assertTrue((self.primary / "other").exists())
        self.assertTrue(list(original.parent.glob("checks-*/*/result.json")))
        self.assertFalse(self.lock.exists())
        self.assertFalse(original.with_name("update.json").exists())
        checker.write_text(check_script)
        retry = self.prepare()
        self.land(retry, candidate=self.prepared(original)["candidate"]["head"], error="exact prepared candidate")
        conflicting = self.advance("shared", "incompatible\n")
        failed = self.prepare(error="rebase failed")
        self.assertTrue(list(failed.parent.glob("rebase-*/stderr")))
        source = self.prepared(failed)
        self.assertNotIn("candidate", source)
        self.invoke("finish-prepare", failed, error="Finish the detached rebase")
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), conflicting)
        self.assertEqual(self.git(self.project, "rev-parse", "HEAD"), self.feature)

    def test_check_failure_and_unavailable_check_preserve_attempt(self):
        check = self.bin / "fixture-check"
        check.write_text("#!/bin/sh\nprintf '%s\n' \"$1\" >&2\nrm \"$0\"\nexit 7\n")
        pnpm = self.bin / "pnpm"
        archive = pnpm.read_text()
        pnpm.write_text("#!/bin/sh\nexit 127\n")
        attempt = self.prepare(error="openspec-archive failed")
        pnpm.write_text(archive)
        self.invoke("finish-prepare", attempt)
        self.land(attempt, error="Required checks failed")
        results = sorted(attempt.parent.glob("checks-*/*/result.json"))
        self.assertEqual([json.loads(path.read_text())["outcome"] for path in results], ["failed", "unavailable"])
        self.assertEqual(json.loads(results[0].read_text())["exit_status"], 7)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), self.base)
        self.assertFalse(self.lock.exists())
        self.assertFalse(attempt.with_name("update.json").exists())

    def test_dirty_source_changed_candidate_and_foreign_lock_block_update(self):
        record = self.project / ".agent/runs/run/run.json"
        builder_lock = record.parent.parent / ".builder.lock"
        self.make_run("run", "verifying", self.feature)
        self.prepare(error="must be complete or cancelled")
        self.assertFalse(builder_lock.exists())
        self.make_run("run", "complete", self.feature)
        with builder_lock.open("x") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.prepare(error=f"Checkout is busy: {builder_lock}")
        dirty = self.write(self.project, "untracked", "keep")
        self.prepare(error="dirty or has drifted")
        dirty.unlink()
        self.git(self.project, "update-index", "--assume-unchanged", "shared")
        self.prepare(error="dirty or has drifted")
        self.git(self.project, "update-index", "--no-assume-unchanged", "shared")
        attempt = self.prepare()
        added = self.make_run("late", "cancelled", self.feature)
        self.land(attempt, error="A run was added to or removed from the feature checkout")
        shutil.rmtree(added.parent)
        candidate = Path(self.prepared(attempt)["worktree"])
        dirty = self.write(candidate, "untracked", "keep")
        self.land(attempt, error="dirty or has changed")
        dirty.unlink()
        self.git(candidate, "commit", "--allow-empty", "-qm", "other candidate")
        self.land(attempt, error="dirty or has changed")
        record.write_text(record.read_text() + "\n")
        self.land(attempt, error="Run records changed")
        attempt = self.prepare()
        self.lock.mkdir(parents=True)
        self.write(self.lock, "owner", "another Coordinator")
        # A check can pass while another updater owns the lock. The lock gate
        # still prevents this attempt from advancing main.
        self.write(self.bin, "fixture-check", "#!/bin/sh\nexit 0\n")
        self.land(attempt, error="Target lock is held")
        self.assertEqual((self.lock / "owner").read_text(), "another Coordinator")
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), self.base)

    def test_ignored_and_archive_conflicts_support_safe_retry(self):
        attempt = self.prepare()
        collision = self.write(self.primary, "new.ignored", "unrelated primary data")
        self.land(attempt, error="would be overwritten")
        self.assertEqual(collision.read_text(), "unrelated primary data")
        collision.unlink()
        local = self.write(self.project, "notes.ignored", "unrelated source data")
        landed = self.land(attempt, error="Ignored files prevent removal")
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)
        self.assertEqual(local.read_text(), "unrelated source data")
        local.unlink()
        archived_run = self.write(self.archive, "run/run.json", "conflicting archive")
        self.invoke("cleanup", attempt, error="Existing archive differs")
        self.assertEqual(archived_run.read_text(), "conflicting archive")
        self.assertTrue(self.project.exists())
        shutil.move(archived_run.parent, self.area / "old-archive")
        candidate = Path(self.prepared(attempt)["worktree"])
        ignored = self.write(candidate, "notes.ignored", "unrelated candidate data")
        self.invoke("cleanup", attempt, error="Ignored files prevent removal")
        self.assertEqual(ignored.read_text(), "unrelated candidate data")
        self.assertTrue(self.archived(attempt).is_file())
        ignored.unlink()
        branch = shlex.quote("refs/heads/" + BRANCH)
        hook = self.write(self.area, "hooks/reference-transaction", f"""#!/bin/sh
if [ "$1" = prepared ]; then
    while read -r old new ref; do
        if [ "$ref" = {branch} ]; then exit 1; fi
    done
fi
exit 0
""")
        hook.chmod(0o755)
        self.invoke("cleanup", self.archived(attempt), error="Git update-ref")
        self.assertFalse(self.project.exists())
        self.assertEqual(self.git(self.primary, "rev-parse", BRANCH), self.feature)
        hook.unlink()
        self.git(self.primary, "update-ref", "refs/heads/" + BRANCH, landed)
        self.invoke("cleanup", self.archived(attempt), error="Feature branch moved")
        self.assertEqual(self.git(self.primary, "rev-parse", BRANCH), landed)
        self.git(self.primary, "update-ref", "refs/heads/" + BRANCH, self.feature)
        output = self.archive / "run/checks/first/stdout"
        original = output.read_bytes()
        output.write_text("altered")
        self.invoke("cleanup", self.archived(attempt), error=f"Run evidence missing or changed: {output}")
        self.assertEqual(self.git(self.primary, "rev-parse", BRANCH), self.feature)
        output.write_bytes(original)
        self.invoke("cleanup", self.archived(attempt))
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)


class ObserverLandingTests(LandingFixture):
    issue = {"id": None, "title": "Slow check", "what_happened": "It took long.", "suggestion": "Split it.", "check": "Faster."}

    def setUp(self):
        super().setUp()
        self.agents = StandInAgents(self.area / "agents")
        self.env["PATH"] = str(self.agents.folder) + os.pathsep + self.env["PATH"]
        self.git(self.primary, "config", "neumannFactory.observerFeedback", "true")
        self.answer(json.dumps({"note": "Fine.", "issues": [self.issue]}))
        self.reviews = self.primary / ".git/neumann-factory/.agent/observer/reviews"

    def answer(self, text, **options):
        self.agents.answer(json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": text}}), **options)

    def land_despite(self, problem):
        """Land with a review that fails for this reason."""
        attempt = self.prepare()
        landed = self.prepared(attempt)["candidate"]["head"]
        result = subprocess.run([sys.executable, self.script, "land", attempt, "--candidate", landed], cwd=self.area,
                                env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No Observer review of run run: " + problem, result.stderr)
        self.assertIn("Cleanup complete", result.stdout)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)
        self.assertFalse(self.project.exists())
        self.assertTrue((self.reviews / "run/brief.md").is_file())

    def test_each_run_that_lands_is_reviewed_after_cleanup(self):
        self.make_run("earlier", "complete", self.feature)
        self.make_run("stopped", "cancelled", self.feature)
        attempt = self.prepare()
        landed = self.prepared(attempt)["candidate"]["head"]
        output = self.invoke("land", attempt, "--candidate", landed)
        self.assertIn("New issue OBS-1 (1 run): Slow check", output)
        self.assertLess(output.index("Cleanup complete"), output.index("Observer on run earlier"))
        self.assertLess(output.index("Observer on run earlier"), output.index("Observer on run run"))
        self.assertEqual(sorted(path.name for path in self.reviews.iterdir()), ["earlier", "run"])
        self.assertIn(f"Outcome: landed as {landed}", (self.reviews / "run/brief.md").read_text())

    def test_a_landing_with_incomplete_cleanup_is_still_reviewed(self):
        attempt = self.prepare()
        kept = self.write(self.project, "notes.ignored", "keep")
        output = self.invoke("land", attempt, "--candidate", self.prepared(attempt)["candidate"]["head"],
                             error="Cleanup incomplete")
        self.assertIn("New issue OBS-1", output)
        kept.unlink()
        self.assertNotIn("Observer", self.invoke("cleanup", attempt))

    def test_a_brief_that_cannot_be_saved_leaves_the_other_runs_their_reviews(self):
        for run_id in ("a", "b"):
            self.make_run(run_id, "complete", self.feature)
        attempt = self.prepare()
        (self.reviews / "b/brief.md").mkdir(parents=True)
        result = subprocess.run([sys.executable, self.script, "land", attempt, "--candidate",
                                 self.prepared(attempt)["candidate"]["head"]], cwd=self.area,
                                env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No Observer review of run b: ", result.stderr)
        self.assertEqual(result.stderr.count("No Observer review"), 1)
        for run_id in ("a", "run"):
            self.assertIn("Observer on run " + run_id, result.stdout)
        self.assertFalse(self.project.exists())

    def test_a_failed_review_leaves_the_landing_and_its_cleanup_intact(self):
        self.agents.answer("usage limit reached", status=1)
        self.land_despite("The agent ended with exit status 1. usage limit reached")

    def test_an_unusable_answer_leaves_the_landing_and_its_cleanup_intact(self):
        self.answer("It went well.")
        self.land_despite("The Observer's answer is not the expected JSON")

    def test_a_slow_review_leaves_the_landing_and_its_cleanup_intact(self):
        factory = self.area / "factory"
        for name in ("tools", "neumann_factory", "roles"):
            shutil.copytree(SOURCE / name, factory / name, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(SOURCE / "neumann-factory", factory)
        module = factory / "neumann_factory/observer.py"
        module.write_text(module.read_text().replace("TIME_LIMIT = 300 ", "TIME_LIMIT = 1 "))
        self.script = factory / "tools/land.py"
        self.answer("late", delay=10)
        self.land_despite("The Observer gave no answer within 1 seconds")


class DatedLandingTests(LandingFixture):
    change = "2026-12-18-example"
    archive_name = change

    def test_finish_prepare_recovers_dated_archive_after_move(self):
        prior = "openspec/changes/archive/2026-12-17-example/proposal.md"
        tip = self.advance(prior, "earlier proposal")
        openspec = self.primary / "node_modules/.bin/openspec"
        openspec.write_text(openspec.read_text() + "exit 1\n")
        attempt = self.prepare(error="openspec-archive failed")
        candidate = Path(self.prepared(attempt)["worktree"])
        self.assertFalse((candidate / self.proposal).exists())
        self.assertTrue((candidate / f"openspec/changes/archive/{self.archive_name}/proposal.md").is_file())
        (candidate / prior).write_text("unrelated staged edit")
        self.git(candidate, "add", "--", prior)
        (candidate / prior).write_text("earlier proposal")
        self.invoke("finish-prepare", attempt, error="OpenSpec changed unrelated paths")
        self.git(candidate, "restore", "--staged", "--", prior)
        self.git(candidate, "add", "-A", "--", "openspec/changes")
        self.invoke("finish-prepare", attempt)
        self.assert_prepared_archive(attempt, prior, tip)


if __name__ == "__main__":
    unittest.main()
