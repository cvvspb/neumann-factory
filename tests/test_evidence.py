"""Captured checks, their validity and the completion gate."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import uuid

from factory_case import commit, FactoryCase, git, registered_reports, run_record
from neumann_factory.common import Refused, is_held
from neumann_factory.project import read_candidate
from neumann_factory.run import Run
from run_records import seal, sha256, write_run


class SavedEvidenceTests(unittest.TestCase):
    """The rules of the Evidence module, on a run saved without a delivery."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()
        self.directory = self.project / ".agent/runs/run"
        self.record = write_run(self.directory, project=self.project, base="a" * 40, candidate="b" * 40, config={
            "project_id": "fixture", "checks": [{"id": "unit", "argv": ["true"]}]})
        self.saved = json.loads(self.record.read_bytes())
        self.check, = self.saved["evidence"]["checks"]
        self.review, = self.saved["sessions"]["invocations"]

    def load(self, checks=None, reviews=None, alterations=()):
        """Read the run back with its checks, what was found altered or its Verifier invocations replaced."""
        self.record.write_text(seal(self.saved | {
            "evidence": {"checks": [self.check] if checks is None else checks, "alterations": alterations},
            "sessions": self.saved["sessions"] | {"invocations": [self.review] if reviews is None else reviews}}))
        return Run.read(self.project, "run")

    def problem(self, **records):
        return self.load(**records).completion.problem

    def settled(self, **fields):
        """Return the review with some fields of its settlement replaced."""
        return self.review | {"settlement": self.review["settlement"] | fields}

    def test_only_a_current_pass_with_its_required_results_supports_completion(self):
        self.assertIsNone(self.problem())
        pending = {key: value for key, value in self.review.items() if key != "settlement"}
        newer = {"id": str(uuid.uuid4())}
        failed = self.check | {"id": "again", "outcome": "failed", "exit_status": 1}
        again = self.check | {"id": "again"}
        first_altered, again_altered = (
            {"execution": name, "problems": ["Check output altered or missing: checks/unit/stdout"]} for name in ("unit", "again"))
        covering_none = self.review | {"context": {"checks": {}, "alterations": 0}}
        after_alteration = self.review | {"context": {"checks": {}, "alterations": 1}}
        for label, records, problem in (
            ("no review", {"reviews": []}, "Missing current Verifier report."),
            ("review in progress", {"reviews": [pending]}, "awaiting reconciliation"),
            ("newer review in progress", {"reviews": [self.review, pending | newer]}, "awaiting reconciliation"),
            *((f"newer review {outcome}", {"reviews": [self.review, pending | newer | {"settlement": {"outcome": outcome}}]},
               "Missing current Verifier report.") for outcome in ("failed", "lost")),
            ("earlier integration", {"reviews": [self.review | {"integration": 0}]}, "Missing current Verifier report."),
            ("other checks", {"reviews": [covering_none]}, "Missing current Verifier report."),
            ("newer check", {"checks": [self.check, again]}, "Missing current Verifier report."),
            ("altered check", {"alterations": [first_altered]}, "Missing current Verifier report."),
            ("pass before an altered check", {"checks": [self.check, again], "alterations": [again_altered]},
             "Missing current Verifier report."),
            ("review of no check before an alteration", {"alterations": [first_altered], "reviews": [covering_none]},
             "Missing current Verifier report."),
            ("review after an alteration", {"alterations": [first_altered], "reviews": [after_alteration]},
             "Missing required checks: unit"),
            ("review before another alteration", {"checks": [self.check, again], "reviews": [after_alteration],
                                                  "alterations": [first_altered, again_altered]},
             "Missing current Verifier report."),
            ("missing check", {"checks": [], "reviews": [covering_none]}, "Missing required checks: unit"),
            ("check of an earlier integration", {"checks": [self.check | {"integration": 0}], "reviews": [covering_none]},
             "Missing required checks: unit"),
            ("failed check", {"checks": [self.check, failed],
                              "reviews": [self.review | {"context": {"checks": {"unit": "again"}, "alterations": 0}}]},
             "failed, unfinished or ineligible"),
            ("unsound check", {"checks": [self.check | {"ineligible_reason": "The checkout changed."}]},
             "failed, unfinished or ineligible"),
        ):
            with self.subTest(label):
                self.assertIn(problem, self.problem(**records))
        report, capture = (self.review["settlement"][key]["path"] for key in ("report", "capture"))
        output = json.loads((self.directory / capture).read_bytes())["capture_outputs"][0]["path"]
        for path, problem in ((self.check["outputs"][0]["path"], "Check output hash mismatch"),
                              (report, "Verifier report hash mismatch"),
                              *((path, "Worker capture was altered") for path in (capture, output))):
            with self.subTest(altered=path):
                file = self.directory / path
                original = file.read_bytes()
                file.write_bytes(original + b"altered")
                self.assertIn(problem, self.problem())
                file.write_bytes(original)
        manifest = self.directory / capture
        manifest.write_text(json.dumps({"capture_outputs": []}))
        self.assertIn("left incomplete", self.problem(
            reviews=[self.settled(capture={"path": capture, "sha256": sha256(manifest)})]))

    def test_nothing_counts_without_a_pin(self):
        self.saved["run"].update(phase="building", candidate=None)
        run = self.load()
        self.assertEqual(run.completion.problem, "Missing current Verifier report.")
        self.assertEqual(run.captured.outstanding, ("unit",))
        self.assertEqual(run.captured.current_checks["unit"]["outcome"], "missing")

    def test_a_registered_report_must_come_from_its_own_invocation(self):
        for reviews in ([self.review | {"id": str(uuid.uuid4())}], [self.settled(report=None)],
                        [self.settled(capture=self.review["settlement"]["report"])], [self.settled(outcome="unknown")],
                        [self.review | {"integration": None}],
                        *([self.review | {"context": {key: value for key, value in self.review["context"].items() if key != gone}}]
                          for gone in ("checks", "alterations"))):
            with self.subTest(reviews=reviews), self.assertRaisesRegex(Refused, r"\(invocations\)"):
                self.load(reviews=reviews)

    def test_the_verdict_and_blocking_omissions_decide(self):
        omission = {"description": "No access to the device.", "blocking": True}
        for fields, problem in (({"verdict": "fail"}, "Verifier is fail"),
                                ({"verdict": "inconclusive"}, "Verifier is inconclusive"),
                                ({"omissions": [omission]}, "acceptance-blocking omission"),
                                ({"omissions": [omission | {"blocking": False}]}, None)):
            with self.subTest(fields=fields):
                path = self.review["settlement"]["report"]["path"]
                report = self.directory / path
                report.write_text(json.dumps({"verdict": "pass", "omissions": []} | fields))
                found = self.problem(reviews=[self.settled(report={"path": path, "sha256": sha256(report)})])
                self.assertEqual(found is None, problem is None)
                self.assertIn(problem or "", found or "")

    def test_a_check_with_impossible_saved_values_is_refused(self):
        running = self.check | {"outcome": "running", "exit_status": None, "finished_at": None}
        pin = self.check["before"]
        damaged = [("status", running | {"outcome": value}) for value in (None, "unknown", "passed", "interrupted")]
        damaged += [("status", self.check | fields)
                    for fields in ({"exit_status": 1}, {"outcome": "failed", "exit_status": 0})]
        damaged += [("before observation", self.check | {"before": before}) for before in (
            None, [], *(pin | {field: value} for field, value in (
                ("commit", "a" * 41), ("commit", "z" * 40), ("commit", None), ("status", []), ("status", None),
                ("dirty_fingerprint", "a" * 40), ("dirty_fingerprint", "z" * 64), ("dirty_fingerprint", None))),
            *({key: value for key, value in pin.items() if key != field} for field in pin))]
        damaged.append(("before observation", {key: value for key, value in self.check.items() if key != "before"}))
        for kind, check in damaged:
            with self.subTest(kind=kind, check=check), \
                    self.assertRaisesRegex(Refused, f"invalid saved {kind} for unit"):
                self.load(checks=[check])
        for integration in (None, "1", True):
            with self.subTest(integration=integration), self.assertRaisesRegex(Refused, r"\(checks\)"):
                self.load(checks=[self.check | {"integration": integration}])
        self.assertTrue(self.load(checks=[running]).captured.unfinished)

    def test_an_alteration_must_name_a_saved_execution_and_its_problems(self):
        valid = {"execution": "unit", "problems": ["Check output altered or missing: checks/unit/stdout"]}
        self.assertEqual(self.load(alterations=[valid]).captured.outstanding, ("unit",))
        for alterations in (None, {}, ["unit"], [valid | {"execution": "gone"}], [{"problems": valid["problems"]}],
                            *([valid | {"problems": problems}] for problems in (None, [], "altered", [None]))):
            with self.subTest(alterations=alterations), self.assertRaisesRegex(Refused, r"\(alterations\)"):
                self.load(alterations=alterations)

    def test_a_pass_counts_only_if_its_own_record_shows_an_unchanged_clean_checkout(self):
        pin = self.check["before"]
        dirty = pin | {"status": " M code.py\n", "dirty_fingerprint": "1" * 64}
        changed = "The checkout after the check is missing or differs"
        for label, fields, problem in (
            ("no after", {"after": None}, changed),
            ("dirty after", {"after": dirty}, changed),
            ("another commit after", {"after": pin | {"commit": "c" * 40}}, changed),
            ("dirty before", {"before": dirty}, "uncommitted changes before the check"),
            ("dirty throughout", {"before": dirty, "after": dirty}, "uncommitted changes before the check"),
            ("missing output", {"outputs": self.check["outputs"][:1]}, "not captured in full"),
        ):
            for saved in ({}, {"ineligible_reason": "The checkout changed."}):
                with self.subTest(label, saved=saved):
                    run = self.load(checks=[self.check | fields | saved])
                    self.assertIn("ineligible: unit" if saved else problem, run.completion.problem)
                    self.assertEqual(run.captured.outstanding, ("unit",))
                    self.assertEqual([item["id"] for item in run.captured.unsuccessful], ["unit"])
        del self.check["after"]
        self.assertIn(changed, self.problem())

    def test_the_summary_keeps_every_check_run_that_did_not_count(self):
        paths = {"output_paths": ["checks/unit/stdout"]}
        slow = self.check | paths | {"id": "slow", "outcome": "timeout", "exit_status": -9, "integration": 0,
                                     "ineligible_reason": "The check outcome is timeout."}
        gone = self.check | {"id": "gone", "outcome": "unavailable", "exit_status": None,
                             "error": "No such command", "ineligible_reason": "The check outcome is unavailable."}
        dirty = self.check | paths | {"id": "dirty", "ineligible_reason": "The checkout changed."}
        run = self.load(checks=[slow, gone, dirty, self.check])
        self.assertEqual(
            [(item["id"], item["outcome"], item["output_paths"], item["problem"]) for item in run.captured.unsuccessful],
            [("slow", "timeout", ["checks/unit/stdout"], "The check outcome is timeout."),
             ("gone", "unavailable", [], "No such command"),
             ("dirty", "passed", ["checks/unit/stdout"], "The checkout changed.")])


