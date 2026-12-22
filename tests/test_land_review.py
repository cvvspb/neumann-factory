"""The Observer reviews that follow a landing."""
import json
import os
import subprocess
import sys
import unittest

from landing_case import LandingFixture
from stand_in_agents import StandInAgents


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

    def test_a_failed_review_leaves_the_landing_and_its_cleanup_intact(self):
        self.agents.answer("usage limit reached", status=1)
        attempt = self.prepare()
        landed = self.prepared(attempt)["candidate"]["head"]
        result = subprocess.run([sys.executable, self.script, "land", attempt, "--candidate", landed], cwd=self.area,
                                env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No Observer review of run run: The agent ended with exit status 1. usage limit reached", result.stderr)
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


if __name__ == "__main__":
    unittest.main()
