"""A worker turn's own folder, without a run around it."""
import json
from pathlib import Path
import tempfile
import unittest
from uuid import UUID

from neumann_factory.capture import Capture, find_turn_problem
from neumann_factory.common import Refused
from stand_in_agents import StandInAgents

SESSION = str(UUID(int=1))
OUTPUT = "".join(json.dumps(event) + "\n" for event in ({"type": "thread.started", "thread_id": SESSION},
                                                        {"type": "turn.completed"}))


class CaptureTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.area = Path(folder.name).resolve()
        self.run_folder, self.project = self.area / "run", self.area / "project"
        self.run_folder.mkdir()
        self.project.mkdir()
        self.cli = StandInAgents(self.area / "bin")
        installed = self.cli.installed()
        installed.start()
        self.addCleanup(installed.stop)

    def reserve(self, number):
        identity = {"project_root": str(self.project), "run_id": "fixture", "assignment_id": 1, "attempt": 1}
        return {"id": str(UUID(int=number)), "role": "verifier", "context": {"identity": identity}, "resume_session": None,
                "requested": {"runtime": "codex", "model": "gpt-fixture", "effort": "high"}}

    def test_a_turn_needs_only_its_folder_its_settings_and_its_locks(self):
        self.cli.answer(OUTPUT)
        reservation = self.reserve(2)
        turn = Capture(self.run_folder, reservation)
        reservation["opening"] = turn.write_opening(b"Review it.", b"The diff.")
        with turn.hold() as lock:
            self.assertTrue(turn.still_runs())
            record = turn.run((lock,))
        self.assertFalse(turn.still_runs())
        call = self.cli.call()
        self.assertEqual((call["prompt"], call["cwd"]), ("Review it.", str(self.project)))
        self.assertEqual(call["env"]["NEUMANN_FACTORY_WORKER_RUN"], "fixture")
        self.assertEqual([path.name for path in self.run_folder.iterdir()], ["artifacts"])

        later = Capture(self.run_folder, reservation)
        saved, artifact = later.read_outcome()
        self.assertEqual((saved, artifact["path"]), (record, turn.record_path))
        self.assertIsNone(find_turn_problem(saved))
        self.assertIsNone(later.find_opening_problem(saved))
        self.assertEqual((later.describe(artifact)["stdout"], saved["session_id"]), (OUTPUT.encode(), SESSION))
        with self.assertRaisesRegex(Refused, "did not write its assigned report"):
            later.require_report(saved)
        with self.assertRaisesRegex(Refused, "No trustworthy terminal outcome"):
            Capture(self.run_folder, reservation | {"resume_session": SESSION}).read_outcome()

    def test_a_report_that_was_there_before_the_worker_is_not_its_report(self):
        reservation = self.reserve(3)
        turn = Capture(self.run_folder, reservation)
        reservation["opening"] = turn.write_opening(b"Review it.", b"The diff.")
        (turn.directory / "report.json").write_text("{}")
        with turn.hold() as lock:
            record = turn.run((lock,))
        self.assertIsNone(self.cli.call())
        self.assertIn("already exists", find_turn_problem(record))


if __name__ == "__main__":
    unittest.main()
