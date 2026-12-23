"""Selecting, starting, resuming and cancelling a run, and reading its record."""
from datetime import datetime, timedelta, timezone
import fcntl
from itertools import count
import json
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch
import uuid

from factory_case import commit, FactoryCase, git, read_run, registered_reports, run_record


class RunLifecycleTests(FactoryCase):
    def test_project_defaults_to_current_worktree_and_explicit_root_wins(self):
        linked = self.area / "feature"
        git(self.root, "worktree", "add", "--detach", linked, "HEAD")
        nested = linked / "src"
        nested.mkdir()
        (nested / "task.md").write_text("Build R1 from this worktree.")
        start_linked = ("start", "task.md")
        earlier = self.invoke(*start_linked, cwd=nested)["run_id"]
        self.invoke("cancel", "Replacing earlier run", cwd=nested)
        linked_run = self.invoke(*start_linked, cwd=nested)
        state = read_run(linked / ".agent/runs" / linked_run["run_id"])
        self.assertEqual(state["checkout_root"], str(linked.resolve()))
        self.assertEqual(state["framework_revision"], self.config["framework_ref"])
        self.assertEqual(list(self.runs.glob("*/")), [])

        started = self.create_run()
        self.assertEqual(self.call("resume"), {key: value for key, value in started.items()
                                               if key != "accepted_input_fingerprint"})
        self.invoke("resume", "--takeover", cwd=nested)
        resumed = self.invoke("resume", cwd=linked)
        self.assertEqual(resumed["run_id"], linked_run["run_id"])
        self.assertEqual(resumed["phase"], "building")
        prior = linked / ".agent/runs" / earlier
        self.assertEqual(read_run(prior)["phase"], "cancelled")
        self.assertIn("Phase: cancelled", (prior / "handoff.md").read_text())
        self.assertEqual(self.invoke("--project", str(self.root), "resume", cwd=nested)["run_id"], self.run_id)

    def test_active_commands_refuse_zero_or_multiple_runs(self):
        commands = [(name,) for name in ("resume", "dispatch", "integrate", "repair", "cancel", "complete")]
        commands.append(("resume", "--takeover"))
        self.create_run()
        self.call("cancel")
        for args in commands:
            self.assertIn("No active run", self.call(*args, expected=2).stderr)
        self.create_run()
        other = self.runs / "other"
        other.mkdir()
        (other / "run.json").write_text(run_record(self.state() | {"run_id": other.name}))
        before = (self.directory / "run.json").read_bytes()
        for args in commands:
            conflict = self.call(*args, expected=2).stderr
            for text in ("Multiple active runs", self.run_id, other.name):
                self.assertIn(text, conflict)
        self.assertEqual((self.directory / "run.json").read_bytes(), before)
        self.assertFalse((other / "handoff.md").exists())

    def test_commands_refuse_an_incomplete_record_before_writing(self):
        self.start()
        saved = self.state()
        record, handoff = (self.directory / name for name in ("run.json", "handoff.md"))
        original_handoff = handoff.read_bytes()

        def refused(command, field, state):
            before = run_record(state).encode()
            record.write_bytes(before)
            with self.subTest(command=command, field=field):
                self.assertIn(f"Incomplete or invalid run record: {record.resolve()} ({field})", self.call(command, expected=2).stderr)
                self.assertEqual((record.read_bytes(), handoff.read_bytes()), (before, original_handoff))

        for field in ("starting_commit", "candidate", "config", "role_settings", "history", "invocations"):
            refused("integrate", field, {key: value for key, value in saved.items() if key != field})
        for field in ("path", "attempt"):
            refused("repair", "assignments", saved | {"assignments": [
                {key: value for key, value in saved["assignments"][0].items() if key != field}]})
        refused("cancel", "candidate", saved | {"candidate": {"status": ""}})

    def test_active_selection_refuses_unsafe_or_incomplete_records(self):
        self.start()
        active = self.directory / "run.json"
        before = active.read_bytes()
        sibling = self.runs / "sibling"
        sibling.symlink_to(self.directory, target_is_directory=True)
        self.assertIn("Symlink", self.dispatch(expected=2).stderr)
        sibling.unlink()
        sibling.mkdir()
        record = sibling / "run.json"
        self.assertIn("run record", self.call("resume", expected=2).stderr)
        record.symlink_to(active)
        self.assertIn("Symlink", self.call("resume", expected=2).stderr)
        record.unlink()
        record.write_text("{")
        self.assertIn("Invalid run record", self.call("integrate", expected=2).stderr)
        other = self.state() | {"run_id": sibling.name}
        for field, value in (("run_id", self.run_id), ("checkout_root", str(self.area)),
                             ("phase", "unknown"), ("phase", ["complete"]), ("phase", None), ("assignments", []),
                             ("integration", {}), ("integration", {"number": "1", "commit": "a"}),
                             ("checks", [None]), ("alterations", [None]), ("coordinators", [None]), ("invocations", [None])):
            with self.subTest(field=field, value=value):
                record.write_text(run_record(other | {field: value}))
                for args in (("cancel",), self.start_args()):
                    self.assertIn(str(record), self.call(*args, expected=2).stderr)
        for damaged in ([], {}, {"run": None}, {"run": ["complete"]}):
            with self.subTest(damaged=damaged):
                record.write_text(json.dumps(damaged))
                self.assertIn(str(record), self.call("cancel", expected=2).stderr)
        self.assertEqual((self.directory / "run.json").read_bytes(), before)
        self.assertFalse(list(self.directory.glob("artifacts/*-*/invocation.json")))
        shutil.rmtree(sibling)
        copied = self.runs / f"{self.run_id} copy"
        shutil.copytree(self.directory, copied)
        self.assertIn(str(copied), self.call("resume", expected=2).stderr)
        shutil.rmtree(copied)
        self.assertEqual(self.call("resume")["run_id"], self.run_id)
        git(self.root, "add", "--force", str(active))
        for args in (("resume",), ("dispatch",)):
            self.assertIn("Execution files are already tracked", self.call(*args, expected=2).stderr)

    def test_an_invalid_run_id_is_refused_until_the_run_has_finished(self):
        self.create_run()
        state = self.state() | {"run_id": "bad id"}
        renamed = self.directory.rename(self.runs / "bad id")
        record, handoff = renamed / "run.json", renamed / "handoff.md"
        record.write_text(run_record(state))
        before = record.read_bytes(), handoff.read_bytes()
        for args in (("resume",), ("resume", "--takeover"), ("cancel",), self.start_args()):
            with self.subTest(command=args[0]):
                self.assertIn(f"{record}: IDs must be", self.call(*args, expected=2).stderr)
                self.assertEqual((record.read_bytes(), handoff.read_bytes()), before)
        record.write_text(run_record(state | {"phase": "cancelled"}))
        before = record.read_bytes()
        self.create_run()
        self.assertEqual(self.call("resume")["run_id"], self.run_id)
        self.assertEqual(record.read_bytes(), before)

    def test_a_finished_run_never_blocks_another_whatever_its_damage(self):
        self.create_run()
        self.call("cancel")
        record = self.directory / "run.json"
        finished = self.state()
        for phase in ("cancelled", "complete"):
            for damaged in (run_record(finished | {"phase": phase, "assignments": [], "checks": [None]}),
                            json.dumps(dict(run=dict(phase=phase))),
                            json.dumps(dict(run=dict(phase=phase), evidence=None, later="format"))):
                with self.subTest(damaged=damaged[:60]):
                    record.write_text(damaged)
                    self.create_run()
                    self.assertEqual(self.call("resume")["run_id"], self.run_id)
                    self.call("cancel")
                    self.assertEqual(record.read_text(), damaged)

    def test_files_beside_the_runs_have_no_effect(self):
        self.runs.mkdir(exist_ok=True)
        stray, link = self.runs / ".DS_Store", self.runs / ".#notes"
        stray.write_bytes(b"Finder")
        link.symlink_to("nowhere")
        self.start()
        self.assertEqual(self.call("resume")["run_id"], self.run_id)
        self.call("resume", "--takeover")
        self.call("repair")
        self.call("integrate")
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")
        self.create_run()
        self.call("cancel")
        self.assertEqual(stray.read_bytes(), b"Finder")
        self.assertTrue(link.is_symlink())

    def test_an_untracked_repository_is_an_untracked_path(self):
        nested, renamed = self.root / "nested", self.root / "renamed"
        shutil.copytree(self.framework, nested)
        started = self.create_run()
        self.assertEqual(started["checkout"]["status"], "?? nested/\n")
        self.assertEqual(self.call("resume")["checkout"], started["checkout"])
        self.fixture_executable("codex")
        self.dispatch("--role", "builder", expected=0, env=self.worker_env())
        self.call("repair")
        self.assertIn("clean committed candidate:\n?? nested/", self.call("integrate", expected=2).stderr)
        nested.rename(renamed)
        self.assertNotEqual(self.call("resume")["checkout"]["dirty_fingerprint"],
                            started["checkout"]["dirty_fingerprint"])
        renamed.rename(self.area / "renamed")
        self.assertEqual(self.call("integrate")["phase"], "verifying")

    def test_resume_names_the_other_command_when_there_is_no_state_to_show(self):
        self.create_run()
        self.call("cancel")
        with (self.runs / ".coordinator.lock").open() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            refused = self.call("resume", expected=2).stderr
        for text in ("Another command is running", "No active run"):
            self.assertIn(text, refused)

    def test_project_refuses_missing_checkout_and_explicit_subdirectory(self):
        self.invoke("init", cwd=self.area, expected=2)
        self.assertFalse((self.area / ".agent").exists())
        nested = self.root / "src"
        nested.mkdir()
        result = self.invoke("--project", str(nested), "init", cwd=self.root, expected=2)
        self.assertIn("Git checkout root", result.stderr)
        self.assertFalse((nested / ".agent").exists())

    def test_unknown_commands_and_options_leave_the_run_unchanged(self):
        self.start()
        record, handoff = (self.directory / name for name in ("run.json", "handoff.md"))
        before = record.read_bytes(), handoff.read_bytes()
        for args in (("unknown",), ("start",), ("start", str(self.assignment), str(self.assignment)),
                     ("dispatch", "--unknown"), ("dispatch", "--role", "designer"), ("roles", "unknown"),
                     ("integrate", "why"), ("repair", "--unknown", "why"), ("cancel", "two", "reasons"),
                     ("resume", "--take"), ("complete", "--unknown"), ("roles", "--unknown")):
            with self.subTest(args=args):
                self.assertIn("usage:", self.call(*args, expected=2).stderr)
                self.assertEqual((record.read_bytes(), handoff.read_bytes()), before)
        self.assertEqual(len(list(self.runs.glob("*/run.json"))), 1)

    def test_original_assignment_can_reference_specs_at_an_earlier_revision(self):
        spec = self.root / "behaviour.md"
        spec.write_text("Accepted behaviour.\n")
        commit(self.root)
        accepted = git(self.root, "rev-parse", "HEAD")
        self.assignment.write_text(f"Implement R1 from {spec.name} at {accepted}.\n")
        (self.root / "code.py").write_text("# unrelated commit\n")
        commit(self.root)
        self.create_run()
        state = self.state()
        self.assertNotEqual(state["starting_commit"], accepted)
        self.assertNotIn(spec.name, {item["source"] for item in state["inputs"]})
        self.assertEqual((self.directory / state["assignments"][0]["path"]).read_bytes(), self.assignment.read_bytes())
        self.assignment.unlink()
        self.call("integrate")
        self.report()
        self.call("complete")
        record = json.loads((self.directory / "run.json").read_bytes())
        for fields in (record, *record.values()):
            self.assertNotIn("format_version", fields)

    def test_start_requires_a_nonempty_assignment(self):
        for brief in ("", " \t\n"):
            with self.subTest(brief=brief):
                self.assignment.write_text(brief)
                refused = self.call(*self.start_args(), expected=2)
                self.assertIn("Assignment must be nonempty", refused.stderr)
                self.assertEqual(list(self.runs.glob("*/")), [])

    def test_start_can_resume_before_builder_dispatch(self):
        with patch.dict(os.environ, {"CODEX_SESSION_ID": "00000000-0000-4000-8000-000000000001"}):
            started = self.create_run()
        assignment = self.assignment.read_bytes()
        self.assignment.unlink()
        state_file = self.directory / "run.json"
        before = state_file.read_bytes()
        initial = Path(started["handoff"]).read_bytes()
        resumed = self.call("resume")
        self.assertEqual(resumed["run_id"], started["run_id"])
        self.assertEqual(resumed["phase"], "building")
        self.assertEqual(resumed["handoff"], started["handoff"])
        self.assertFalse(resumed["mismatches"])
        handoff = Path(resumed["handoff"]).read_bytes()
        self.assertEqual(handoff, initial)
        self.assertIn(self.run_id.encode(), handoff)
        self.assertIn(assignment, handoff)
        self.assertEqual(state_file.read_bytes(), before)
        state = self.state()
        saved, = state["assignments"]
        self.assertEqual((saved["id"], saved["attempt"], state["run_repairs"]), (1, 1, 0))
        self.assertEqual((self.directory / saved["path"]).read_bytes(), assignment)
        self.assertEqual([entry["event"] for entry in state["history"]], ["start"])
        coordinator, = state["coordinators"]
        self.assertEqual(coordinator["observed"]["runtime"], "codex")
        self.assertFalse((self.directory / "artifacts").exists())
        self.assertEqual(resumed["role_settings"], state["role_settings"])
        self.assertEqual(resumed["framework_revision"], state["framework_revision"])
        self.assertEqual(state["checks"], [])
        self.assertIn("Completion requires the verifying phase",
                      self.call("complete", expected=2).stderr)

    def test_a_replacement_run_starts_with_fresh_evidence_and_keeps_the_earlier_one(self):
        self.start()
        before = self.state()
        old = self.directory
        self.call("cancel", "Revised scenario")
        self.assignment.write_text(f"Replaces {self.run_id} for revised scenario.")
        self.start()
        self.assertNotEqual(self.directory, old)
        state = self.state()
        self.assertNotEqual(state["accepted_input_fingerprint"], before["accepted_input_fingerprint"])
        self.assertNotEqual(state["checks"][0]["id"], before["checks"][0]["id"])
        self.assertEqual(state["invocations"], [])
        prior = read_run(old)
        self.assertEqual(prior["phase"], "cancelled")
        for key in ("assignments", "checks", "inputs"):
            self.assertEqual(prior[key], before[key])

    def test_resume_is_read_only_and_reconstructs_after_restart(self):
        self.start()
        state_path = self.directory / "run.json"
        before = (self.directory / "run.json").read_bytes()
        (self.directory / "handoff.md").unlink()
        result = self.call("resume")
        self.assertEqual(before, (self.directory / "run.json").read_bytes())
        text = (self.directory / "handoff.md").read_text()
        for expected in ("Implement R1", "unit passed", "Missing current Verifier report", "requirements.md"):
            self.assertIn(expected, text)
        self.assertFalse(result["mismatches"])
        requirements = self.directory / self.state()["assignments"][0]["path"]
        original = requirements.read_bytes()
        requirements.write_text("Changed requirements.")
        drift = self.call("resume")
        self.assertTrue(drift["mismatches"])
        self.assertEqual(before, (self.directory / "run.json").read_bytes())
        old_paths = [x["path"] for x in self.state()["inputs"]]
        self.assertIn("Original assignment altered or missing", self.call("integrate", expected=2).stderr)
        requirements.write_bytes(original)
        restored = self.call("resume")
        self.assertTrue(all((self.directory / p).exists() for p in old_paths))
        self.assertFalse(restored["mismatches"])

    def test_resume_refuses_run_record_copied_from_another_checkout(self):
        self.start()
        second = self.area / "other"
        git(self.root, "worktree", "add", "--detach", str(second), "HEAD")
        copied = second / self.directory.relative_to(self.root)
        shutil.copytree(self.directory, copied)

        refusal = self.call("resume", root=second, expected=2)
        self.assertIn("Run belongs to another checkout.", refusal.stderr)

    def test_resume_observes_building_checkout_and_reports_assignment_drift_before_dispatch(self):
        self.create_run()
        before = self.state()
        (self.root / "code.py").write_text("# changed during interruption\n")
        saved = self.directory / before["assignments"][0]["path"]
        original = saved.read_bytes()
        for saved_text in ("Changed assignment", None):
            with self.subTest(saved_text=saved_text):
                if saved_text is None:
                    saved.unlink()
                else:
                    saved.write_text(saved_text)
                resumed = self.call("resume")
                self.assertEqual(resumed["phase"], "building")
                self.assertIsNone(resumed["candidate"])
                self.assertTrue(resumed["checkout"]["status"])
                self.assertIn("Original assignment altered or missing: assignments/001.md", resumed["mismatches"])
                self.assertEqual(self.state(), before)
        self.assertIn("Original assignment altered or missing", self.call("integrate", expected=2).stderr)
        saved.write_bytes(original)
        self.call("resume")
        resumed = self.call("resume")
        self.assertFalse(resumed["mismatches"])

    def test_tampered_original_assignment_metadata_cannot_redefine_the_agreement(self):
        self.create_run()
        record = self.directory / "run.json"
        before = self.state()
        for updated, diagnostic in (
                ({"path": "assignments/002.md"}, "original assignment"),
                ({"id": 2}, "original assignment"),
                ({"sha256": "f" * 64}, "saved input fingerprint")):
            with self.subTest(updated=updated):
                altered = before | {"assignments": [before["assignments"][0] | updated]}
                record.write_text(run_record(altered))
                self.assertIn(diagnostic, self.call("resume", expected=2).stderr)
                self.assertIn(diagnostic, self.call("integrate", expected=2).stderr)
                self.assertEqual(self.state(), altered)
        record.write_text(run_record(before))
        self.call("cancel")

    def test_an_amendment_in_the_users_words_joins_the_agreement(self):
        words = "Yes, R2 can replace the last part of R1."
        amendment = self.area / "amendment.md"
        self.start()
        self.report()
        before = self.state()
        original = (self.directory / "assignments/001.md").read_bytes()
        self.call("amend", str(amendment), expected=2)
        amendment.write_text("R2 replaces the last part of R1.")
        self.call("amend", str(amendment), expected=2)
        self.assertIn("Quote the user's words", self.call("amend", str(amendment), "--approval", " ", expected=2).stderr)
        self.assertEqual(self.state(), before)
        amended = self.call("amend", str(amendment), "--approval", words)
        shown = [{"path": "amendments/001.md", "approval": words, "text": amendment.read_text()}]
        self.assertEqual(amended["amendments"], shown)
        self.assertEqual((amended["phase"], amended["candidate"]), ("building", None))
        self.assertEqual(amended["repairs"]["used"], 0)
        state = self.state()
        self.assertEqual((state["checks"], state["invocations"]), (before["checks"], before["invocations"]))
        self.assertEqual((self.counting_checks(), self.counting_review()), ([False], None))
        self.assertNotEqual(state["accepted_input_fingerprint"], before["accepted_input_fingerprint"])
        self.assertEqual((self.directory / "assignments/001.md").read_bytes(), original)

        saved = self.directory / "amendments/001.md"
        saved.write_text("R2 replaces all of R1.")
        for command in (("integrate",), ("repair",), ("dispatch",)):
            self.assertIn("Agreement amendment altered or missing", self.call(*command, expected=2).stderr)
        saved.write_text(amendment.read_text())
        self.assertEqual(len(self.call("integrate")["checks"]), 1)
        self.fixture_executable("claude")
        reviewed = json.loads(self.dispatch(expected=0, env=self.worker_env()).stdout)
        prompt = (Path(reviewed["capture_directory"]) / "prompt.md").read_text()
        self.assertIn(f"Agreement amendment: {saved.resolve()}, approved by the user with the words", prompt)
        self.assertIn(words, prompt)
        self.assertIn(words, (self.directory / "handoff.md").read_text())
        self.assertEqual(self.call("complete")["amendments"], shown)

    def test_only_the_coordinator_of_the_run_can_amend_its_agreement(self):
        with patch.dict(os.environ, {"CODEX_THREAD_ID": str(uuid.uuid4())}):
            self.create_run()
        before = self.state()
        with patch.dict(os.environ, {"CODEX_THREAD_ID": str(uuid.uuid4())}):
            refused = self.call("amend", str(self.assignment), "--approval", "Yes.", expected=2)
        self.assertIn("different Coordinator", refused.stderr)
        self.assertEqual(self.state(), before)

    def test_a_worker_that_started_before_an_amendment_cannot_report_for_it(self):
        self.start()
        amend = (sys.executable, str(self.framework / "neumann-factory"), "amend", str(self.assignment),
                 "--approval", "Yes.")
        # The worker's own attempt is refused. The same command succeeds from outside the worker, as a Coordinator.
        self.fixture_executable("claude", before=f"""
            import os, subprocess, sys
            if sys.argv[1] == '-p':
                refused = subprocess.run({amend!r}, capture_output=True, text=True)
                assert refused.returncode == 2 and "This session is a worker of run" in refused.stderr, refused.stderr
                env = {{key: value for key, value in os.environ.items() if key != "NEUMANN_FACTORY_WORKER_RUN"}}
                subprocess.run({amend!r}, check=True, capture_output=True, env=env)
            """)
        result = json.loads(self.dispatch(expected=2, env=self.worker_env()).stdout)
        self.assertEqual(len(result["run"]["amendments"]), 1)
        self.assertIn("stale", result["return_problem"])
        self.assertEqual(registered_reports(self.state()), [])
        self.assertEqual(result["run"]["phase"], "building")

    def commit_change(self, text):
        """Commit a change to the project and return its commit and the one before it."""
        before = git(self.root, "rev-parse", "HEAD")
        (self.root / "code.py").write_text(f"print({text!r})\n")
        commit(self.root)
        return before, git(self.root, "rev-parse", "HEAD")

    def build(self, expected=0, **env):
        self.fixture_executable("codex")
        self.dispatch("--role", "builder", expected=expected, env=self.worker_env(**env))

    @staticmethod
    def unreported(before, after):
        return f"No Builder report covers the changes from {before} to {after}."

    def test_changes_without_a_builder_report_stay_on_record_and_do_not_stop_delivery(self):
        self.create_run()
        self.assertEqual(self.call("resume")["unreported_changes"], [])
        facts = [self.unreported(*self.commit_change("first"))]
        self.assertEqual(self.call("integrate")["unreported_changes"], facts)
        self.assertEqual(self.call("integrate")["unreported_changes"], facts)
        # Each later change is compared with the commit integrated before the pin was released.
        for release in (("repair",), ("amend", str(self.assignment), "--approval", "Yes.")):
            self.assertEqual(self.call(*release)["unreported_changes"], facts)
            facts.append(self.unreported(*self.commit_change(release[0])))
            self.assertEqual(self.call("integrate")["unreported_changes"], facts)
        self.call("repair")
        self.build()
        self.commit_change("built")
        self.assertEqual(self.call("integrate")["unreported_changes"], facts)
        resumed = self.call("resume")
        self.assertEqual(resumed["unreported_changes"], facts)
        self.assertLessEqual(set(facts), set(Path(resumed["handoff"]).read_text().splitlines()))
        self.report()
        completed = self.call("complete")
        self.assertEqual((completed["phase"], completed["unreported_changes"]), ("complete", facts))

    def test_a_builder_report_covers_changes_only_until_the_next_integration(self):
        self.create_run()
        self.build()
        self.commit_change("built")
        self.assertEqual(self.call("integrate")["unreported_changes"], [])
        self.call("repair")
        self.assertEqual(self.call("integrate")["unreported_changes"], [])  # The same commit has no changes.
        self.call("repair")
        change = self.commit_change("unreported")
        self.assertEqual(self.call("integrate")["unreported_changes"], [self.unreported(*change)])

    def test_only_a_registered_builder_report_covers_changes(self):
        for env, covered in (({"FACTORY_FIXTURE_MISSING": "1"}, False), ({"FACTORY_HOLD_LOCK": "1"}, True)):
            with self.subTest(env=env):
                self.create_run()
                self.build(expected=2, **env)
                if covered:
                    self.release_checkout_lock()    # Integration registers the report that the launcher could not.
                change = self.commit_change(str(env))
                self.assertEqual(self.call("integrate")["unreported_changes"],
                                 [] if covered else [self.unreported(*change)])
                self.call("cancel")

    def test_coverage_follows_the_saved_order_when_the_clock_goes_back(self):
        start = datetime.now(timezone.utc)
        clock = patch("neumann_factory.common.datetime")
        clock.start().now.side_effect = (start - timedelta(minutes=step) for step in count())
        self.addCleanup(clock.stop)
        self.create_run()
        facts = [self.unreported(*self.commit_change("first"))]
        self.assertEqual(self.call("integrate")["unreported_changes"], facts)
        for env in ({}, {"FACTORY_HOLD_LOCK": "1"}):    # Integration registers the second report itself.
            self.call("repair")
            self.build(expected=2 if env else 0, **env)
            if env:
                self.release_checkout_lock()
            self.commit_change(f"built {env}")
            with self.subTest("covered", env=env):
                self.assertEqual(self.call("integrate")["unreported_changes"], facts)
            self.call("repair")
            facts.append(self.unreported(*self.commit_change(f"unreported {env}")))
            with self.subTest("uncovered", env=env):
                self.assertEqual(self.call("integrate")["unreported_changes"], facts)

    def test_the_record_holds_each_fact_once_and_no_answer_about_what_counts(self):
        self.create_run()
        start = self.state()["starting_commit"]
        self.assertEqual(self.state()["integration"], {"number": 0, "commit": start})
        self.build()
        self.call("integrate")
        self.assertEqual(self.call("integrate")["checks"], [])
        self.report()
        self.build()    # A Builder can investigate while a candidate is pinned.
        self.call("repair")
        self.build()
        _, changed = self.commit_change("repaired")
        self.call("integrate")
        self.report()
        state = self.state()
        self.assertEqual(state["integration"], {"number": 2, "commit": changed})
        self.assertEqual([check["integration"] for check in state["checks"]], [1, 2])
        self.assertEqual([(item["role"], item["integration"]) for item in state["invocations"]],
                         [("builder", 0), ("verifier", 1), ("builder", 1), ("builder", 1), ("verifier", 2)])
        self.assertEqual(state["history"][-1]["event"], "dispatch-return")
        self.assertEqual(state["alterations"], [])
        output = state["checks"][1]["outputs"][0]["path"]
        (self.directory / output).write_text("Altered evidence.")
        self.call("integrate")
        self.report()
        after = self.state()
        self.assertEqual((after["checks"][:-1], after["invocations"][:-1]), (state["checks"], state["invocations"]))
        self.assertEqual(after["alterations"], [{"execution": state["checks"][1]["id"],
                                                 "problems": ["Check output altered or missing: " + output]}])
        self.assertEqual([check.keys() for check in after["checks"]], [state["checks"][0].keys()] * 3)
        context = after["invocations"][-1]["context"]
        self.assertEqual(context.keys(), {"identity", "phase", "checks", "alterations", "checkout"})
        self.assertEqual((context["checks"], context["alterations"]), ({"unit": after["checks"][-1]["id"]}, 1))
        saved = (self.directory / "run.json").read_text()
        record = json.loads(saved)
        self.assertEqual((record.keys(), record["evidence"].keys()),
                         ({"run", "evidence", "sessions", "sha256"}, {"checks", "alterations"}))
        self.assertEqual(len(registered_reports(after)), 6)
        for report in registered_reports(after):
            self.assertEqual(saved.count(report["path"]), 1)
        for derived in ("eligible", "invalidated_reason", "pending", "report_id", "altered"):
            self.assertNotIn(f'"{derived}"', saved)
        self.assertNotIn("withdrawn", saved)

    def test_one_active_run_cancellation_and_no_fake_complete_transition(self):
        self.start()
        refused = self.call(*self.start_args(), expected=2)
        self.assertIn("Another run is active: " + self.run_id, refused.stderr)
        self.assertEqual(self.call("integrate")["checks"], [])
        before = self.state()
        (self.root / "requirements.md").write_text("Unrelated drift before cancellation.")
        cancelled = self.call("cancel")
        self.assertEqual(cancelled["constraints"], [])
        for field in ("candidate", "integration", "accepted_input_fingerprint", "checks", "coordinators", "invocations"):
            self.assertEqual(self.state()[field], before[field], field)
        self.assertIn("Cancelled the run.", self.state()["history"][-1]["reason"])
        self.call("integrate", expected=2)
        (self.root / "requirements.md").write_text("Changed after cancellation.")
        handoff = self.directory / "handoff.md"
        saved = handoff.read_bytes()
        self.assertIn("No active run", self.call("resume", expected=2).stderr)
        self.assertEqual(handoff.read_bytes(), saved)
        self.assertIn("Phase: cancelled", saved.decode())

    def test_records_in_an_earlier_format_require_their_pinned_helper_until_finished(self):
        def flat(state, phase):
            """Every field at the top level, with one list of sessions."""
            fields = {key: value for key, value in state.items() if key != "coordinators"}
            return fields | {"active_verifier": None, "sessions": state["coordinators"], "phase": phase}

        def sectioned(state, phase):
            """Three sections with the reports and the review state in `evidence`, and no hash."""
            record = json.loads(run_record(state | {"phase": phase}))
            del record["sha256"]
            record["evidence"].update(reports=[], review={"pending": None, "report": None})
            return record

        for earlier in (flat, sectioned):
            self.create_run()
            state = self.state()
            del state["integration"]
            record, handoff = (self.directory / name for name in ("run.json", "handoff.md"))
            before = json.dumps(earlier(state, "building")).encode()
            record.write_bytes(before)
            original_handoff = handoff.read_bytes()
            for command in (("resume",), ("resume", "--takeover"), ("repair",), ("integrate",), ("dispatch",), ("cancel",)):
                with self.subTest(earlier=earlier.__name__, command=command):
                    self.assertIn("Use the pinned Factory helper at revision " + state["framework_revision"],
                                  self.call(*command, expected=2).stderr)
                    self.assertEqual((record.read_bytes(), handoff.read_bytes()), (before, original_handoff))
            self.assertIn(str(record.resolve()), self.call(*self.start_args(), expected=2).stderr)
            self.assertEqual((record.read_bytes(), handoff.read_bytes()), (before, original_handoff))

            for phase in ("cancelled", "complete"):
                with self.subTest(earlier=earlier.__name__, phase=phase):
                    terminal = json.dumps(earlier(state, phase)).encode()
                    record.write_bytes(terminal)
                    self.create_run()
                    self.assertEqual(self.call("resume")["run_id"], self.run_id)
                    self.call("cancel")
                    self.assertEqual((record.read_bytes(), handoff.read_bytes()), (terminal, original_handoff))
