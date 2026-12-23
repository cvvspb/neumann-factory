"""Landing the specs of one change with tools/land.py --specs, from a branch that stays in use."""
import fcntl
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import time
import unittest

from commands import script_of, write_command
from landing_case import BRANCH, LandingFixture

FOLDER = "openspec/changes/example"


class SpecsLandingTests(LandingFixture):
    kind = ("--specs", "example")

    def setUp(self):
        """Give the branch other work, a merge of main, uncommitted work and an unfinished run."""
        super().setUp()
        self.write(self.primary, f"{FOLDER}/dropped.md", "an earlier draft")
        self.base = self.commit(self.primary)
        self.git(self.project, "merge", "-q", "--no-edit", self.base)
        (self.project / FOLDER / "dropped.md").unlink()
        self.feature = self.commit(self.project)
        self.record = self.make_run("run", "verifying", self.feature)
        self.write(self.project, "shared", "work in progress")

    def tree(self, commit):
        return self.git(self.primary, "rev-parse", f"{commit}:{FOLDER}")

    def results(self, attempt):
        return [json.loads(path.read_bytes())["outcome"] for path in sorted(attempt.parent.glob("checks-*/*/result.json"))]

    def start_landing(self, attempt):
        """Start `land` and return it once its first check runs."""
        land = subprocess.Popen([sys.executable, self.script, "land", attempt, "--candidate",
                                 self.prepared(attempt)["candidate"]["head"]], cwd=self.area, env=self.env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(land.wait)
        self.addCleanup(land.kill)
        deadline = time.monotonic() + 20
        while not (self.area / "started").exists():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.02)
        (self.area / "started").unlink()
        return land

    def test_only_the_committed_folder_lands_and_the_branch_stays_in_use(self):
        tip = self.advance()
        locks = [(self.project / ".agent/runs" / name).open("a") for name in (".coordinator.lock", ".builder.lock")]
        for lock in locks:
            self.addCleanup(lock.close)
            fcntl.flock(lock, fcntl.LOCK_EX)
        attempt = self.prepare()
        self.assertEqual(attempt.parents[1], self.landings)
        prepared, record = self.prepared(attempt), self.record.read_bytes()
        landed = self.land(attempt)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD^"), tip)
        self.assertEqual(self.tree(landed), self.tree(self.feature))
        changed = self.git(self.primary, "diff", "--no-renames", "--name-only", tip, landed).splitlines()
        self.assertIn(f"{FOLDER}/dropped.md", changed)
        self.assertTrue(all(name.startswith(FOLDER + "/") for name in changed), changed)
        self.assertEqual(self.results(attempt), ["passed", "passed"])
        request, = attempt.parent.glob("checks-*/request.json")
        self.assertEqual(json.loads(request.read_bytes())["feature"], self.feature)
        self.assertEqual(json.loads(attempt.with_name("update.json").read_bytes())["landing"], landed)
        self.assertFalse(Path(prepared["worktree"]).exists())
        self.assertFalse(self.archive.exists())
        self.assertEqual(self.git(self.project, "rev-parse", BRANCH), self.feature)
        self.assertEqual((self.project / "shared").read_text(), "work in progress")
        self.assertEqual(self.record.read_bytes(), record)

        output = self.invoke("prepare", "--project", self.project, "--feature-branch", BRANCH, *self.kind)
        self.assertIn("Nothing to land", output)
        self.assertEqual(list(self.landings.glob("landing-*")), [attempt.parent])
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)

    def test_edits_to_the_folder_on_either_side_are_refused(self):
        self.prepare("--specs", "absent", error="no committed openspec/changes/absent/proposal.md")
        self.prepare("--specs", "archive/other", error="invalid change name")
        proposal = self.project / self.proposal
        proposal.write_text("edited")
        self.prepare(error=f"Commit or undo the edits to {FOLDER}")
        self.git(self.project, "update-index", "--assume-unchanged", self.proposal)
        self.prepare(error=f"Commit or undo the edits to {FOLDER}")
        self.git(self.project, "update-index", "--no-assume-unchanged", self.proposal)
        proposal.write_text("accepted")
        added = self.write(self.project, f"{FOLDER}/design.md", "new")
        self.prepare(error=f"Commit or undo the edits to {FOLDER}")
        added.unlink()
        self.assertFalse(self.landings.exists())

        attempt = self.prepare()
        proposal.write_text("revised")
        self.git(self.project, "commit", "-qm", "revise", "--", self.proposal)
        self.land(attempt, error=f"changed {FOLDER} after preparation")
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), self.base)
        self.advance(f"{FOLDER}/dropped.md", "someone else's edit")
        self.prepare(error=f"Local main changed {FOLDER} since the feature branch left it")

    def test_moved_target_failed_check_and_held_lock_leave_main_and_cleanup_can_be_retried(self):
        first = self.prepare()
        tip = self.advance()
        self.land(first, error="Target moved")
        attempt = self.prepare()
        self.land(attempt, candidate=self.prepared(first)["candidate"]["head"], error="exact prepared candidate")
        passing = script_of(self.checker).read_text()
        write_command(self.checker, "#!/bin/sh\necho broken >&2\ntest \"$1\" = first\n")
        self.land(attempt, error="Required checks failed: second (failed")
        write_command(self.checker, "#!/bin/sh\nexit 0\n")
        self.write(self.lock, "owner", "another updater")
        self.land(attempt, error="Target lock is held")
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), tip)
        (self.lock / "owner").unlink()
        self.lock.rmdir()
        write_command(self.checker, passing)
        ignored = self.write(Path(self.prepared(attempt)["worktree"]), "notes.ignored", "keep")
        landed = self.land(attempt, error="Cleanup incomplete")
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)
        # The branch goes on with the specs. That has nothing to do with the cleanup.
        self.write(self.project, self.proposal, "next draft")
        ignored.unlink()
        for _ in range(2):
            self.assertIn("The feature branch and its checkout stay", self.invoke("cleanup", attempt))
        self.assertEqual(len(self.git(self.primary, "worktree", "list").splitlines()), 2)
        self.assertEqual((self.project / self.proposal).read_text(), "next draft")

    def test_cleanup_of_an_earlier_landing_keeps_a_later_candidate(self):
        superseded, first = self.prepare(), self.prepare()
        ignored = self.write(Path(self.prepared(first)["worktree"]), "notes.ignored", "keep")
        self.land(first, error="Cleanup incomplete")
        ignored.unlink()
        self.git(self.project, "stash")
        shutil.rmtree(self.record.parent)
        with self.damage(first, scope="README.md"):     # A README landing would take the branch along.
            self.invoke("cleanup", first, error="Any other change needs a run")
        self.assertEqual(self.git(self.project, "rev-parse", BRANCH), self.feature)
        self.git(self.project, "merge", "-q", "--no-edit", "main")
        self.write(self.project, self.proposal, "second version")
        self.commit(self.project)
        later = self.prepare()
        self.invoke("cleanup", first)
        for attempt in (superseded, first):
            self.assertFalse(Path(self.prepared(attempt)["worktree"]).exists())
        landed = self.land(later)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)
        self.assertFalse(Path(self.prepared(later)["worktree"]).exists())

    def test_an_interrupted_landing_can_be_repeated(self):
        attempt = self.prepare()
        passing = script_of(self.checker).read_text()
        write_command(self.checker, f"#!/bin/sh\ntouch {shlex.quote(str(self.area / 'started'))}\nexec sleep 60\n")
        for stop in (signal.SIGTERM, signal.SIGKILL):
            land = self.start_landing(attempt)
            land.send_signal(stop)
            land.wait()
        self.assertEqual(sorted(self.results(attempt)), ["interrupted", "running"])
        stopped, = (result for path in attempt.parent.glob("checks-*/*/result.json")
                    if (result := json.loads(path.read_bytes()))["outcome"] == "interrupted")
        self.assertEqual(stopped["after"], self.prepared(attempt)["candidate"])
        # The check of a killed script goes on and keeps the landing to itself.
        self.land(attempt, error=f"Another landing of {FOLDER} is running")
        lock = self.primary / f".git/neumann-factory/{FOLDER}.lock"
        os.killpg(int(lock.read_text()), signal.SIGKILL)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), self.base)
        self.invoke("cleanup", attempt, error="This attempt has not landed")
        write_command(self.checker, passing)
        landed = self.land(attempt)
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), landed)

    def test_a_script_killed_after_the_update_leaves_the_branch_lock_and_a_cleanup_to_finish(self):
        attempt = self.prepare()
        hook = self.area / "hooks/post-merge"
        hook.parent.mkdir()
        write_command(hook, "#!/bin/sh\nkill -9 $(ps -o ppid= -p $PPID)\n")
        prepared = self.prepared(attempt)["candidate"]["head"]
        self.invoke("land", attempt, "--candidate", prepared, error="")
        self.assertEqual(self.git(self.primary, "rev-parse", "HEAD"), prepared)
        self.assertIn(f"attempt={attempt}\npid=", (self.lock / "owner").read_text())
        self.invoke("cleanup", attempt)
        self.assertFalse(Path(self.prepared(attempt)["worktree"]).exists())


if __name__ == "__main__":
    unittest.main()
