"""Recovering from drift and repairing within the run's allowance."""
import json
from pathlib import Path
import sys

from factory_case import commit, FactoryCase, git, run_record


class RepairTests(FactoryCase):
    def test_an_unavailable_guide_allows_repair_and_blocks_integration_until_it_returns(self):
        guide = self.root / "guide.md"
        guide.write_text("Project guide.\n")
        self.config_path.write_text(json.dumps(self.config | {"documents": ["requirements.md", guide.name]}))
        commit(self.root)
        self.start()
        self.report()
        revised = self.area / "revised.md"
        revised.write_text("Restore the project guide within R1.")
        for state, recovery, problem in (
            ("missing", ("repair",), "Missing configured project guide: guide.md"),
            ("directory", ("repair", str(revised)), "Unavailable configured project guide: guide.md"),
            ("symlink", ("repair",), "Unavailable configured project guide: guide.md"),
        ):
            with self.subTest(state=state):
                pinned = self.state()
                guide.unlink()
                if state == "directory":
                    guide.mkdir()
                elif state == "symlink":
                    guide.symlink_to(self.assignment)
                self.assertIn(problem, " ".join(self.call("resume")["mismatches"]))
                self.assertIn(problem, self.call("integrate", expected=2).stderr)
                agreement = self.directory / pinned["assignments"][0]["path"]
                accepted = agreement.read_bytes()
                agreement.write_text("Unapproved agreement change.\n")
                self.assertIn("Original assignment altered or missing", self.call(*recovery, expected=2).stderr)
                agreement.write_bytes(accepted)
                self.assertEqual(self.state(), pinned)
                output = pinned["checks"][-1]["outputs"][0]["path"]
                (self.directory / output).write_text("altered")

                recovered = self.call(*recovery)
                for known in (problem, "Check output altered or missing: " + output):
                    self.assertIn(known, " ".join(recovered["known_problems"]))
                self.assertIn(problem, " ".join(recovered["constraints"]))
                building = self.state()
                self.assertEqual((building["phase"], building["candidate"], building["review"]["report"]), ("building", None, None))
                self.assertFalse(building["checks"][-1]["eligible"])
                self.assertEqual(building["inputs"], pinned["inputs"])
                commit(self.root)
                self.assertIn(problem, self.call("integrate", expected=2).stderr)
                self.assertEqual(self.state(), building)
                guide.rmdir() if state == "directory" else guide.unlink(missing_ok=True)
                guide.write_text(f"Restored after {state}.\n")
                commit(self.root)
                self.assertEqual(self.call("integrate")["phase"], "verifying")
                self.assertEqual(self.state()["candidate"]["commit"], git(self.root, "rev-parse", "HEAD"))

    def test_missing_directory_during_verification_and_repair(self):
        cwd = self.root / "scratch"
        cwd.mkdir()
        ignore = self.root / ".gitignore"
        ignore.write_text(ignore.read_text() + "/scratch\n")
        check = {"id": "local", "cwd": cwd.name,
                 "argv": [sys.executable, "-c", "from pathlib import Path; Path('ran').touch()"]}
        self.config["checks"].append(check)
        self.config_path.write_text(json.dumps(self.config))
        commit(self.root)
        self.start()
        self.report()
        pinned = self.state()
        (cwd / "ran").unlink()
        cwd.rmdir()
        problem = "Unavailable check working directory for local (scratch)."
        resumed = self.call("resume")
        self.assertEqual(resumed["checkout"], pinned["candidate"])
        self.assertTrue(any(message.startswith(problem) for message in resumed["mismatches"]))
        self.assertEqual(self.state(), pinned)
        self.assertIn(problem, self.call("complete", expected=2).stderr)
        self.assignment.write_text("Restore scratch as part of a revised assignment.")
        repaired = self.call("repair", str(self.assignment))
        self.assertIsNone(self.state()["candidate"])
        self.assertEqual(self.state()["run_repairs"], 1)
        self.assertEqual(self.state()["reports"], pinned["reports"])
        self.assertIsNone(self.state()["review"]["report"])
        self.assertFalse(any(c["eligible"] for c in self.state()["checks"]))
        self.assertTrue(any(message.startswith(problem) for message in repaired["constraints"]))
        self.fixture_executable("claude")
        settings = ("--runtime", "claude-code", "--model", "claude-opus-5-5", "--effort", "high")
        builder = json.loads(self.dispatch(*settings, env=self.worker_env(), expected=0).stdout)
        known, = builder["known_problems"]
        self.assertTrue(known.startswith(problem))
        self.assertIn(known, (Path(builder["capture_directory"]) / "prompt.md").read_text())

        before = (self.directory / "run.json").read_bytes()
        self.assertIn(problem, self.call("integrate", expected=2).stderr)
        cwd.write_text("This is a file.")
        self.assertIn(problem, self.call("integrate", expected=2).stderr)
        cwd.unlink()
        cwd.symlink_to(self.area)
        refusal = self.call("integrate", expected=2)
        self.assertIn("Symlink is not a managed path", refusal.stderr)
        self.assertFalse((self.area / "ran").exists())
        self.assertFalse((self.root / "ran").exists())
        self.assertEqual((self.directory / "run.json").read_bytes(), before)
        self.assertEqual(self.call("resume")["unfinished_check_ids"], [])
        cwd.unlink()
        cwd.mkdir()
        integrated = self.call("integrate")
        self.assertEqual(len(integrated["checks"]), 2)
        self.assertTrue((cwd / "ran").is_file())

    def test_check_cwd_replaced_before_spawn_finishes_as_unavailable(self):
        from neumann_factory.project import read_candidate
        from neumann_factory.run import Run

        cwd = self.root / "scratch"
        cwd.mkdir()
        self.config["checks"][0].update(cwd=cwd.name, argv=[
            sys.executable, "-c", "from pathlib import Path; Path('ran').touch()",
        ])
        self.config_path.write_text(json.dumps(self.config))
        commit(self.root)
        self.create_run()
        instance = Run.read(self.root.resolve(), self.run_id)
        evidence, progress = instance.evidence, instance.progress
        events = []

        def save(event, _reason):
            events.append(event)
            if event == "check-running":
                cwd.rmdir()
                cwd.symlink_to(self.area)

        fingerprint = progress.accepted_input_fingerprint
        result = evidence.run_check("unit", progress, read_candidate(self.root), fingerprint, save,
                                        lambda _checkout: fingerprint)
        self.assertEqual(events, ["check-running", "check-finished"])
        self.assertEqual(result["outcome"], "unavailable")
        self.assertFalse(result["eligible"])
        self.assertIsNotNone(evidence.to_record()["checks"][0]["finished_at"])
        self.assertFalse(evidence.summary(progress).unfinished)
        self.assertFalse((self.area / "ran").exists())

    def test_new_candidate_requires_new_checks_and_report(self):
        self.start()
        self.report()
        before = self.state()
        stale = before["candidate"]["commit"]
        (self.root / "code.py").write_text("# new candidate")
        commit(self.root)
        self.assertIn("Pinned candidate", self.call("integrate", expected=2).stderr)
        self.assertIn("Pinned candidate", self.call("complete", expected=2).stderr)
        self.assertEqual(self.state(), before)
        self.call("repair")
        self.assertIsNone(self.state()["candidate"])
        self.assertFalse(self.state()["checks"][0]["eligible"])
        candidate = self.call("integrate")
        self.assertNotEqual(candidate["candidate_commit"], stale)
        self.assertIn("Missing current Verifier report", self.call("complete", expected=2).stderr)

    def test_standalone_agreement_survives_bare_and_revised_repairs(self):
        (self.root / "requirements.md").unlink()
        self.config_path.write_text(json.dumps(self.config | {"documents": ["AGENTS.md"]}))
        commit(self.root)
        self.assignment.write_text("Print the accepted result and pass the configured check.")
        self.start()
        initial = self.state()
        original = self.directory / initial["assignments"][0]["path"]
        agreement = original.read_bytes()
        self.assignment.unlink()
        self.call("repair")
        self.assertEqual(self.state()["assignments"], [initial["assignments"][0] | {"attempt": 2}])
        self.call("integrate")
        revised = self.area / "revised.md"
        revised.write_text("Re-run the check after reviewing stdout.")
        self.call("repair", str(revised))
        handoff = Path(self.call("resume", "--takeover")["handoff"]).read_text()
        self.assertIn(revised.read_text(), handoff)
        self.assertIn("Original agreement: assignments/001.md", handoff)
        self.assertEqual(original.read_bytes(), agreement)
        self.assertEqual(self.state()["accepted_input_fingerprint"], initial["accepted_input_fingerprint"])
        self.assertEqual(self.state()["run_repairs"], 2)
        before = self.state()
        for altered in (b"Changed agreement", None):
            with self.subTest(altered=altered):
                if altered is None:
                    original.unlink()
                else:
                    original.write_bytes(altered)
                self.assertIn("Original assignment altered or missing: assignments/001.md",
                              self.call("resume")["mismatches"])
                self.assertIn("Original assignment altered or missing", self.call("integrate", expected=2).stderr)
                self.assertEqual(self.state(), before)
        original.write_bytes(agreement)
        self.call("integrate")
        result = self.report()
        original.unlink()
        self.assertIn("Original assignment altered or missing", self.call("complete", expected=2).stderr)
        original.write_bytes(agreement)
        self.assertEqual(self.call("complete")["verifier_report"], result["report_id"])

    def use_repairs(self, used):
        """Continue the run as if it had been repaired this many times."""
        (self.directory / "run.json").write_text(run_record(self.state() | {"run_repairs": used}))

    def test_repairs_count_across_assignments_and_keep_earlier_evidence(self):
        self.start()
        self.call("repair")
        state = self.state()
        self.assertEqual((state["run_repairs"], state["assignments"][0]["attempt"]), (1, 2))
        self.call("integrate")
        self.report()
        previous = self.state()
        revise = ("repair", str(self.assignment))
        brief = self.assignment.read_bytes()
        self.assignment.unlink()
        self.assertIn("Expected a readable assignment file", self.call(*revise, expected=2).stderr)
        self.assertEqual(self.state(), previous)
        self.assignment.write_bytes(brief)
        self.assertIsNone(self.call(*revise)["candidate"])
        state = self.state()
        self.assertEqual(state["run_repairs"], 2)
        first, second = state["assignments"]
        self.assertEqual(first, previous["assignments"][0])
        self.assertEqual((second["id"], second["attempt"]), (2, 1))
        self.assertEqual(state["reports"], previous["reports"])
        self.assertIsNone(state["review"]["report"])
        self.assertTrue(all(not check["eligible"] and check["invalidated_reason"] for check in state["checks"]))
        handoff = (self.directory / "handoff.md").read_text()
        for text in ("Repairs used: 2/10", previous["checks"][-1]["id"], previous["reports"][-1]["path"]):
            self.assertIn(text, handoff)

    def test_only_the_user_can_allow_more_repairs_and_the_last_attempt_can_complete(self):
        words, limit = "Yes, carry on with this run.", "Only the user can allow more."
        self.start()
        self.use_repairs(9)
        self.assertIn("still has repairs left", self.call("repair", "--approval", words, expected=2).stderr)
        self.call("repair")
        self.call("integrate")
        self.report(verdict="fail")
        stopped = self.state()
        self.assertEqual(stopped["run_repairs"], 10)
        for command in (("repair",), ("repair", str(self.assignment))):
            refused = self.call(*command, expected=2).stderr
            self.assertIn(limit, refused)
            self.assertIn("repair --approval", refused)
        self.assertIn("Quote the user's words", self.call("repair", "--approval", " ", expected=2).stderr)
        source = self.root / "code.py"
        pinned = source.read_bytes()
        source.write_text("# Drift on the final attempt.\n")
        constraints = " ".join(self.call("resume")["constraints"])
        self.assertIn(limit, constraints)
        self.assertNotIn("--approval", constraints)
        self.assertIn(limit, (self.directory / "handoff.md").read_text())
        source.write_bytes(pinned)
        self.assertEqual(self.state(), stopped)

        allowed = self.call("repair", "--approval", words)
        self.assertEqual(allowed["repairs"], {"used": 11, "allowed": 20, "approvals": [words]})
        handoff = Path(allowed["handoff"]).read_text()
        self.assertIn("Repairs used: 11/20", handoff)
        self.assertIn("More repairs approved: " + words, handoff)
        self.use_repairs(20)
        self.assertIn("used all 20 repairs", self.call("repair", expected=2).stderr)
        self.call("integrate")
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_a_run_without_repairs_left_can_be_cancelled(self):
        self.create_run()
        self.use_repairs(10)
        self.assertEqual(self.call("cancel", "Exhausted repair allowance")["phase"], "cancelled")
        self.assertEqual(self.state()["run_repairs"], 10)

    def test_repair_from_failed_builder_clears_the_attempt_constraint(self):
        self.project_roles({"builder": {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}})
        self.create_run()
        self.fixture_executable("claude")
        self.dispatch(env=self.worker_env(FACTORY_FIXTURE_EXIT="17"), expected=17)
        self.assertTrue(any("exit status 17" in item for item in self.call("resume")["constraints"]))
        result = self.call("repair")
        self.assertEqual(result["phase"], "building")
        self.assertEqual(result["constraints"], [])
        self.assertEqual(self.state()["run_repairs"], 1)
        self.assertEqual(self.state()["assignments"][-1]["attempt"], 2)
