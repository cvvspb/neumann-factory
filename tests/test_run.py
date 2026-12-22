"""Selecting, starting, resuming and cancelling a run, and reading its record."""
import json
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch
import uuid

from factory_case import commit, FactoryCase, git, read_run, run_record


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
        self.assertNotIn("change", state)
        self.assertNotIn("change_id", state)
        self.assertEqual(list(self.runs.glob("*/")), [])

        started = self.create_run()
        self.assertEqual(self.call("resume"), {key: value for key, value in started.items()
                                               if key != "accepted_input_fingerprint"})
        self.call("cancel")
        self.start()
        self.invoke("resume", "--takeover", cwd=nested)
        resumed = self.invoke("resume", cwd=linked)
        self.assertEqual(resumed["run_id"], linked_run["run_id"])
        self.assertEqual(resumed["phase"], "building")
        prior = linked / ".agent/runs" / earlier
        self.assertEqual(read_run(prior)["phase"], "cancelled")
        self.assertIn("Phase: cancelled", (prior / "handoff.md").read_text())
        self.assertEqual(self.invoke("--project", str(self.root), "resume", cwd=nested)["run_id"], self.run_id)
        self.assertEqual(self.state()["phase"], "verifying")

    def test_active_commands_refuse_zero_or_multiple_runs(self):
        commands = (("resume",), ("resume", "--takeover"), ("dispatch",),
                    ("integrate",), ("repair",),
                    ("cancel",), ("complete",))
        for args in commands:
            self.assertIn("No active run", self.call(*args, expected=2).stderr)
        self.start()
        self.report()
        self.call("complete")
        completed = self.run_id
        self.create_run()
        self.call("cancel")
        cancelled = self.run_id
        for args in commands:
            self.assertIn("No active run", self.call(*args, expected=2).stderr)
        for run_id, phase in ((completed, "complete"), (cancelled, "cancelled")):
            prior = self.runs / run_id
            state = read_run(prior)
            self.assertEqual(state["phase"], phase)
            handoff = prior / "handoff.md"
            contents = handoff.read_bytes()
            self.assertIn("unrecognized arguments: --run", self.call("resume", "--run", run_id, expected=2).stderr)
            self.assertEqual(handoff.read_bytes(), contents)
            for check in state["checks"]:
                self.assertTrue(all((prior / item["path"]).is_file() for item in check["outputs"]))
        self.start()
        other = self.runs / "other"
        other.mkdir()
        (other / "run.json").write_text(run_record(self.state() | {"run_id": other.name}))
        for args in commands:
            before = (self.directory / "run.json").read_bytes()
            conflict = self.call(*args, expected=2).stderr
            for text in ("Multiple active runs", self.run_id, other.name):
                self.assertIn(text, conflict)
            self.assertNotIn("--run", conflict)
            self.assertEqual((self.directory / "run.json").read_bytes(), before)
        self.assertFalse((other / "handoff.md").exists())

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
        previous = self.state() | {"run_id": sibling.name, "phase": "complete"}
        for field, value in (("run_id", self.run_id), ("checkout_root", str(self.area)),
                             ("phase", "unknown"), ("assignments", []), ("checks", [None]), ("review", {}),
                             ("coordinators", [None]), ("invocations", [None])):
            with self.subTest(field=field):
                record.write_text(run_record(previous | {field: value}))
                self.assertIn(str(record), self.call("cancel", expected=2).stderr)
        self.assertEqual((self.directory / "run.json").read_bytes(), before)
        self.assertFalse(list(self.directory.glob("artifacts/*-*/invocation.json")))
        self.assertIn(str(record), self.call("resume", expected=2).stderr)
        record.write_text(run_record(previous))
        self.assertEqual(self.call("resume")["run_id"], self.run_id)
        git(self.root, "add", "--force", str(record))
        for args in (("resume",), ("dispatch",)):
            self.assertIn("Execution files are already tracked", self.call(*args, expected=2).stderr)

    def test_lifecycle_commands_refuse_incomplete_records_before_writing(self):
        self.create_run()
        building = self.state()
        self.call("integrate")
        verifying = self.state()
        record = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        original_handoff = handoff.read_bytes()
        for command, phase in (("integrate", "building"), ("repair", "verifying"), ("cancel", "building")):
            for field, missing in (("starting_commit", None), ("candidate", None), ("candidate", "commit"),
                                   ("assignments", "path"), ("assignments", "attempt"),
                                   ("config", None), ("role_settings", None), ("history", None),
                                   ("reports", None)):
                with self.subTest(command=command, field=field, missing=missing):
                    state = json.loads(json.dumps(building if phase == "building" else verifying))
                    if field == "candidate" and missing == "commit":
                        state["candidate"] = dict(verifying["candidate"])
                    if missing is None:
                        del state[field]
                    elif field == "assignments":
                        del state[field][-1][missing]
                    else:
                        del state[field][missing]
                    before = run_record(state).encode()
                    record.write_bytes(before)
                    refusal = self.call(command, expected=2)
                    self.assertIn(f"Incomplete or invalid run record: {record.resolve()} ({field})", refusal.stderr)
                    self.assertEqual(record.read_bytes(), before)
                    self.assertEqual(handoff.read_bytes(), original_handoff)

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
        for args in (("report", "builder"), ("start", str(self.assignment), "--unknown"), ("dispatch", "--unknown"),
                     ("integrate", "why"), ("repair", "--unknown", "why"), ("cancel", "two", "reasons"),
                     ("resume", "--take"), ("complete", "--unknown"), ("roles", "--unknown")):
            with self.subTest(args=args):
                self.assertIn("usage:", self.call(*args, expected=2).stderr)
                self.assertEqual((record.read_bytes(), handoff.read_bytes()), before)
        self.assertEqual(len(list(self.runs.glob("*/run.json"))), 1)

    def test_start_requires_exactly_one_assignment_file(self):
        result = self.call("start", str(self.assignment), str(self.assignment), expected=2)
        self.assertIn("unrecognized arguments", result.stderr)
        self.assertFalse(self.runs.exists())

    def test_start_requires_a_nonempty_assignment(self):
        missing = self.call("start", expected=2)
        self.assertIn("FILE", missing.stderr)
        self.assertFalse(self.runs.exists())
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
        self.assertNotIn("change", state)
        self.assertNotIn("accepted_revision", state)
        self.assertNotIn("binding_files", state)
        saved, = state["assignments"]
        self.assertEqual((saved["id"], saved["attempt"], state["run_repairs"]), (1, 1, 0))
        self.assertNotIn("repairs", saved)
        self.assertNotIn("repair_limit", state)
        self.assertEqual((self.directory / saved["path"]).read_bytes(), assignment)
        self.assertEqual([entry["event"] for entry in state["history"]], ["start"])
        coordinator, = state["coordinators"]
        self.assertEqual(coordinator["observed"]["runtime"], "codex")
        self.assertFalse((self.directory / "artifacts").exists())
        self.assertEqual(resumed["role_settings"], state["role_settings"])
        self.assertEqual(resumed["framework_revision"], state["framework_revision"])
        self.assertNotIn("argv", resumed)
        self.assertEqual(state["checks"], [])
        self.assertIn("Completion requires the verifying phase",
                      self.call("complete", expected=2).stderr)

    def test_start_again_uses_a_distinct_run_id_for_the_same_change(self):
        self.create_run()
        first_id = self.run_id
        self.call("cancel")
        self.create_run()
        self.assertNotEqual(self.run_id, first_id)
        self.assertEqual({path.name for path in self.runs.glob("*/")}, {first_id, self.run_id})
        for run_id, phase in ((first_id, "cancelled"), (self.run_id, "building")):
            with self.subTest(run_id=run_id):
                saved = read_run(self.runs / run_id)
                self.assertEqual(saved["run_id"], run_id)
                self.assertEqual(saved["phase"], phase)
                self.assertNotIn("change", saved)
        self.assertEqual(self.call("resume")["run_id"], self.run_id)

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
        saved = self.directory / state["assignments"][0]["path"]
        self.assertEqual(saved.read_bytes(), self.assignment.read_bytes())
        self.assignment.unlink()
        self.call("resume", "--takeover")
        self.call("integrate")
        self.report()
        self.call("complete")

    def test_revised_agreement_requires_linked_run_and_fresh_evidence(self):
        self.start()
        self.report()
        before = self.state()
        old = self.directory
        self.call("cancel", "Revised scenario")
        self.assignment.write_text(f"Replaces {self.run_id} for revised scenario.")
        self.start()
        state = self.state()
        self.assertNotEqual(state["accepted_input_fingerprint"], before["accepted_input_fingerprint"])
        self.assertNotEqual(state["checks"][0]["id"], before["checks"][0]["id"])
        self.assertEqual(state["reports"], [])
        prior = read_run(old)
        for key in ("assignments", "checks", "inputs", "reports"):
            self.assertEqual(prior[key], before[key])
        self.report()
        self.call("complete")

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
        self.assertFalse(state["checks"][0]["eligible"])
        self.assertIsNone(state["review"]["report"])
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
        executable = self.fixture_executable("claude")
        shebang, fixture = executable.read_text().split("\n", 1)
        amend = (sys.executable, str(self.framework / "neumann-factory"), "amend", str(self.assignment),
                 "--approval", "Yes.")
        # The worker's own attempt is refused. The same command succeeds from outside the worker, as a Coordinator.
        executable.write_text(f"""{shebang}
import os, subprocess, sys
if sys.argv[1] == '-p':
    refused = subprocess.run({amend!r}, capture_output=True, text=True)
    assert refused.returncode == 2 and "This session is a worker of run" in refused.stderr, refused.stderr
    env = {{key: value for key, value in os.environ.items() if key != "NEUMANN_FACTORY_WORKER_RUN"}}
    subprocess.run({amend!r}, check=True, capture_output=True, env=env)
""" + fixture)
        result = json.loads(self.dispatch(expected=2, env=self.worker_env()).stdout)
        self.assertEqual(len(result["run"]["amendments"]), 1)
        self.assertIn("stale", result["return_problem"])
        self.assertEqual(self.state()["reports"], [])
        self.assertEqual(result["run"]["phase"], "building")

    def test_a_run_with_a_finished_observer_turn_can_continue_and_complete(self):
        self.create_run()
        state = self.state()
        state["role_settings"]["observer"] = state["role_settings"]["builder"]
        state["invocations"].append({"id": str(uuid.uuid4()), "role": "observer", "context": {"identity": {}},
                                     "requested": dict.fromkeys(("runtime", "model", "effort"), "fixture"),
                                     "settlement": {"outcome": "registered", "report_id": "observer-report",
                                                    "session_id": str(uuid.uuid4())}})
        state["reports"].append({"id": "observer-report", "kind": "observer", "path": "artifacts/report.json",
                                 "sha256": "0" * 64, "invocation_id": state["invocations"][0]["id"], "assignment_id": 1,
                                 "attempt": 1, "review_context": None, "capture": []})
        (self.directory / "run.json").write_text(run_record(state))
        self.call("resume")
        self.assertIn("invalid choice", self.dispatch("--role", "observer", expected=2).stderr)
        self.call("integrate")
        self.report()
        self.call("complete")
        self.assertEqual(self.state()["invocations"][0]["role"], "observer")
        self.create_run()

    def test_malformed_check_status_blocks_selection_dispatch_and_replacement(self):
        self.start()
        state = self.state()
        check, = state["checks"]
        finished = check.copy()
        check.update(outcome="running", eligible=False, exit_status=None, finished_at=None)
        record = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        original_handoff = handoff.read_bytes()
        self.fixture_executable("claude")
        invalid = [dict(check, outcome=value) for value in (None, "unknown", "passed", "interrupted")]
        invalid.extend([dict(finished, eligible="false"), dict(finished, outcome="failed", exit_status=1)])
        for status in invalid:
            with self.subTest(outcome=status["outcome"], eligible=status["eligible"]):
                malformed = state | {"checks": [status]}
                before = run_record(malformed).encode()
                record.write_bytes(before)
                with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"]}):
                    self.assertIn("invalid saved status", self.dispatch("--role", "verifier", expected=2).stderr)
                self.assertIn("invalid saved status", self.call("cancel", expected=2).stderr)
                self.assertEqual(record.read_bytes(), before)
                self.assertEqual(handoff.read_bytes(), original_handoff)
        malformed = state | {"phase": "cancelled", "checks": [dict(check, outcome=None)]}
        before = run_record(malformed).encode()
        record.write_bytes(before)
        self.assertIn("invalid saved status", self.call(*self.start_args(), expected=2).stderr)
        self.assertEqual(record.read_bytes(), before)
        self.assertEqual(list(self.runs.glob("*/")), [self.directory])
        self.assertFalse(list(self.directory.glob("artifacts/*-*/invocation.json")))
        self.assertIn("invalid saved status", self.call("resume", expected=2).stderr)
        record.write_text(run_record(state))
        self.assertTrue(self.call("resume")["unfinished_checks"])
        self.call("cancel")
        self.assertEqual(self.state()["checks"][-1]["outcome"], "interrupted")

    def test_active_selection_refuses_malformed_saved_check_candidates(self):
        self.start()
        state = self.state()
        check, = state["checks"]
        candidate = check["before"]
        record = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        saved_handoff = handoff.read_bytes()
        self.fixture_executable("claude")

        def refused(check):
            before = run_record(state | {"checks": [check]}).encode()
            record.write_bytes(before)
            diagnostic = "invalid saved before observation for " + check["id"]
            with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"]}):
                self.assertIn(diagnostic, self.dispatch("--role", "verifier", expected=2).stderr)
            self.assertIn(diagnostic, self.call("resume", expected=2).stderr)
            self.assertIn(diagnostic, self.call("cancel", expected=2).stderr)
            self.assertEqual(record.read_bytes(), before)
            self.assertEqual(handoff.read_bytes(), saved_handoff)
            self.assertFalse(list(self.directory.glob("artifacts/*-*/invocation.json")))

        refused({key: value for key, value in check.items() if key != "before"})
        refused(check | {"before": None})
        refused(check | {"before": []})
        for field, malformed in (("commit", "a" * 41), ("commit", "z" * 40),
                                 ("status", []), ("dirty_fingerprint", "a" * 40),
                                 ("dirty_fingerprint", "z" * 64)):
            with self.subTest(field=field, malformed=malformed):
                refused(check | {"before": candidate | {field: malformed}})
        for field in candidate:
            with self.subTest(field=field):
                refused(check | {"before": {key: value for key, value in candidate.items() if key != field}})
                refused(check | {"before": candidate | {field: None}})

    def test_one_active_run_cancellation_and_no_fake_complete_transition(self):
        self.start()
        refused = self.call(*self.start_args(), expected=2)
        self.assertIn("Another run is active: " + self.run_id, refused.stderr)
        self.assertEqual(self.call("integrate")["checks"], [])
        self.assertIn("unrecognized arguments: --phase", self.call("cancel", "--phase", "complete", expected=2).stderr)
        before = self.state()
        (self.root / "requirements.md").write_text("Unrelated drift before cancellation.")
        cancelled = self.call("cancel")
        self.assertEqual(cancelled["constraints"], [])
        for field in ("candidate", "accepted_input_fingerprint", "checks", "reports", "review", "coordinators",
                      "invocations"):
            self.assertEqual(self.state()[field], before[field], field)
        self.assertIn("Cancelled the run.", self.state()["history"][-1]["reason"])
        self.call("integrate", expected=2)
        (self.root / "requirements.md").write_text("Changed after cancellation.")
        handoff = self.directory / "handoff.md"
        saved = handoff.read_bytes()
        self.assertIn("No active run", self.call("resume", expected=2).stderr)
        self.assertEqual(handoff.read_bytes(), saved)
        self.assertIn("Phase: cancelled", saved.decode())

    def test_delivery_uses_records_without_format_markers(self):
        attached = json.loads((self.root / ".agent/project.json").read_text())
        self.assertNotIn("format_version", attached)
        self.start()
        self.assertNotIn("format_version", self.state())
        self.assertFalse(self.call("resume")["mismatches"])
        self.assertTrue(self.state()["checks"][-1]["eligible"])
        self.report()
        saved = self.state()
        review, = saved["reports"]
        self.assertNotIn("format_version", json.loads((self.directory / review["path"]).read_text()))
        self.assertEqual(self.call("complete")["phase"], "complete")
        self.assertNotIn("format_version", self.state())

    def test_earlier_flat_records_require_their_pinned_helper_until_finished(self):
        self.create_run()
        # Earlier helpers kept every field at the top level, with one list of sessions.
        legacy = self.state()
        legacy.update(active_verifier=None, sessions=legacy.pop("coordinators"))
        del legacy["review"]
        record, handoff = (self.directory / name for name in ("run.json", "handoff.md"))
        before = json.dumps(legacy).encode()
        record.write_bytes(before)
        original_handoff = handoff.read_bytes()
        for command in (("resume",), ("repair",), ("cancel",)):
            self.assertIn("Use the pinned Factory helper at revision " + legacy["framework_revision"],
                          self.call(*command, expected=2).stderr)
            self.assertEqual((record.read_bytes(), handoff.read_bytes()), (before, original_handoff))
        self.assertIn(str(record.resolve()), self.call(*self.start_args(), expected=2).stderr)
        self.assertEqual((record.read_bytes(), handoff.read_bytes()), (before, original_handoff))

        for phase in ("cancelled", "complete"):
            with self.subTest(phase=phase):
                terminal = json.dumps(dict(legacy, phase=phase)).encode()
                record.write_bytes(terminal)
                self.create_run()
                self.assertEqual(self.call("resume")["run_id"], self.run_id)
                self.call("cancel")
                self.assertEqual((record.read_bytes(), handoff.read_bytes()), (terminal, original_handoff))
