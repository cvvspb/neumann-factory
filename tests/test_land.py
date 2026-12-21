"""Repository delivery fixtures. All Git and check commands use isolated homes."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

from neumann_factory.project import HELPER_SOURCES, fingerprint_inputs
from neumann_factory.role import RUN_ROLES

SOURCE = Path(__file__).resolve().parents[1]
SCRIPT = SOURCE / "tools/land.py"
REVIEW = "8f98e2b0-380b-42bf-8deb-26a781b9db2a"
BRANCH = "codex/example"
RETIRED_SPEC = "openspec/specs/retired/spec.md"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
        self.config = {"project_id": "factory-fixture", "checks": self.checks}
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
test "$*" = 'spec archive {self.change} --yes'
openspec "$@"
""").chmod(0o755)
        self.write(self.primary, "node_modules/.bin/openspec", f"""#!/bin/sh
set -eu
mkdir -p openspec/changes/archive openspec/specs/cap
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
        self.review = self.area / "review.md"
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

    def make_run(self, run, phase, candidate, *, helper=None, invocations=()):
        """Save a run as the Factory records it. `helper` replaces the recorded helper hashes."""
        root = self.project / ".agent/runs" / run
        pin = {"commit": candidate, "status": "", "dirty_fingerprint": "0" * 64}
        agreement = self.write(root, "assignments/001.md", f"Deliver the accepted change at {self.proposal}.\n")
        assignment = {"id": 1, "attempt": 1, "path": "assignments/001.md", "sha256": sha256(agreement)}
        inputs = [{"role": "framework", "source": name, "path": "inputs/" + name,
                   "sha256": helper or sha256(SOURCE / name)} for name in HELPER_SOURCES]
        files = [(item["role"], item["source"], item["sha256"]) for item in inputs]
        fingerprint = fingerprint_inputs(self.base, [*files, ("agreement", assignment["path"], assignment["sha256"])])
        results = []
        for check in self.checks:
            outputs = [{"path": name, "sha256": sha256(self.write(root, name, "captured"))}
                       for name in (f"checks/{check['id']}/{channel}" for channel in ("stdout", "stderr"))]
            results.append({"id": check["id"], "check_id": check["id"], "outcome": "passed", "exit_status": 0,
                            "eligible": True, "started_at": "recorded", "finished_at": "recorded", "pid": 1,
                            "command": check["argv"], "cwd": check.get("cwd", "."),
                            "timeout_seconds": check["timeout_seconds"], "before": pin, "after": pin,
                            "outputs": outputs, "accepted_input_fingerprint": fingerprint,
                            "assignment_id": 1, "attempt": 1,
                            "required_check_ids": [check["id"] for check in self.checks]})
        names = [check["id"] for check in self.checks]
        report = self.write(root, f"artifacts/verifier-{REVIEW}/report.json", json.dumps({
            "review_id": REVIEW, "verdict": "pass", "candidate_commit": candidate,
            "accepted_input_fingerprint": fingerprint, "required_check_ids": names, "evidence_ids": names,
            "requirement_references": ["R1"], "omissions": []}))
        capture = self.write(root, f"artifacts/verifier-{REVIEW}/stdout.jsonl", "captured")
        settings = {"runtime": "codex", "model": "fixture", "effort": "high",
                    "sources": dict.fromkeys(("runtime", "model", "effort"), "fixture")}
        return self.write(root, "run.json", json.dumps({
            "run": {"run_id": run, "project_id": self.config["project_id"], "checkout_root": str(self.project),
                    "created_at": "recorded", "updated_at": "recorded", "framework_revision": self.base,
                    "accepted_input_fingerprint": fingerprint, "inputs": inputs, "config": self.config,
                    "required_check_ids": sorted(names), "starting_commit": self.base, "candidate": pin,
                    "phase": phase, "assignments": [assignment], "run_repairs": 0,
                    "role_settings": dict.fromkeys(RUN_ROLES, settings),
                    "history": [{"at": "recorded", "event": "integrate", "reason": "fixture"}]},
            "evidence": {"checks": results, "review": {"pending": None, "report": "review"}, "reports": [{
                "id": "review", "kind": "verifier", "path": str(report.relative_to(root)), "sha256": sha256(report),
                "invocation_id": REVIEW, "assignment_id": 1, "attempt": 1,
                "capture": [{"path": str(capture.relative_to(root)), "sha256": sha256(capture)}],
                "review_context": {"candidate": pin, "integration": 1, "accepted_input_fingerprint": fingerprint,
                                   "checks": {name: name for name in names}}}]},
            "sessions": {"coordinators": [], "invocations": list(invocations)},
        }))

    def advance(self, name="other", value="other feature\n"):
        self.write(self.primary, name, value)
        return self.commit(self.primary)

    def invoke(self, *args, error=None):
        result = subprocess.run([sys.executable, self.script, *args], cwd=self.area,
                                env=self.env, capture_output=True, text=True, timeout=8)
        if error is None:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn(error, result.stderr)
        return result.stdout

    def prepare(self, *args, error=None):
        output = self.invoke("prepare", "--project", self.project, "--feature-branch", BRANCH,
                             "--base", self.base, "--run", "run", *args, error=error)
        return next((Path(line.removeprefix("Attempt: ")) for line in output.splitlines()
                     if line.startswith("Attempt: ")), None)

    def prepared(self, attempt):
        return json.loads(attempt.read_text())

    def land(self, attempt, *, review_file=None, error=None):
        candidate = self.prepared(attempt)["candidate"]["head"]
        self.review.write_text(f"Candidate {review_file or candidate}\n"
                               "Compared the feature, intervening changes and combined diff.\n")
        self.invoke("land", attempt, "--review", self.review, error=error)
        return candidate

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

    def test_prepare_rejects_tampered_or_unrelated_original_assignment(self):
        record = self.project / ".agent/runs/run/run.json"
        original = record.parent / "assignments/001.md"
        original.write_text("Altered original assignment.\n")
        self.prepare(error="Saved assignment altered or missing")
        self.proposal = "openspec/changes/unrelated/proposal.md"
        self.make_run("run", "complete", self.feature)
        self.prepare(error="proposal is absent from the verified feature")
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
        self.land(attempt, error="Source evidence missing or changed")
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), self.base)
        output.write_bytes(original)
        kept = self.write(self.project, "notes.ignored", "keep")
        landed = self.land(attempt, error="Ignored files prevent removal")
        kept.unlink()
        output.write_text("altered")
        self.invoke("cleanup", attempt, error="Source evidence missing or changed")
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
            path.write_text("raise SystemExit('newer Factory sources')\n")
        self.land(attempt)
        self.assertFalse(self.project.exists())

    def test_prepare_rejects_ambiguous_proposal_selection(self):
        self.proposal += " and openspec/changes/other/proposal.md"
        self.make_run("run", "complete", self.feature)
        self.prepare(error="single active OpenSpec proposal")

    def test_unavailable_feedback_is_archived_without_blocking_cleanup(self):
        self.git(self.primary, "config", "--local", "neumannFactory.observerFeedback", "true")
        attempt = self.prepare()
        landed = self.land(attempt)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)
        self.assertFalse(self.project.exists())
        self.assertFalse(self.git(self.primary, "branch", "--list", BRANCH))
        archived = self.archived(attempt)
        feedback = json.loads(archived.with_name("feedback-outcome.json").read_bytes())
        self.assertEqual(feedback["status"], "unavailable")
        self.assertEqual(feedback["landing"], landed)
        self.assertIsNone(feedback["handoff"])
        self.assertIn("neumann-factory", feedback["stderr"])
        update = json.loads(archived.with_name("update.json").read_bytes())
        self.assertEqual(update["after"]["head"], landed)

    def test_prepare_ignores_prior_archive_with_same_slug(self):
        prior = "openspec/changes/archive/2026-12-18-example/proposal.md"
        tip = self.advance(prior, "earlier proposal")
        self.assert_prepared_archive(self.prepare(), prior, tip)

    def test_replayed_delivery_archives_linked_runs_and_recovers_original_tip(self):
        tree = self.git(self.primary, "rev-parse", self.base + "^{tree}")
        linked = self.git(self.primary, "commit-tree", tree, "-p", self.base, "-m", "linked run")
        worker = {"id": REVIEW, "role": "builder", "context": {}, "requested": {}}
        self.make_run("linked", "cancelled", linked, helper="0" * 64, invocations=[worker])
        lock = self.write(self.project, f".agent/runs/linked/artifacts/builder-{REVIEW}/worker.lock", "")
        with lock.open() as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            self.prepare("--linked-run", "linked", error="Run linked must be complete or cancelled")
        combined_checks = [*self.checks, {"id": "merged", "argv": ["fixture-check", "merged"]}]
        tip = self.advance(".agent/project.json", json.dumps({**self.config, "checks": combined_checks}))
        unrelated = self.git(self.primary, "rev-parse", "HEAD")
        self.git(self.primary, "branch", "unrelated", unrelated)
        attempt = self.prepare("--linked-run", "linked")
        prepared = self.prepared(attempt)
        self.assertEqual(prepared["tip"], tip)
        self.assertEqual(self.git(self.project, "rev-parse", "HEAD"), self.feature)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), tip)
        self.land(attempt, review_file=self.feature, error="exact prepared candidate")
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
        self.land(retry, review_file=self.prepared(original)["candidate"]["head"], error="review file must name")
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
        self.invoke("cleanup", self.archived(attempt))
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)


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
