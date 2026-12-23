"""Preparing, landing and cleaning up a delivery with tools/land.py."""
import fcntl
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import unittest

from commands import script_of, write_command
from factory_case import name_factory_folder, plant_other_package, plant_stray_modules
from landing_case import BRANCH, RETIRED_SPEC, SOURCE, LandingFixture
from run_records import REVIEW, seal
from stand_in_agents import StandInAgents


class LandingTests(LandingFixture):
    def test_prepare_reads_original_assignment_when_specs_were_already_landed(self):
        self.git(self.primary, "merge", "--ff-only", self.feature)
        self.base = self.feature
        self.write(self.project, "implementation", "feature implementation")
        self.feature = self.commit(self.project)
        self.make_run("run", "complete", self.feature)
        self.assert_prepared_archive(self.prepare(), "implementation", self.base)

    def test_stray_files_beside_the_script_never_replace_a_module(self):
        factory = self.copy_factory(self.area)
        plant_stray_modules(factory, factory / "tools")
        self.assertTrue(self.prepare().is_file())
        self.env.update(PYTHONSAFEPATH="1", PYTHONPATH=plant_other_package(self.area))
        self.assertTrue(self.prepare().is_file())

    def test_a_search_path_to_the_script_or_its_factory_loads_nothing_else_from_them(self):
        factory = self.copy_factory(self.area)
        for folder in (factory, factory / "tools"):
            for extra, cwd in name_factory_folder(folder, self.area):
                with self.subTest(extra=extra, cwd=cwd):
                    result = subprocess.run([sys.executable, self.script, "cleanup", "missing"], cwd=cwd,
                                            env={**self.env, **extra}, capture_output=True, text=True, timeout=30)
                    self.assertIn("Local delivery stopped", result.stderr)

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

    def test_prepare_judges_the_run_with_the_factory_rules(self):
        record = self.project / ".agent/runs/run/run.json"
        report = record.parent / f"artifacts/verifier-{REVIEW}/report.json"
        original = report.read_bytes()
        report.write_text("altered")
        self.prepare(error="Verifier report hash mismatch")
        report.write_bytes(original)
        saved = json.loads(record.read_bytes())
        saved["sessions"]["invocations"][0]["id"] = "0b0b9a52-6f0e-4c39-a3c3-64f6a1f7a1d5"
        record.write_text(json.dumps(saved))
        self.prepare(error=f"edited outside the Factory: {record}")
        record.write_text(seal(saved))
        self.prepare(error="(invocations)")
        record.write_text(json.dumps({"phase": "complete", "framework_revision": self.base}))
        self.prepare(error="does not use the sectioned run format")
        self.assertFalse(list(report.parents[1].glob("landing-*")))

    def test_a_run_cancelled_by_hand_blocks_landing_until_its_folder_is_moved_away(self):
        record = self.make_run("damaged", "verifying", self.feature)
        record.write_text(record.read_text().replace('"phase": "verifying"', '"phase": "cancelled"'))
        self.prepare(error=f"edited outside the Factory: {record}")
        record.parent.rename(self.area / "damaged")
        self.land(self.prepare())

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

    def test_a_record_changed_by_hand_authorizes_no_landing(self):
        attempt = self.prepare()
        elsewhere = self.area / "linked"
        elsewhere.symlink_to(self.home)
        for problem, changes in (
                ("fits no kind of landing", {"runs": []}), ("fits no kind of landing", {"scope": "README.md"}),
                ("No evidence is recorded for run run", {"evidence": []}),
                ("Combined project identity changed", {"project_id": "another"}),
                ("Unsafe evidence archive", {"archive": ""}), ("Unsafe evidence archive", {"archive": str(elsewhere)})):
            with self.subTest(changes=changes), self.damage(attempt, **changes):
                self.land(attempt, error=problem)
        write_command(self.checker, "#!/bin/sh\nexit 42\n")
        saved = [key for key in self.prepared(attempt) if key.endswith("checks")]
        with self.damage(attempt, **{key: [] for key in saved}):
            self.land(attempt, error="Required checks failed: first (failed")
        self.assertEqual(len(list(attempt.parent.glob("checks-*/*/result.json"))), 2)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), self.base)

    def test_landing_that_changes_the_factory_sources_can_finish(self):
        # The script runs from the primary checkout, whose files the fast-forward replaces while it runs.
        factory = self.copy_factory(self.primary)
        self.base = self.commit(self.primary)
        self.git(self.project, "rebase", "-q", self.base)
        sources = [path.relative_to(self.primary) for path in (*factory.glob("neumann_factory/*.py"),
                                                               *factory.glob("tools/*.py"))]
        for path in sources:
            (self.project / path).write_text("raise RuntimeError('newer Factory sources')\n")
        self.feature = self.commit(self.project)
        self.make_run("run", "complete", self.feature)
        self.git(self.primary, "config", "neumannFactory.observerFeedback", "true")
        agents = StandInAgents(self.area / "agents")
        agents.answer("usage limit reached", status=1)
        self.env["PATH"] = str(agents.folder) + os.pathsep + self.env["PATH"]
        kept = self.write(self.project, "notes.ignored", "keep")
        attempt = self.prepare()
        result = subprocess.run([sys.executable, self.script, "land", attempt, "--candidate",
                                 self.prepared(attempt)["candidate"]["head"]], cwd=self.area, env=self.env,
                                capture_output=True, text=True, timeout=30)
        self.assertIn("newer Factory sources", (self.primary / sources[0]).read_text())
        self.assertIn("Cleanup incomplete", result.stderr)
        self.assertIn("No Observer review of run run: The agent ended with exit status 1. usage limit reached", result.stderr)
        kept.unlink()
        # A later version of the script finishes the cleanup from the recorded hashes.
        for path in sources:
            newer = (SOURCE / path.relative_to("factory")).read_text() + "# A newer version.\n"
            (self.primary / path).write_text(newer)
        self.commit(self.primary)
        self.invoke("cleanup", attempt)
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
        # The run used another Factory revision and lost a Builder.
        builder = {"id": "b7a1d1a0-6c1c-4a6e-9a55-0c0f6f0e7d11", "role": "builder", "integration": 1, "context": {},
                   "requested": {}, "settlement": {"outcome": "lost"}}
        self.make_run("run", "complete", self.feature, agreement=f"Deliver {self.proposal} and `./{other}`.\n",
                      helper="0" * 64, invocations=(builder,))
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

    def test_prepare_refuses_work_that_main_already_contains(self):
        self.make_run("run", "complete", self.feature, agreement="Fix the export.\n")
        self.git(self.primary, "merge", "--ff-only", self.feature)
        self.prepare(error="Local main already contains this work")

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

    def test_replayed_delivery_archives_linked_runs_and_recovers_original_tip(self):
        tree = self.git(self.primary, "rev-parse", self.base + "^{tree}")
        linked = self.git(self.primary, "commit-tree", tree, "-p", self.base, "-m", "linked run")
        worker = {"id": "0b0b9a52-6f0e-4c39-a3c3-64f6a1f7a1d5", "role": "builder", "integration": 1, "context": {},
                  "requested": {}}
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
        check_script = script_of(self.checker).read_text()
        primary = shlex.quote(str(self.primary))
        write_command(self.checker, f"""#!/bin/sh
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
        write_command(self.checker, check_script)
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
        write_command(self.checker, "#!/bin/sh\nprintf '%s\n' \"$1\" >&2\nrm \"${0%.script}\"\nexit 7\n")
        pnpm = self.bin / "pnpm"
        archive = script_of(pnpm).read_text()
        write_command(pnpm, "#!/bin/sh\nexit 127\n")
        attempt = self.prepare(error="openspec-archive failed")
        write_command(pnpm, archive)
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
        self.make_run("run", "complete", self.feature)
        for held, problem in ((builder_lock, "Another Builder is active in this checkout"),
                              (builder_lock.with_name(".coordinator.lock"), "Another command is running in this checkout")):
            with held.open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                self.prepare(error=problem)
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
        self.land(attempt, error=f"Run evidence missing or changed: {record}")
        attempt = self.prepare()
        self.lock.mkdir(parents=True)
        self.write(self.lock, "owner", "another Coordinator")
        # A check can pass while another updater owns the lock. The lock gate
        # still prevents this attempt from advancing main.
        write_command(self.checker, "#!/bin/sh\nexit 0\n")
        self.land(attempt, error="Target lock is held")
        # A changed source shows before the script asks for that lock.
        output = record.parent / "checks/first/stdout"
        write_command(self.checker, f"#!/bin/sh\necho altered > {shlex.quote(str(output))}\n")
        self.land(attempt, error=f"Run evidence missing or changed: {output}")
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
        hook = self.area / "hooks/reference-transaction"
        hook.parent.mkdir()
        write_command(hook, f"""#!/bin/sh
if [ "$1" = prepared ]; then
    while read -r old new ref; do
        if [ "$ref" = {branch} ]; then exit 1; fi
    done
fi
exit 0
""")
        self.invoke("cleanup", self.archived(attempt), error="aborted by hook")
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


    def test_cleanup_keeps_work_and_checkouts_added_after_the_landing(self):
        self.make_run("run", "complete", self.base)
        self.prepare(error="dirty or has drifted")  # The run covers an earlier commit.
        self.make_run("run", "complete", self.feature)
        attempt = self.prepare()
        ignored = self.write(self.project, "notes.ignored", "keep")
        landed = self.land(attempt, error="Ignored files prevent removal")
        ignored.unlink()
        self.git(self.primary, "worktree", "lock", self.project)
        self.invoke("cleanup", attempt, error="missing, locked or unsafe")
        self.git(self.primary, "worktree", "unlock", self.project)
        second = self.area / "second"
        self.git(self.primary, "worktree", "add", "-q", "--force", second, BRANCH)
        self.invoke("cleanup", attempt, error="checked out in multiple worktrees")
        self.git(self.primary, "worktree", "remove", second)
        added = self.write(self.project, "added", "new work")
        self.invoke("cleanup", attempt, error="dirty or has drifted")
        later = self.commit(self.project)
        self.invoke("cleanup", attempt, error="dirty or has drifted")
        self.assertTrue(added.is_file())
        self.assertEqual(self.git(self.primary, "rev-parse", BRANCH), later)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)
        self.branch = "main"
        self.prepare(error="Use a dedicated local feature branch")


class DatedLandingTests(LandingFixture):
    change = "2026-12-18-example"
    archive_name = change

    def test_finish_prepare_recovers_dated_archive_after_move(self):
        prior = "openspec/changes/archive/2026-12-17-example/proposal.md"
        tip = self.advance(prior, "earlier proposal")
        write_command(self.openspec, script_of(self.openspec).read_text() + "exit 1\n")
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
