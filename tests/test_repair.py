"""Recovering from drift and repairing within the run's allowance."""
import json
from pathlib import Path
import sys

from factory_case import commit, FactoryCase, git


class RepairTests(FactoryCase):
    def test_deleted_configured_guide_allows_repair_and_new_assignment_then_reintegration(self):
        guide = self.root / "readme.md"
        guide.write_text("Project guide.\n")
        self.config_path.write_text(json.dumps(self.config | {"documents": ["requirements.md", guide.name]}))
        commit(self.root)
        self.start()
        assignment = self.area / "replacement.md"
        assignment.write_text("Recover the project guide before verification.")
        for recovery in (("repair",), ("repair", str(assignment))):
            with self.subTest(recovery=recovery[0]):
                self.report()
                pinned = self.state()
                guide.unlink()
                resumed = self.call("resume")
                missing = "Missing configured project guide: readme.md"
                self.assertIn(missing, resumed["mismatches"])
                self.assertIn("repair", resumed["next_action"])
                self.assertIn("repair FILE", resumed["next_action"])
                self.assertIn(missing, self.call("integrate", expected=2).stderr)
                agreement = self.directory / pinned["assignments"][0]["path"]
                accepted = agreement.read_bytes()
                agreement.write_text("Unapproved agreement change.\n")
                self.assertIn("Original assignment altered or missing", self.call(*recovery, expected=2).stderr)
                agreement.write_bytes(accepted)
                self.assertEqual(self.state(), pinned)

                recovered = self.call(*recovery)
                building = self.state()
                self.assertEqual(building["phase"], "building")
                self.assertIsNone(building["candidate"])
                self.assertIsNone(building["review"]["report"])
                self.assertFalse(building["checks"][-1]["eligible"])
                self.assertEqual(building["inputs"], pinned["inputs"])
                self.assert_next_action("Restore regular files at the configured project guide paths",
                                        result=recovered)

                commit(self.root)
                self.assertIn(missing, self.call("integrate", expected=2).stderr)
                self.assertEqual(self.state(), building)
                guide.mkdir()
                self.assertIn("Expected a regular project guide: readme.md", self.call("integrate", expected=2).stderr)
                self.assertEqual(self.state(), building)
                guide.rmdir()
                guide.write_text(f"Restored after {recovery[0]}.\n")
                commit(self.root)
                integrated = self.call("integrate")
                self.assertEqual(integrated["phase"], "verifying")
                self.assertEqual(self.state()["candidate"]["commit"], git(self.root, "rev-parse", "HEAD"))
                self.assert_next_action("Obtain a fresh Verifier review", result=integrated)

    def test_unavailable_guide_allows_bounded_recovery_with_protected_inputs_intact(self):
        guide = self.root / "guide.md"
        guide.write_text("Ordinary guide.\n")
        self.config_path.write_text(json.dumps(self.config | {"documents": ["requirements.md", guide.name]}))
        commit(self.root)
        self.start()
        assignment = self.area / "replacement.md"
        assignment.write_text("Restore the project guide within R1.")

        for replacement, recovery in (
            ("directory", ("repair",)),
            ("symlink", ("repair", str(assignment))),
        ):
            with self.subTest(replacement=replacement):
                self.report()
                pinned = self.state()
                guide.unlink()
                if replacement == "directory":
                    guide.mkdir()
                else:
                    guide.symlink_to(self.assignment)
                problem = "Unavailable configured project guide: guide.md"
                resumed = self.call("resume")
                self.assertTrue(any(message.startswith(problem) for message in resumed["mismatches"]))
                self.assertIn("repair", resumed["next_action"])
                self.assertIn("repair FILE", resumed["next_action"])
                self.assertIn(problem, self.call("integrate", expected=2).stderr)

                evidence = self.directory / pinned["checks"][-1]["outputs"][0]["path"]
                original = evidence.read_bytes()
                evidence.write_bytes(b"altered")
                self.assertIn("Check output altered", self.call(*recovery, expected=2).stderr)
                evidence.write_bytes(original)
                saved_assignment = self.directory / pinned["assignments"][0]["path"]
                original = saved_assignment.read_bytes()
                saved_assignment.write_bytes(b"altered")
                self.assertIn("Original assignment altered", self.call(*recovery, expected=2).stderr)
                saved_assignment.write_bytes(original)
                self.assertEqual(self.state(), pinned)

                self.call(*recovery)
                recovered = self.state()
                self.assertEqual(recovered["phase"], "building")
                self.assertIsNone(recovered["candidate"])
                self.assertIsNone(recovered["review"]["report"])
                self.assertFalse(recovered["checks"][-1]["eligible"])
                self.assertEqual(recovered["inputs"], pinned["inputs"])
                commit(self.root)
                self.assertIn(problem, self.call("integrate", expected=2).stderr)
                self.assertEqual(self.state(), recovered)
                if replacement == "directory":
                    guide.rmdir()
                else:
                    guide.unlink()
                guide.write_text(f"Restored after {replacement}.\n")
                commit(self.root)
                self.call("integrate")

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
        self.assertIn("`repair`", resumed["next_action"])
        self.assertEqual(self.state(), pinned)
        self.assertIn(problem, self.call("complete", expected=2).stderr)
        repaired = self.call("repair")
        self.assertIsNone(self.state()["candidate"])
        self.assertEqual(self.state()["run_repairs"], 1)
        self.assertEqual(self.state()["reports"], pinned["reports"])
        self.assertIsNone(self.state()["review"]["report"])
        self.assertFalse(any(c["eligible"] for c in self.state()["checks"]))
        self.assertIn("original configured check paths", repaired["next_action"])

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
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_unavailable_check_cwd_allows_new_assignment_with_original_check_definitions(self):
        cwd = self.root / "src"
        cwd.mkdir()
        source = cwd / "code.py"
        source.write_text("# implementation\n")
        self.config["checks"][0]["cwd"] = cwd.name
        original = json.dumps(self.config)
        self.config_path.write_text(original)
        commit(self.root)
        self.start()
        self.assertIn("`repair FILE`", self.report(verdict="fail")["next_action"])
        pinned = self.state()
        source.unlink()
        cwd.rmdir()

        resumed = self.call("resume")
        guidance = resumed["next_action"]
        self.assertIn("Restore the pinned candidate", guidance)
        self.assertIn(guidance, Path(resumed["handoff"]).read_text())
        self.assertIn("`repair FILE`", guidance)
        self.assertIn("`repair`", guidance)
        self.assignment.write_text("Restore src as part of a materially revised assignment.")
        recovery = ("repair", str(self.assignment))
        self.config["checks"][0]["cwd"] = "different-missing-directory"
        self.config_path.write_text(json.dumps(self.config))
        self.assertIn("Required checks differ", self.call(*recovery, expected=2).stderr)
        self.config_path.write_text(original)
        self.assertEqual(self.state(), pinned)

        revised = self.call(*recovery)
        state = self.state()
        self.assertEqual(revised["phase"], "building")
        self.assertIsNone(state["candidate"])
        self.assertEqual(state["inputs"], pinned["inputs"])
        self.assertEqual(state["reports"], pinned["reports"])
        self.assertEqual(state["run_repairs"], 1)
        self.assertEqual(state["assignments"][-1]["attempt"], 1)
        self.assertIn("original configured check paths", revised["next_action"])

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
                                        lambda _checkout: ([], fingerprint))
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
        self.assertNotEqual(candidate["candidate_commit"], before["candidate"]["commit"])
        self.assertIn("candidate is stale", self.report(candidate_commit=stale, expected=2).stderr)
        self.report()
        self.call("complete")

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
        self.assertIn("Verifier must reference authoritative requirements",
                      self.report(requirement_references=[" "], expected=2).stderr)
        result = self.report(requirement_references=["assignments/001.md"])
        original.unlink()
        self.assertIn("Original assignment altered or missing", self.call("complete", expected=2).stderr)
        original.write_bytes(agreement)
        self.assertEqual(self.call("complete")["verifier_report"], result["report_id"])

    def test_repair_allowance_spans_assignments_and_final_attempt_can_complete(self):
        self.create_run()
        initial = self.state()
        self.assertIn("Repair requires verification", self.call("repair", expected=2).stderr)
        self.assertEqual(initial, self.state())
        self.call("integrate")
        for used in range(1, 4):
            repaired = self.call("repair")
            self.assertIn("Run `dispatch`", repaired["next_action"])
            state = self.state()
            assignment, = state["assignments"]
            self.assertEqual((state["run_repairs"], assignment["id"], assignment["attempt"]), (used, 1, used + 1))
            self.assertIn("Obtain a fresh Verifier review", self.call("integrate")["next_action"])
        self.report()
        previous = self.state()
        stale_evidence = previous["checks"][-1]["id"]
        handoff = self.directory / "handoff.md"
        self.assertIn("Repairs used: 3/10", handoff.read_text())

        original_brief = self.assignment.read_text()
        revise = ("repair", str(self.assignment))
        self.assignment.unlink()
        self.assertIn("Expected a readable assignment file", self.call(*revise, expected=2).stderr)
        self.assignment.write_text("  " + original_brief)
        self.assertIn("materially differ", self.call(*revise, expected=2).stderr)
        self.assertEqual(self.state(), previous)
        self.assignment.write_text("Materially revised assignment for same requirement.")
        revised = self.call(*revise)
        self.assertIsNone(revised["candidate"])
        state = self.state()
        self.assertEqual(state["run_repairs"], 4)
        first, second = state["assignments"]
        self.assertEqual(first, previous["assignments"][0])
        self.assertEqual((second["id"], second["attempt"]), (2, 1))
        self.assertIn("Repairs used: 4/10", handoff.read_text())
        self.assertEqual(state["reports"], previous["reports"])
        self.assertIsNone(state["review"]["report"])
        self.assertTrue(all(not entry["eligible"] and entry["invalidated_reason"] for entry in state["checks"]))
        self.assertIn(stale_evidence, handoff.read_text())
        self.assertIn(previous["reports"][-1]["path"], handoff.read_text())
        self.assignment.write_text(original_brief)
        self.assertIn("materially differ", self.call(*revise, expected=2).stderr)
        self.assertEqual(self.state(), state)
        self.call("integrate")
        integrated = self.state()
        prior = previous["reports"][-1]
        review_id = prior["invocation_id"]
        self.assertIn("review ID does not match", self.report(review_id=review_id, expected=2,
        ).stderr)
        self.assertIn("latest result", self.report(evidence_ids=[stale_evidence], expected=2).stderr)
        self.assertEqual(self.state()["checks"], integrated["checks"])
        fresh = self.report()
        self.assertNotEqual(fresh["report_id"], prior["id"])
        self.assertEqual(self.state()["review"]["report"], fresh["report_id"])

        for used in range(5, 11):
            self.call("repair")
            self.assertEqual(self.state()["run_repairs"], used)
            if used < 10:
                self.call("integrate")
        final_attempt = self.state()
        self.assertEqual(final_attempt["assignments"][-1]["attempt"], 7)
        self.assertIn("Repairs used: 10/10", handoff.read_text())
        self.assignment.write_text("Another materially revised assignment for the same requirement.")
        limit = "Seek a human scope decision before replacement work."
        for command in (("repair",), revise):
            self.assertIn(limit, self.call(*command, expected=2).stderr)
            self.assertEqual(self.state(), final_attempt)
        resumed = self.call("resume")
        self.assertTrue(any(limit in item for item in resumed["constraints"]))
        self.assertEqual(self.state(), final_attempt)

        self.call("integrate")
        self.assertIn("Missing current Verifier report", self.call("complete", expected=2).stderr)
        self.report(verdict="fail")
        pinned = self.state()
        for command in (("repair",), revise):
            self.assertIn(limit, self.call(*command, expected=2).stderr)
        self.assertEqual(self.state(), pinned)
        source = self.root / "code.py"
        pinned_source = source.read_bytes()
        source.write_text("# Drift on the final attempt.\n")
        drift = self.call("resume")["next_action"]
        self.assertIn("Restore the pinned candidate", drift)
        self.assertIn(limit, drift)
        self.assertNotIn("`repair FILE`", drift)
        self.assertNotIn("`repair`", drift)
        self.assertIn(drift, handoff.read_text())
        self.assertEqual(self.state(), pinned)
        source.write_bytes(pinned_source)
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")
        self.assertEqual(self.state()["run_repairs"], 10)

    def test_run_can_cancel_after_ten_revised_assignments(self):
        self.create_run()
        for used in range(1, 11):
            self.assignment.write_text(f"Revised brief {used} for R1.")
            self.call("repair", str(self.assignment))
        before = self.state()
        self.assertEqual(before["run_repairs"], 10)
        self.assertEqual([(item["id"], item["attempt"]) for item in before["assignments"]],
                         [(number, 1) for number in range(1, 12)])
        self.assertEqual(self.call("cancel", "Exhausted repair allowance")["phase"], "cancelled")
        self.assertEqual(self.state()["run_repairs"], 10)
        self.assertEqual(self.state()["assignments"], before["assignments"])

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
        self.dispatch(env=self.worker_env(), expected=0)
        self.call("integrate")