class EvidenceTests(FactoryCase):
    # Scripts for checks that act differently while a marker file exists in the run's folder.
    FAIL_UNIT = ("from pathlib import Path; run, = Path('.agent/runs').glob('*/run.json'); "
                 "raise SystemExit(7 if run.with_name('fail-unit').exists() else 0)")
    LEAVE_FILE = [sys.executable, "-c", "from pathlib import Path\n"
                  "run, = Path('.agent/runs').glob('*/run.json')\n"
                  "if run.with_name('leave-file').exists(): Path('leftover').touch()"]

    def change_command(self, script, timeout=3):
        config = json.loads(self.config_path.read_text())
        config["checks"][0].update(argv=[sys.executable, "-B", "-c", script], timeout_seconds=timeout)
        self.config_path.write_text(json.dumps(config))
        commit(self.root)

    def add_check(self, name="second", argv=(sys.executable, "-c", "print('sibling pass')")):
        config = json.loads(self.config_path.read_text())
        config["checks"].append({"id": name, "argv": argv})
        self.config_path.write_text(json.dumps(config))
        commit(self.root)

    def test_integrate_refuses_changed_agreement_and_evidence(self):
        self.create_run()
        before = self.state()
        original_path = self.directory / before["assignments"][0]["path"]
        original = original_path.read_bytes()
        original_path.write_text("Different acceptance criteria.")
        self.assertIn("Original assignment", self.call("integrate", expected=2).stderr)
        original_path.write_bytes(original)
        self.assertEqual(self.state(), before)
        self.call("integrate")
        before = self.state()
        output = self.directory / before["checks"][0]["outputs"][0]["path"]
        original_output = output.read_bytes()
        output.write_text("Altered evidence.")
        problem = "Check output altered or missing: " + before["checks"][0]["outputs"][0]["path"]
        self.assertIn(problem, self.call("resume")["mismatches"])
        self.assertIn(problem, self.report(expected=2).stderr)
        self.assertEqual(self.state(), before)
        leftover = self.root / "leftover"
        leftover.touch()
        self.assertIn("Pinned candidate", self.call("integrate", expected=2).stderr)
        self.assertEqual(self.state(), before)
        leftover.unlink()
        output.write_bytes(original_output)
        self.assertEqual(self.call("integrate")["checks"], [])
        self.assertEqual(self.state(), before)

    def test_integrate_reruns_a_check_with_altered_output(self):
        self.add_check()
        self.start()
        self.report()
        altered, sibling = self.state()["checks"]
        output = self.directory / altered["outputs"][0]["path"]
        output.write_text("Altered evidence.")
        self.assertIn("Check output altered", self.call("complete", expected=2).stderr)
        self.assertEqual(self.counting_checks(), [False, True])
        rerun, = self.call("integrate")["checks"]
        self.assertEqual(rerun["check_id"], altered["check_id"])
        state = self.state()
        self.assertEqual(self.counting_checks(), [False, True, True])
        self.assertIn("Withdrew results with altered or missing output: " + altered["id"], next(
            item["reason"] for item in state["history"] if item["event"] == "integrate-retry"))
        problem = "Check output altered or missing: " + altered["outputs"][0]["path"]
        self.assertEqual(state["checks"][:2], [altered, sibling])
        self.assertEqual(state["alterations"], [{"execution": altered["id"], "problems": [problem]}])
        self.assertIsNone(self.counting_review())
        self.assertEqual(state["integration"]["number"], 1)
        self.assertEqual(state["run_repairs"], 0)
        self.assertEqual(output.read_text(), "Altered evidence.")

    def test_integrate_reruns_every_check_with_altered_output(self):
        self.add_check()
        self.start()
        self.alter_outputs()
        self.assertEqual({(item["check_id"], item["eligible"]) for item in self.call("integrate")["checks"]},
                         {("second", True), ("unit", True)})
        self.assertEqual(self.counting_checks(), [False, False, True, True])

    def alter_outputs(self):
        """Alter the standard output of every saved check. Return what restores each file."""
        files = [self.directory / check["outputs"][0]["path"] for check in self.state()["checks"]]
        saved = {file: file.read_bytes() for file in files}
        for file in files:
            file.write_text("Altered evidence.")
        return saved

    def test_a_withdrawn_result_never_returns_even_if_the_retry_stops_early(self):
        # "second" runs first and leaves an untracked file, which stops the retry before "unit".
        self.change_command(self.FAIL_UNIT)
        self.add_check(argv=self.LEAVE_FILE)
        self.start()
        self.report()
        saved = self.alter_outputs()
        for marker in ("leave-file", "fail-unit"):
            (self.directory / marker).touch()
        stopped = json.loads(self.call("integrate", expected=1).stdout)
        self.assertEqual([check["check_id"] for check in stopped["checks"]], ["second"])
        for file, data in saved.items():
            file.write_bytes(data)
        (self.root / "leftover").unlink()
        (self.directory / "leave-file").unlink()
        resumed = self.call("resume")
        self.assertEqual((resumed["mismatches"], resumed["outstanding_checks"]), ([], ["second", "unit"]))
        self.assertEqual(resumed["required_checks"]["unit"]["outcome"], "missing")
        self.assertIn("Missing current Verifier report", self.call("complete", expected=2).stderr)
        retried = json.loads(self.call("integrate", expected=1).stdout)
        self.assertEqual([(check["check_id"], check["outcome"]) for check in retried["checks"]],
                         [("second", "passed"), ("unit", "failed")])
        self.report()
        self.assertIn("failed, unfinished or ineligible", self.call("complete", expected=2).stderr)

    def test_a_withdrawal_is_saved_before_the_first_check_starts(self):
        from neumann_factory import run as delivery

        self.start()
        self.report()
        before = self.state()
        saved = self.alter_outputs()
        save = delivery.Run._save

        def stop_after_save(instance, event, reason):
            save(instance, event, reason)
            raise KeyboardInterrupt

        root = self.root.resolve()
        with delivery.lock_checkout(root), patch.object(delivery.Run, "_save", stop_after_save):
            with self.assertRaises(KeyboardInterrupt):
                delivery.Run.open(root).integrate()
        state = self.state()
        self.assertEqual(state["history"][-1]["event"], "integrate-retry")
        self.assertEqual((state["checks"], state["invocations"]), (before["checks"], before["invocations"]))
        self.assertEqual([item["execution"] for item in state["alterations"]], [before["checks"][0]["id"]])
        for file, data in saved.items():
            file.write_bytes(data)
        self.assertEqual(self.call("resume")["outstanding_checks"], ["unit"])
        self.assertIn("Missing current Verifier report", self.call("complete", expected=2).stderr)
        self.assertEqual([check["check_id"] for check in self.call("integrate")["checks"]], ["unit"])
        self.assertEqual(self.counting_checks(), [False, True])
        self.assertIn("Missing current Verifier report", self.call("complete", expected=2).stderr)

    def test_later_changes_to_a_withdrawn_result_do_not_matter(self):
        self.add_altering_check(target="unit", output=1)
        self.start()
        self.alter_outputs()
        (self.directory / "alter").touch()
        error_output = self.directory / self.state()["checks"][2]["outputs"][1]["path"]
        self.assertEqual([(check["check_id"], check["eligible"]) for check in self.call("integrate")["checks"]],
                         [("first", True), ("second", True), ("unit", True)])
        self.assertEqual(error_output.read_text(), "changed mid-check")
        self.assertEqual(self.call("resume")["mismatches"], [])

    def add_altering_check(self, target="first", output=0):
        """Configure "first", "second" and "unit", which run in this order.

        While the marker exists, "second" alters an output of the latest execution of `target`.
        """
        self.add_check("first", [sys.executable, "-c", "print('first pass')"])
        self.add_check(argv=[sys.executable, "-c", "import json; from pathlib import Path\n"
                             "for marker in Path('.agent/runs').glob('*/alter'):\n"
                             "    checks = json.loads(marker.with_name('run.json').read_bytes())['evidence']['checks']\n"
                             f"    target = [item for item in checks if item['check_id'] == {target!r}][-1]\n"
                             f"    (marker.parent / target['outputs'][{output}]['path']).write_text('changed mid-check')\n"])

    def test_a_check_does_not_count_if_another_output_was_altered_while_it_ran(self):
        self.add_altering_check()
        for restored in (True, False):
            with self.subTest(restored=restored):
                self.create_run()
                marker = self.directory / "alter"
                marker.touch()
                stopped = json.loads(self.call("integrate", expected=1).stdout)
                self.assertEqual([(item["check_id"], item["outcome"]) for item in stopped["checks"]],
                                 [("first", "passed"), ("second", "passed")])
                self.assertFalse(stopped["checks"][1]["eligible"])
                first, second = self.state()["checks"]
                output = first["outputs"][0]["path"]
                problem = "Check output altered or missing: " + output
                self.assertEqual((stopped["check_problem"], second["ineligible_reason"]), (problem, problem))
                marker.unlink()
                if restored:
                    (self.directory / output).write_text("first pass\n")
                self.assertEqual(self.counting_checks(), [restored, False])
                self.assertEqual([item["check_id"] for item in self.call("integrate")["checks"]],
                                 ["second", "unit"] if restored else ["first", "second", "unit"])
                self.assertEqual(self.state()["checks"][1], second)
                self.assertEqual(self.counting_checks()[:2], [restored, False])
                self.call("cancel")

    def test_a_retry_replaces_altered_output_but_stops_at_new_damage(self):
        self.add_altering_check()
        self.start()
        self.alter_outputs()
        marker = self.directory / "alter"
        marker.touch()
        stopped = json.loads(self.call("integrate", expected=1).stdout)
        self.assertEqual([item["check_id"] for item in stopped["checks"]], ["first", "second"])
        self.assertEqual(stopped["check_problem"],
                         "Check output altered or missing: " + stopped["checks"][0]["outputs"][0]["path"])
        marker.unlink()
        self.assertEqual([item["check_id"] for item in self.call("integrate")["checks"]], ["first", "second", "unit"])
        self.assertEqual(self.call("resume")["mismatches"], [])

    def test_an_earlier_integration_of_the_same_commit_never_counts(self):
        self.start()
        self.report()
        self.assertIsNotNone(self.counting_review())
        self.call("repair")
        self.assertEqual((self.counting_checks(), self.counting_review()), ([False], None))
        first = self.state()
        self.call("integrate")
        state = self.state()
        self.assertEqual([check["integration"] for check in state["checks"]], [1, 2])
        self.assertEqual((state["checks"][0], state["invocations"]), (first["checks"][0], first["invocations"]))
        self.assertEqual((self.counting_checks(), self.counting_review()), ([False, True], None))
        self.assertIn("Missing current Verifier report", self.call("complete", expected=2).stderr)

    def refuse_edited_record(self, edit):
        """Edit the saved record but not its hash. Every command refuses it and writes nothing. Then restore it."""
        def files():
            return {path: path.read_bytes() for path in self.directory.rglob("*") if path.is_file()}

        record = self.directory / "run.json"
        original = record.read_bytes()
        damaged = json.loads(original)
        edit(damaged)
        record.write_text(json.dumps(damaged))
        before = files()
        for command in ("resume", "integrate", "dispatch", "repair", "complete", "cancel"):
            with self.subTest(command=command):
                self.assertIn(f"edited outside the Factory: {record.resolve()}.", self.call(command, expected=2).stderr)
        self.assertEqual(files(), before)
        record.write_bytes(original)

    def test_a_lowered_number_cannot_bring_back_results_from_before_a_repair(self):
        self.start()
        self.report()
        self.call("repair")
        (self.root / "code.py").write_text("print('unchecked')\n")
        commit(self.root)
        self.refuse_edited_record(lambda record: record["run"]["integration"].update(number=0))
        self.assertEqual([check["check_id"] for check in self.call("integrate")["checks"]], ["unit"])
        self.assertEqual(self.state()["integration"]["number"], 2)
        self.assertIn("Missing current Verifier report", self.call("complete", expected=2).stderr)

    def test_an_edited_review_cannot_complete_the_run_and_a_fresh_one_can(self):
        self.start()
        self.report()
        check, = self.state()["checks"]
        (self.directory / check["outputs"][0]["path"]).write_text("altered")
        self.call("integrate")
        current = Run.read(self.root.resolve(), self.run_id).captured.executions
        self.refuse_edited_record(lambda record: record["sessions"]["invocations"][-1]["context"].update(checks=current))
        self.assertIn("Missing current Verifier report", self.call("complete", expected=2).stderr)
        self.report()
        for expected, env in ((7, {"FACTORY_FIXTURE_EXIT": "7"}), (2, {"FACTORY_FIXTURE_RESULT": (
                '{"verdict": "fail", "verdict": "pass", "omissions": []}')})):
            self.dispatch("--role", "verifier", expected=expected, env=self.worker_env(**env))
            self.refuse_edited_record(
                lambda record: record["sessions"]["invocations"][-1]["settlement"].update(outcome="registered"))
            self.assertIn("Missing current Verifier report", self.call("complete", expected=2).stderr)
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_a_failed_check_cannot_leave_the_saved_configuration(self):
        failure = self.start_toggleable_evidence_check()
        self.call("integrate", expected=1)
        self.report()
        failed = "ineligible: " + next(check["id"] for check in self.state()["checks"] if check["check_id"] == "unit")
        self.assertIn(failed, self.call("complete", expected=2).stderr)
        passing = [check for check in self.state()["config"]["checks"] if check["id"] != "unit"]
        self.refuse_edited_record(lambda record: record["run"]["config"].update(checks=passing))
        self.assertIn(failed, self.call("complete", expected=2).stderr)
        failure.unlink()
        self.assertEqual([check["check_id"] for check in self.call("integrate")["checks"]], ["unit"])
        self.report()
        self.call("complete")

    def test_initial_integration_reobserves_checkout_and_inputs_after_preparation(self):
        from neumann_factory import run as delivery

        guide = self.root / "local-guide.md"
        guide.write_text("Original local guide.\n")
        with (self.root / ".gitignore").open("a") as ignore:
            ignore.write(guide.name + "\n")
        self.config_path.write_text(json.dumps(self.config | {
            "documents": ["requirements.md", guide.name],
        }))
        commit(self.root)
        code = self.root / "code.py"
        original_code = code.read_bytes()
        self.create_run()
        # A committed guide change makes integration prepare a fresh snapshot.
        (self.root / "AGENTS.md").write_text("Updated committed guide.\n")
        commit(self.root)
        record, handoff = (self.directory / name for name in ("run.json", "handoff.md"))
        before = record.read_bytes(), handoff.read_bytes()
        original_snapshot = delivery.save_snapshot
        for drift, diagnostic in (
            ("working tree", "Checkout changed during integration"),
            ("HEAD", "Checkout changed during integration"),
            ("ignored guide", delivery.INPUT_DRIFT),
        ):
            with self.subTest(drift=drift):
                instance = delivery.Run.open(self.root.resolve())
                def prepare_snapshot(*args):
                    manifest = original_snapshot(*args)
                    if drift == "working tree":
                        code.write_text("# Changed during integration.\n")
                    if drift == "HEAD":
                        git(self.root, "commit", "--allow-empty", "-qm", "moved HEAD during snapshot")
                    elif drift == "ignored guide":
                        guide.write_text("Changed during snapshot preparation.\n")
                    return manifest

                with patch.object(delivery, "save_snapshot", side_effect=prepare_snapshot):
                    with self.assertRaises(delivery.Refused) as refused:
                        instance.integrate()
                self.assertIn(diagnostic, str(refused.exception))
                self.assertEqual((record.read_bytes(), handoff.read_bytes()), before)
                code.write_bytes(original_code)
                guide.write_text("Original local guide.\n")
        self.call("integrate")
        accepted = self.state()
        self.assertEqual(accepted["candidate"]["commit"], git(self.root, "rev-parse", "HEAD"))
        self.assertEqual(accepted["integration"], {"number": 1, "commit": accepted["candidate"]["commit"]})
        self.assertEqual(self.counting_checks(), [True])

    def test_integrate_requires_guide_changes_in_the_candidate_commit(self):
        guide = self.root / "local-guide.md"
        guide.write_text("Initial guide.\n")
        with (self.root / ".gitignore").open("a") as ignored:
            ignored.write("/local-guide.md\n")
        config = self.config | {"documents": [*self.config["documents"], guide.name]}
        self.config_path.write_text(json.dumps(config))
        commit(self.root)
        self.create_run()
        before = self.state()
        guide.write_text("Updated guide.\n")
        self.assertEqual(git(self.root, "status", "--porcelain"), "")
        refused = self.call("integrate", expected=2)
        self.assertIn("Project input change must be committed", refused.stderr)
        self.assertIn(guide.name, refused.stderr)
        self.assertEqual(self.state(), before)
        git(self.root, "add", "--force", guide.name)
        commit(self.root)
        self.call("integrate")
        self.assertNotEqual(self.state()["accepted_input_fingerprint"], before["accepted_input_fingerprint"])

    def assert_evidence_context_unchanged(self, initial):
        state = self.state()
        self.assertFalse(initial["candidate"]["status"])
        for field in ("candidate", "accepted_input_fingerprint", "config", "integration"):
            self.assertEqual(state[field], initial[field])
        for check in state["checks"]:
            self.assertEqual(check["before"], initial["candidate"])
            self.assertEqual(check["after"], initial["candidate"])
        for check in state["checks"][len(initial["checks"]):]:
            self.assertEqual(check["integration"], initial["integration"]["number"])

    def start_toggleable_evidence_check(self):
        self.change_command(self.FAIL_UNIT)
        self.add_check()
        self.create_run()
        failure = self.directory / "fail-unit"
        failure.touch()
        return failure

    @staticmethod
    def opening_results(prompt):
        return json.loads(next(line.partition(": ")[2] for line in prompt.splitlines()
                               if line.startswith("Current result of each required check: ")))

    def test_saved_state_names_a_problem_and_only_a_refusal_adds_its_remedy(self):
        remedy, problem = "Run init", "framework_ref must be a full Factory commit ID."
        self.change_command("import json; from pathlib import Path; path = Path('.agent/project.json'); "
                            "config = json.loads(path.read_bytes()); config.pop('framework_ref'); "
                            "path.write_text(json.dumps(config))")
        self.create_run()
        result = json.loads(self.call("integrate", expected=1).stdout)
        self.assertIn(problem, str(result["constraints"]))
        self.assertIn(problem, self.state()["checks"][0]["ineligible_reason"])
        self.assertIn(problem, str(self.call("resume")["mismatches"]))
        for saved in (json.dumps(result), (self.directory / "run.json").read_text(),
                      (self.directory / "handoff.md").read_text()):
            self.assertNotIn(remedy, saved)
        self.assertIn(f"{problem} {remedy}", self.call("repair", expected=2).stderr)

    def test_altered_output_of_a_failed_check_blocks_review_until_it_runs_again(self):
        failure = self.start_toggleable_evidence_check()
        self.call("integrate", expected=1)
        failed = next(item for item in self.state()["checks"] if item["check_id"] == "unit")
        output = self.directory / failed["outputs"][0]["path"]
        output.write_text("All tests passed.")
        problem = "Check output altered or missing: " + failed["outputs"][0]["path"]
        self.assertIn(problem, self.call("resume")["mismatches"])
        self.assertIn(problem, self.dispatch(expected=2).stderr)
        self.fixture_executable("codex")
        built = json.loads(self.dispatch("--role", "builder", expected=0, env=self.worker_env()).stdout)
        self.assertEqual(built["known_problems"], [problem])
        failure.unlink()
        self.assertEqual([item["check_id"] for item in self.call("integrate")["checks"]], ["unit"])
        self.assertEqual(self.call("resume")["mismatches"], [])
        self.report()

    def test_a_check_missing_after_a_repair_is_not_shown_with_its_earlier_pass(self):
        # "second" sorts first and leaves an untracked file, so "unit" cannot run after the repair.
        self.add_check(argv=self.LEAVE_FILE)
        self.start()
        self.call("repair")
        (self.directory / "leave-file").touch()
        self.call("integrate", expected=1)
        (self.root / "leftover").unlink()
        resumed = self.call("resume")
        self.assertEqual(resumed["outstanding_checks"], ["second", "unit"])
        self.assertEqual({name: check["outcome"] for name, check in resumed["required_checks"].items()},
                         {"second": "passed", "unit": "missing"})
        self.fixture_executable("claude")
        reviewed = json.loads(self.dispatch(expected=0, env=self.worker_env()).stdout)
        results = self.opening_results((Path(reviewed["capture_directory"]) / "prompt.md").read_text())
        self.assertEqual((results["second"]["outcome"], results["second"]["eligible"]), ("passed", False))
        self.assertIn("working-tree contents changed", results["second"]["ineligible_reason"])
        self.assertEqual(results["unit"], {"outcome": "missing", "eligible": False, "output_paths": []})
        self.assertEqual(set(reviewed["launch_context"]["checks"]), {"second"})

    def test_a_verifier_can_review_failing_checks_without_unlocking_completion(self):
        failure = self.start_toggleable_evidence_check()
        self.call("integrate", expected=1)
        self.fixture_executable("claude")
        reviewed = json.loads(self.dispatch(expected=0, env=self.worker_env()).stdout)
        self.assertEqual(reviewed["worker_role"], "verifier")
        prompt = (Path(reviewed["capture_directory"]) / "prompt.md").read_text()
        results = self.opening_results(prompt)
        self.assertEqual({name: (item["outcome"], item["eligible"]) for name, item in results.items()},
                         {"second": ("passed", True), "unit": ("failed", False)})
        self.assertEqual(results["unit"]["ineligible_reason"], "The check outcome is failed.")
        self.assertEqual(reviewed["run"]["outstanding_checks"], ["unit"])
        self.assertIn("failed, unfinished or ineligible", self.call("complete", expected=2).stderr)
        self.assertEqual(self.call("resume")["outstanding_checks"], ["unit"])
        failure.unlink()
        self.call("integrate")
        self.assertIn("Missing current Verifier report", self.call("complete", expected=2).stderr)

    def test_evidence_validation_retries_only_failed_checks_and_noops_after_pass(self):
        failure = self.start_toggleable_evidence_check()
        self.call("integrate", expected=1)
        self.call("repair")
        first = json.loads(self.call("integrate", expected=1).stdout)
        checks = {check["check_id"]: check for check in first["checks"]}
        self.assertEqual(set(checks), {"unit", "second"})
        self.assertTrue(checks["second"]["eligible"])
        self.assertEqual(checks["unit"]["outcome"], "failed")
        initial = self.state()
        self.report(verdict="fail")
        failure.unlink()
        retried = self.call("integrate")
        retry_ids = {check["check_id"] for check in retried["checks"]}
        self.assertEqual(retry_ids, {name for name, result in checks.items() if not result["eligible"]})
        self.assertIn("Missing current Verifier report.", self.call("resume")["constraints"])
        self.assertEqual(self.state()["run_repairs"], 1)
        self.assert_evidence_context_unchanged(initial)
        retried_event, = [item for item in self.state()["history"] if item["event"] == "integrate-retry"]
        self.assertIn("Retried outstanding checks", retried_event["reason"])
        self.report()
        before = self.state()
        self.assertEqual(self.call("integrate")["checks"], [])
        self.assertEqual(self.state(), before)

    def test_evidence_validation_reports_check_output_and_report_tampering(self):
        self.start()
        self.report()
        state = self.state()
        output = self.directory / state["checks"][0]["outputs"][0]["path"]
        active = self.directory / registered_reports(state)[0]["path"]
        evidence = [output.read_bytes(), active.read_bytes()]
        output.write_text("altered output")
        active.write_text("altered report")
        problems = self.call("resume")["mismatches"]
        self.assertIn("Check output altered", problems[0])
        self.assertIn("Verifier report altered", problems[1])
        self.assertIn("Check output altered", self.call("complete", expected=2).stderr)
        self.assertEqual(self.state(), state)
        for path, data in zip((output, active), evidence):
            path.write_bytes(data)
        saved_input = self.directory / state["inputs"][0]["path"]
        original = saved_input.read_bytes()
        saved_input.write_bytes(original + b"altered")
        self.assertIn("altered or missing: " + state["inputs"][0]["path"], self.call("complete", expected=2).stderr)
        saved_input.write_bytes(original)
        self.call("complete")

    def test_completion_gate_uses_the_same_verifier_bytes_for_hash_and_verdict(self):
        self.start()
        self.report(verdict="fail")
        report, = registered_reports(self.state())
        active = self.directory.resolve() / report["path"]
        failing = active.read_bytes()
        passing = json.dumps(json.loads(failing) | {"verdict": "pass"}).encode()
        read_bytes = Path.read_bytes

        def replace_after_read(path):
            data = read_bytes(path)
            if path == active and data == failing:
                path.write_bytes(passing)
            return data

        instance = Run.read(self.root.resolve(), self.run_id)
        with patch.object(Path, "read_bytes", replace_after_read):
            self.assertEqual(instance.completion.problem, "Verifier is fail, not pass.")
        self.assertEqual(active.read_bytes(), passing)
        self.assertEqual(instance.completion.problem, "Verifier report hash mismatch.")

    def test_completion_revalidates_candidate_inputs_and_evidence_after_preparing_save(self):
        from neumann_factory import run as delivery

        self.start()
        self.fixture_executable("claude")
        result = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        state = self.state()
        check, = state["checks"]
        report, = registered_reports(state)
        record, handoff = (self.directory / name for name in ("run.json", "handoff.md"))
        before = record.read_bytes(), handoff.read_bytes()
        render = delivery.Run._render_handoff
        root = self.root.resolve()
        for path, diagnostic in (
            (self.root / "code.py", delivery.CANDIDATE_DRIFT),
            (self.directory / state["assignments"][0]["path"], "Original assignment altered or missing"),
            (self.directory / check["outputs"][0]["path"], "Check output altered"),
            (self.directory / report["path"], "Verifier report altered"),
            *((Path(result["capture_directory"]) / name, "capture was altered")
              for name in ("stdout.jsonl", "stderr.log", "prompt.md", "events.jsonl", "review.diff")),
        ):
            with self.subTest(path=path.name):
                original = path.read_bytes()

                def change_after_render(instance, status):
                    data = render(instance, status)
                    path.write_bytes(original + b"\nchanged during completion\n")
                    return data

                try:
                    with (delivery.lock_checkout(root),
                          patch.object(delivery.Run, "_render_handoff", change_after_render)):
                        instance = delivery.Run.open(root)
                        with self.assertRaises(delivery.Refused) as refused:
                            instance.complete_if_verified()
                    self.assertIn(diagnostic, str(refused.exception))
                    self.assertEqual((record.read_bytes(), handoff.read_bytes()), before)
                finally:
                    path.write_bytes(original)
        produced, = state["invocations"]
        for identity in ("broken-id", str(uuid.uuid4())):
            with self.subTest(identity=identity):
                damaged = run_record(state | {"invocations": [produced | {"id": identity}]}).encode()
                record.write_bytes(damaged)
                for command in (("resume",), ("dispatch",), ("complete",)):
                    self.assertIn("(invocations)", self.call(*command, expected=2).stderr)
                self.assertEqual((record.read_bytes(), handoff.read_bytes()), (damaged, before[1]))
        record.write_bytes(before[0])
        completed = self.call("complete")
        self.assertEqual((completed["phase"], completed["verifier_report"]), ("complete", result["report_id"]))
        self.assertEqual(completed["mismatches"], [])
        saved = self.state()
        for key in ("checks", "integration", "coordinators", "invocations", "inputs"):
            self.assertEqual(saved[key], state[key])
        self.assertEqual(saved["history"][:-1], state["history"])

    def test_completion_refuses_failed_checkout_observation_after_first_validation(self):
        from neumann_factory import run as delivery

        self.start()
        self.report()
        record, handoff = (self.directory / name for name in ("run.json", "handoff.md"))
        before = record.read_bytes(), handoff.read_bytes()
        root = self.root.resolve()
        with delivery.lock_checkout(root):
            instance = delivery.Run.open(root)
            with patch.object(delivery, "read_candidate", side_effect=[
                self.state()["candidate"], OSError("Fixture checkout observation failed."),
            ]):
                with self.assertRaisesRegex(OSError, "Fixture checkout observation failed"):
                    instance.complete_if_verified()
        self.assertEqual((record.read_bytes(), handoff.read_bytes()), before)
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_a_moved_target_branch_leaves_the_verified_candidate_alone(self):
        primary = self.root
        self.root = self.area / "feature"
        git(primary, "worktree", "add", "-b", "feature", self.root)
        self.runs = self.root / ".agent/runs"
        self.start()
        self.report()
        state = self.state()
        (primary / "separate").write_text("parallel change")
        commit(primary)
        self.assertEqual(self.call("integrate")["checks"], [])
        self.assertEqual(self.state(), state)
        self.call("complete")

    def test_ignored_byproducts_leave_a_check_eligible(self):
        self.change_command("from pathlib import Path; p = Path('__pycache__'); p.mkdir(exist_ok=True); "
                            "(p / 'result').write_text('ignored')")
        self.start()
        self.assertTrue((self.root / "__pycache__/result").is_file())
        self.assertEqual(self.counting_checks(), [True])

    def test_unignored_byproducts_stop_remaining_checks_until_pin_is_restored(self):
        self.change_command("from pathlib import Path; run, = Path('.agent/runs').glob('*/run.json'); "
                            "Path('visible').touch() if run.with_name('create-byproduct').exists() else None")
        self.add_check("z-later")
        self.create_run()
        marker = self.directory / "create-byproduct"
        marker.touch()
        capture = json.loads(self.call("integrate", expected=1).stdout)
        only, = capture["checks"]
        self.assertEqual(only["outcome"], "passed")
        self.assertFalse(only["eligible"])
        self.assertIn("Pinned candidate", capture["check_problem"])
        self.assertIn("visible", self.state()["checks"][0]["after"]["status"])
        self.assertIn("Pinned candidate", self.call("integrate", expected=2).stderr)
        self.assertIn("Pinned candidate", self.call("complete", expected=2).stderr)
        marker.unlink()
        (self.root / "visible").unlink()
        self.assertEqual([check["check_id"] for check in self.call("integrate")["checks"]], ["unit", "z-later"])

    def test_integration_adopts_committed_configuration_and_shows_the_change(self):
        self.start()
        self.report()
        started = self.state()
        config = json.loads(self.config_path.read_bytes())
        config["checks"][0]["timeout_seconds"] = 7
        config["checks"].append({"id": "extra", "argv": [sys.executable, "-c", "print('extra')"]})
        self.config_path.write_text(json.dumps(config))
        self.assertIn("Pinned candidate", self.call("complete", expected=2).stderr)
        commit(self.root)
        self.assertIn("Pinned candidate", self.call("integrate", expected=2).stderr)
        self.call("repair")
        adopted = self.call("integrate")
        self.assertEqual({check["check_id"] for check in adopted["checks"]}, {"unit", "extra"})
        extra, unit = adopted["configuration_changes"]
        self.assertTrue(extra.startswith("check extra: none -> {"))
        self.assertIn('"timeout_seconds": 300', unit.partition(" -> ")[0])
        self.assertIn('"timeout_seconds": 7', unit.partition(" -> ")[2])
        self.assertEqual(self.state()["config"], config)
        self.assertNotEqual(self.state()["accepted_input_fingerprint"], started["accepted_input_fingerprint"])
        self.assertIn(unit, (self.directory / "handoff.md").read_text())
        self.fixture_executable("claude")
        reviewed = json.loads(self.dispatch(expected=0, env=self.worker_env()).stdout)
        self.assertIn(unit, (Path(reviewed["capture_directory"]) / "prompt.md").read_text())
        self.assertEqual(self.call("complete")["configuration_changes"], [extra, unit])

    def test_a_guide_can_leave_the_configuration_and_stay_in_the_project(self):
        self.create_run()
        self.config_path.write_text(json.dumps(self.config | {"documents": ["code.py"]}))
        commit(self.root)
        change, = self.call("integrate")["configuration_changes"]
        self.assertEqual(change, 'documents: ["requirements.md"] -> ["code.py"]')

    def test_an_amendment_does_not_take_in_a_configuration_change_made_after_integration(self):
        self.start()
        self.config_path.write_text(json.dumps(self.config | {"checks": [
            {"id": "replacement", "argv": [sys.executable, "-c", "pass"]}]}))
        commit(self.root)
        amend = ("amend", str(self.assignment), "--approval", "Yes.")
        self.assertIn("configuration changed after integration", self.call(*amend, expected=2).stderr)
        self.assertEqual(self.call("repair")["repairs"]["used"], 1)
        self.call(*amend)
        self.assertEqual(self.call("integrate")["outstanding_checks"], [])

    def test_integration_reruns_with_a_check_removed_and_accepts_formatting(self):
        self.add_check()
        self.create_run()
        raw = self.config_path.read_bytes()
        self.config_path.write_bytes(raw + b"\n")
        commit(self.root)
        self.assertEqual(self.call("integrate")["configuration_changes"], [])
        self.call("repair")
        self.config_path.write_text(json.dumps(self.config))
        commit(self.root)
        removed, = self.call("integrate")["configuration_changes"]
        self.assertTrue(removed.endswith(" -> none"))
        self.assertEqual(self.call("resume")["outstanding_checks"], [])

    def test_timeout_and_unavailable_command_never_pass(self):
        child = "import time; time.sleep(30)"
        self.change_command("import subprocess, sys, time; "
                            f"print(subprocess.Popen([sys.executable, '-c', {child!r}]).pid, flush=True); time.sleep(30)",
                            timeout=1)
        self.add_check("missing", [str(self.area / "missing-command")])
        self.create_run()
        checks = json.loads(self.call("integrate", expected=1).stdout)["checks"]
        self.assertEqual({check["check_id"]: check["outcome"] for check in checks},
                         {"missing": "unavailable", "unit": "timeout"})
        self.assertTrue(all(not check["eligible"] for check in checks))
        self.assertEqual(self.call("resume")["outstanding_checks"], ["missing", "unit"])
        unit = next(check for check in self.state()["checks"] if check["check_id"] == "unit")
        self.assertRegex((self.directory / unit["output_paths"][0]).read_text(), r"^\d+$")  # The child had started.
        self.assertEqual(self.group_members(self.process_group(unit)), [])

    def test_real_interruption_is_inspectable_and_deliberate_retry_preserves_pass(self):
        self.change_command("from pathlib import Path; import time; "
                            "run, = Path('.agent/runs').glob('*/run.json'); side = run.with_name('side-effect'); "
                            "exists = side.exists(); side.write_text('twice' if exists else 'once'); "
                            "time.sleep(0 if exists else 30)", timeout=45)
        self.add_check("first")
        self.create_run()
        worker = subprocess.Popen([sys.executable, str(self.framework / "neumann-factory"), "--project",
                                   str(self.root), "integrate"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        child = None
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                checks = self.state()["checks"]
                side = self.directory / "side-effect"
                if len(checks) == 2 and side.exists() and side.read_text():
                    child = self.process_group(checks[-1])
                    break
                time.sleep(0.02)
            self.assertIsNotNone(child)
            os.utime(self.root / "code.py")     # Git would refresh its index for this.
            untracked = self.root / "untracked"
            untracked.touch()
            files = self.saved_files()
            busy = self.call("resume")
            self.assertEqual(self.saved_files(), files)
            untracked.unlink()
            self.assertEqual(busy["checkout"]["status"], "?? untracked\n")
            self.assertIn("Another command is running in this checkout.", busy["constraints"])
            self.assertEqual((busy["phase"], busy["unfinished_checks"][0]["running"]), ("verifying", True))
            self.assertEqual(busy["required_checks"]["first"]["outcome"], "passed")
            for told in (json.dumps(busy), (self.directory / "handoff.md").read_text()):
                self.assertIn(f"Check unit ({checks[-1]['id']}) has no saved result", told)
                self.assertNotIn("interrupted", told)
            worker.kill()
            worker.communicate(timeout=3)
            before = self.state()
            result = self.call("resume")
            self.assertEqual(result["unfinished_checks"][0]["pid"], child)
            running = f"still runs as process group {child}"
            self.assertTrue(any(running in item for item in result["constraints"]))
            self.assertEqual(self.state(), before)
            for command in ("repair", "complete", "integrate", "dispatch", "cancel"):
                self.assertIn(f"still running as process group {child}", self.call(command, expected=2).stderr)
            self.assertEqual(self.state(), before)
            os.killpg(child, signal.SIGKILL)
            child = None
            deadline = time.monotonic() + 5
            while self.call("resume")["unfinished_checks"][0]["running"]:
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.02)
            implementation = self.root / "code.py"
            original = implementation.read_bytes()
            implementation.write_text("# Changed after interruption")
            self.assertIn("Pinned candidate", self.call("integrate", expected=2).stderr)
            self.assertEqual(self.state()["checks"][1]["outcome"], "interrupted")
            implementation.write_bytes(original)
            self.assertEqual((self.directory / "side-effect").read_text(), "once")
            retry = self.call("integrate")
            self.assertEqual([check["check_id"] for check in retry["checks"]], ["unit"])
            state = self.state()
            self.assertEqual(state["candidate"], before["candidate"])
            self.assertEqual(state["checks"][0], before["checks"][0])
            self.assertEqual(state["checks"][1]["outcome"], "interrupted")
            self.assertEqual((self.directory / "side-effect").read_text(), "twice")
        finally:
            if child:
                try:
                    os.killpg(child, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if worker.poll() is None:
                worker.kill()
            worker.communicate()

    def test_a_child_that_outlives_its_check_still_blocks_delivery(self):
        # subprocess.run closes the inherited lock, so only the process group shows that the child is alive.
        self.change_command("import subprocess, sys; subprocess.run([sys.executable, '-c', 'import time; time.sleep(30)'])",
                            timeout=45)
        self.create_run()
        with subprocess.Popen([sys.executable, str(self.framework / "neumann-factory"), "--project", str(self.root),
                               "integrate"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as worker:
            deadline = time.monotonic() + 8
            leader = None
            while not leader or len(self.group_members(leader)) < 2:
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.02)
                leader = next(map(self.process_group, self.state()["checks"]), None)
            worker.kill()
            worker.wait()
        try:
            os.kill(leader, signal.SIGKILL)
            while leader in self.group_members(leader):
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.02)
            self.assertTrue(self.call("resume")["unfinished_checks"][0]["running"])
            self.assertIn(f"still running as process group {leader}", self.call("repair", expected=2).stderr)
        finally:
            os.killpg(leader, signal.SIGKILL)
        while self.call("resume")["unfinished_checks"][0]["running"]:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.02)
        self.assertEqual(self.call("repair")["phase"], "building")
        self.assertEqual(self.state()["checks"][0]["outcome"], "interrupted")

    def test_a_check_that_closes_its_lock_still_blocks_delivery(self):
        marker = self.area / "started"
        self.change_command(f"import os, time; os.closerange(3, 256); open({str(marker)!r}, 'x'); time.sleep(30)", timeout=45)
        self.create_run()
        with subprocess.Popen([sys.executable, str(self.framework / "neumann-factory"), "--project", str(self.root),
                               "integrate"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as worker:
            deadline = time.monotonic() + 8
            while not marker.exists():
                self.assertLess(time.monotonic(), deadline)
            worker.kill()
            worker.wait()
        check, = self.state()["checks"]
        leader = self.process_group(check)
        try:
            unfinished, = self.call("resume")["unfinished_checks"]
            self.assertEqual((unfinished["running"], unfinished["pid"]), (True, leader))
            for command in ("integrate", "repair", "cancel"):
                self.assertIn(f"still running as process group {leader}", self.call(command, expected=2).stderr)
            # The start time only shows that a process is other work. Without it, the check counts as running.
            tools = self.area / "tools"
            tools.mkdir()
            (tools / "git").symlink_to(shutil.which("git"))
            for installed in (False, True):
                with self.subTest(denied=installed), patch.dict(os.environ, {"PATH": str(tools)}):
                    if installed:
                        (tools / "ps").touch(mode=0o600)
                    unfinished, = self.call("resume")["unfinished_checks"]
                    self.assertEqual((unfinished["running"], unfinished["pid"]), (True, leader))
                    self.assertIn(f"still running as process group {leader}", self.call("repair", expected=2).stderr)
            # The same ID can later belong to other work, which started at another time.
            os.utime(self.directory / "checks" / check["id"] / "running.lock", (0, 0))
            self.assertFalse(self.call("resume")["unfinished_checks"][0]["running"])
        finally:
            os.killpg(leader, signal.SIGKILL)

    def test_looking_for_the_holder_of_a_check_never_gets_in_its_way(self):
        self.create_run()
        run = Run.read(self.root.resolve(), self.run_id)
        progress, seen = run.progress, []

        def save(event, _reason):
            seen.append((event, [check["running"] for check in run.captured.unfinished]))

        result = run.evidence.run_check("unit", progress, read_candidate(self.root), save, lambda _checkout: None)
        self.assertEqual(result["outcome"], "passed")
        # A record never names a running check whose lock is still free to take.
        self.assertEqual(seen, [("check-running", [True]), ("check-finished", [])])
        lock = self.directory / "checks" / result["id"] / "running.lock"
        os.utime(lock, (0, 0))      # The check's process ID can be in use again.
        with lock.open() as other:
            fcntl.flock(other, fcntl.LOCK_SH | fcntl.LOCK_NB)      # Another command looks at the same time.
            self.assertFalse(is_held(lock))

    def test_a_touched_file_changes_neither_the_candidate_nor_the_index(self):
        git(self.root, "update-index", "--refresh")
        (self.root / "requirements.md").write_text("R1: changed.\n")
        candidate = read_candidate(self.root)
        os.utime(self.root / "code.py", (0, 0))
        files = self.saved_files()
        self.assertEqual(read_candidate(self.root), candidate)
        self.assertEqual(self.saved_files(), files)

    def saved_files(self):
        return {path: (path.stat().st_mtime_ns, path.read_bytes()) for path in self.root.rglob("*") if path.is_file()}

    def process_group(self, check):
        lock = self.directory / "checks" / check["id"] / "running.lock"
        return int(lock.read_text() or 0) if lock.exists() else None

    @staticmethod
    def group_members(group):
        listed = subprocess.check_output(["ps", "-A", "-o", "pid=,pgid="], text=True)
        return [int(pid) for pid, members in map(str.split, listed.splitlines()) if int(members) == group]

    def test_cancel_accounts_for_interrupted_checks_and_preserves_evidence(self):
        self.start()
        state = self.state()
        check, = state["checks"]
        check.update(outcome="running", exit_status=None, finished_at=None, outputs=[])
        record = self.directory / "run.json"
        record.write_text(run_record(state))
        self.assertEqual(self.call("resume")["unfinished_check_ids"], [check["id"]])
        self.assertEqual(self.state(), state)
        cancelled = self.call("cancel", "Confirmed worker stopped")
        self.assertEqual(cancelled["phase"], "cancelled")
        after = self.state()
        self.assertEqual(after["candidate"], state["candidate"])
        self.assertEqual(after["checks"][0]["outcome"], "interrupted")
        self.assertEqual(len(after["checks"][0]["outputs"]), 2)
        self.assertEqual(self.counting_checks(), [False])
        self.assertIn("Confirmed worker stopped", after["history"][-1]["reason"])
        self.assertEqual(cancelled["unfinished_check_ids"], [])
        self.assertIn("No active run", self.call("resume", expected=2).stderr)
        self.create_run()
