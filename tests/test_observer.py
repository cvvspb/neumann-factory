"""The Observer module, exercised through its interface with a stand-in CLI and saved runs."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from factory_case import FactoryCase, commit, git, make_repo
from neumann_factory import observer
from neumann_factory.common import Refused
from neumann_factory.run import Run
from run_records import seal, sha256, write_run
from stand_in_agents import StandInAgents

TIMEOUT = {"id": None, "title": "Unit check runs out of time", "what_happened": "The unit check stopped at 300 s.",
           "suggestion": "Split the unit check.", "check": "The next run finishes the unit check."}


class ObserverCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        area = Path(folder.name).resolve()
        self.cli = StandInAgents(area / "bin")
        self.project, self.factory = area / "project", area / "factory"
        for root in (self.project, self.factory):
            make_repo(root)
        (self.factory / "roles").mkdir()
        (self.factory / "roles/observer.md").write_text("Judge how the run went.\n")
        (self.project / "code").write_text("code\n")
        commit(self.project)
        self.old = self.advance_factory()
        for item in (self.cli.installed(), patch.dict(os.environ, HOME=str(area)),
                     patch.object(observer, "FACTORY_ROOT", self.factory)):
            item.start()
            self.addCleanup(item.stop)
        observer.switch(self.project, True)
        self.storage = self.project / ".git/neumann-factory/.agent/observer"

    def advance_factory(self):
        git(self.factory, "add", ".")
        git(self.factory, "commit", "-q", "--allow-empty", "-m", "Factory change")
        return git(self.factory, "rev-parse", "HEAD")

    def make_run(self, run_id, *, factory=None, phase="complete", **record):
        """Save a finished run that used one Factory revision and return it."""
        directory = self.project / ".agent/runs" / run_id
        path = write_run(directory, project=self.project, base=factory or self.old, phase=phase,
                         candidate=git(self.project, "rev-parse", "HEAD"),
                         config={"project_id": "fixture", "checks": [{"id": "unit", "argv": ["true"]}]}, **record)
        return directory, path

    def prepare(self, run_id, outcome="landed", commit=None, **options):
        self.make_run(run_id, **options)
        return observer.prepare(Run.read(self.project, run_id), outcome, commit)

    def answer(self, *issues, note="It went well.", held=()):
        text = json.dumps({"note": note, "issues": issues, "fixes_that_held": held})
        self.reply(text)

    def reply(self, text, **options):
        event = {"type": "item.completed", "item": {"type": "agent_message", "text": text}}
        self.cli.answer(json.dumps(event) + "\n", **options)

    def review(self, run_id, *issues, held=(), **options):
        self.prepare(run_id, **options)
        self.answer(*issues, held=held)
        return observer.review(self.project, run_id)

    def shown_issues(self):
        """Return the issues that the latest question listed."""
        question = self.cli.call()["prompt"]
        return json.JSONDecoder().raw_decode(question.split("# Issues so far\n\n")[1])[0]


class BriefTests(ObserverCase):
    def test_the_brief_tells_the_run_from_its_records(self):
        directory, path = self.make_run("run", agreement="Deliver the export.\n")
        record = json.loads(path.read_text())
        state, evidence = record["run"], record["evidence"]

        def write(name, text):
            file = directory / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text)
            return {"path": name, "sha256": sha256(file)}

        state["run_repairs"] = 2
        state["assignments"].append({"id": 2, "attempt": 1, **write("assignments/002.md", "Fix the header row.\n")})
        state["history"] = [
            {"at": "2026-12-22T01:02:03.456+00:00", "event": "repair", "reason": "Started new assignment 2 in building."},
            {"at": "2026-12-22T02:00:00+00:00", "event": "cancel", "reason": "Cancelled the run. No longer needed."}]
        output = write("checks/slow/stdout", "start" + "x" * 5000 + "stuck in test_export")
        evidence["checks"].insert(0, {**evidence["checks"][0], "id": "slow", "outcome": "timeout", "exit_status": -9,
                                      "timeout_seconds": 300, "output_paths": [output["path"], "checks/slow/stderr"],
                                      "outputs": [output]})
        report = record["sessions"]["invocations"][0]["settlement"]["report"]
        report.update(write(report["path"], '{"verdict": "pass", "omissions": [], "findings": "' + "y" * 20_000 + ' the end"}'))
        path.write_text(seal(record))
        self.assertEqual(observer.prepare(Run.read(self.project, "run"), "cancelled"), "run")
        brief = (self.storage / "reviews/run/brief.md").read_text()
        for text in ("Outcome: cancelled\n", f"Factory: {self.old}\n", "Repairs used: 2 of 10", "Deliver the export.",
                     "## Revised assignment 2\n\nFix the header row.",
                     "2026-12-22T01:02:03 repair: Started new assignment 2 in building.", "No longer needed.",
                     "## Check unit: timeout, limit 300 s", "last 4000 of 5025 characters", "stuck in test_export",
                     "stderr is unavailable", "characters cut here]", "the end"):
            with self.subTest(text=text):
                self.assertIn(text, brief)
        self.assertNotIn("start", brief.split("## Check unit")[1])
        self.assertEqual(brief.count("## Check "), 1)
        self.assertLess(len(brief), 20_000)

    def test_the_brief_outlives_the_worktree_and_the_question_holds_all_of_it(self):
        linked = self.project.parent / "linked"
        git(self.project, "worktree", "add", "-q", linked)
        directory = linked / ".agent/runs/run"
        write_run(directory, project=linked, base=self.old, candidate=git(linked, "rev-parse", "HEAD"),
                  config={"project_id": "fixture", "checks": [{"id": "unit", "argv": ["true"]}]})
        observer.prepare(Run.read(linked, "run"), "landed", "abc123")
        git(self.project, "worktree", "remove", "--force", linked)
        self.answer()
        printed = observer.review(self.project, "run")
        self.assertIn("Observer on run run: It went well.\nNo issue to raise.", printed)
        brief = (self.storage / "reviews/run/brief.md").read_text()
        self.assertIn("Outcome: landed as abc123\n", brief)
        question = self.cli.call()["prompt"]
        self.assertTrue(question.startswith("Judge how the run went."))
        self.assertTrue(question.endswith(brief))
        self.assertIn('"fixes_that_held"', question)

    def test_nothing_is_saved_or_sent_while_the_observer_is_off(self):
        self.prepare("before")
        observer.switch(self.project, False)
        self.assertIsNone(self.prepare("run"))
        self.assertFalse((self.storage / "reviews/run").exists())
        with self.assertRaisesRegex(Refused, "off in this project"):
            observer.review(self.project, "before")
        self.assertIsNone(self.cli.call())


class ReviewTests(ObserverCase):
    def test_a_problem_that_returns_joins_its_issue(self):
        printed = self.review("run-1", TIMEOUT)
        self.assertIn("New issue OBS-1 (1 run): Unit check runs out of time\n"
                      "  What happened: The unit check stopped at 300 s.\n  Suggestion: Split the unit check.", printed)
        better = {"id": "OBS-1", "what_happened": "It stopped again.", "suggestion": "Run the modules in parallel."}
        printed = self.review("run-2", better)
        self.assertIn("Happened again: OBS-1 (2 runs): Unit check runs out of time", printed)
        self.assertIn("Suggestion: Run the modules in parallel.", printed)
        shown, = self.shown_issues()
        self.assertEqual((shown["state"], shown["suggestion"], len(shown["occurrences"])),
                         ("open", "Split the unit check.", 1))
        # Reviewing the run again counts it once. A review that finds nothing withdraws what it said before.
        self.answer(better)
        self.assertIn("OBS-1 (2 runs)", observer.review(self.project, "run-2"))
        self.answer()
        observer.review(self.project, "run-2")
        full = observer.issues(self.project, "OBS-1")
        self.assertIn("Suggestion: Split the unit check.", full)
        self.assertNotIn("run-2", full)
        observer.review(self.project, "run-1")
        self.assertEqual(observer.issues(self.project), "No open issues.")
        self.assertIn("OBS-2", self.review("run-3", TIMEOUT))

    def test_a_repeated_review_withdraws_its_wording_from_later_runs(self):
        self.review("run-a", {**TIMEOUT, "title": "First title"})
        self.review("run-b", {"id": "OBS-1", "title": "Second title", "suggestion": "Only B", "check": "B check"})
        self.assertIn("Suggestion: Only B", self.review("run-c", {"id": "OBS-1", "what_happened": "It stopped again."}))
        self.answer()
        observer.review(self.project, "run-b")
        self.assertIn("OBS-1 (open): First title\nSuggestion: Split the unit check.\n"
                      "Shown to help by: The next run finishes the unit check.", observer.issues(self.project, "OBS-1"))
        observer.review(self.project, "run-a")
        full = observer.issues(self.project, "OBS-1")
        self.assertIn("OBS-1 (open): missing from the answer\nSuggestion: missing from the answer", full)
        self.assertIn("Run run-c: It stopped again.", full)

    def test_naming_a_listed_issue_is_enough_to_count_the_run(self):
        self.review("run-1", TIMEOUT)
        printed = self.review("run-2", {"id": "OBS-1"})
        self.assertIn("Happened again: OBS-1 (2 runs): Unit check runs out of time\n"
                      "  What happened: missing from the answer\n  Suggestion: Split the unit check.", printed)

    def test_an_unknown_id_on_its_own_becomes_a_new_issue(self):
        printed = self.review("run", {"id": "OBS-404"})
        self.assertIn("New issue OBS-1 (1 run): missing from the answer", printed)
        self.assertIn("called it OBS-404, which is not on the list", printed)
        self.assertIn("New issue OBS-2", observer.review(self.project, "run"))
        self.assertIn("OBS-2 (open, 1 run): missing from the answer", observer.issues(self.project))

    def test_the_usable_parts_of_an_answer_count(self):
        long = "word " * 2000
        printed = self.review("run", {"id": "OBS-9", "title": "Partial", "what_happened": long}, "nonsense", {"id": None},
                              held=[{"id": "OBS-9", "evidence": "none"}])
        for text in ("New issue OBS-1", "Suggestion: missing from the answer", "called it OBS-9, which is not on the list",
                     long.strip(), 'without content: "nonsense"', 'without content: {"id": null}',
                     "a fix that this run cannot confirm"):
            with self.subTest(text=text[:40]):
                self.assertIn(text, printed)
        self.assertIn("Shown to help by: missing from the answer", observer.issues(self.project, "OBS-1"))
        self.prepare("fenced")
        self.reply("Here it is:\n```json\n" + json.dumps({"issues": [{**TIMEOUT, "id": "OBS-1"}] * 2}) + "\n```")
        printed = observer.review(self.project, "fenced")
        self.assertIn("Happened again: OBS-1 (2 runs)", printed)
        self.assertIn("names OBS-1 more than once", printed)

    def test_an_unreadable_answer_changes_no_issue_and_is_shown(self):
        self.review("run-1", TIMEOUT)
        before = (self.storage / "issues.json").read_bytes()
        for text in ("All went well.", "[]", '[{"issues": []}]', '```json\n[{"issues": []}]\n```', '{"note": "fine"}',
                     '{"issues": "none"}'):
            with self.subTest(text=text):
                self.reply(text)
                with self.assertRaises(Refused) as refused:
                    observer.review(self.project, "run-1")
                self.assertTrue(str(refused.exception).endswith(text))
                self.assertEqual((self.storage / "reviews/run-1/answer.txt").read_text(), text)
        self.assertEqual((self.storage / "issues.json").read_bytes(), before)

    def test_a_review_that_gets_no_answer_says_why_and_can_be_repeated(self):
        with self.assertRaisesRegex(Refused, "No brief is saved for run unknown"):
            observer.review(self.project, "unknown")
        self.prepare("run")
        self.cli.answer("usage limit reached", status=1)
        with self.assertRaisesRegex(Refused, "exit status 1. usage limit reached"):
            observer.review(self.project, "run")
        self.cli.answer(delay=5)
        with patch.object(observer, "TIME_LIMIT", 0.5), self.assertRaisesRegex(Refused, "no answer within 0.5 seconds"):
            observer.review(self.project, "run")
        self.answer(TIMEOUT)
        self.assertIn("New issue OBS-1", observer.review(self.project, "run"))

    def test_the_project_chooses_the_observer(self):
        (self.project / ".agent").mkdir(exist_ok=True)
        (self.project / ".agent/project.json").write_text(json.dumps({
            "project_id": "fixture", "framework_ref": "0" * 40, "documents": ["gone.md"], "checks": [{"id": "unit", "argv": ["true"]}],
            "roles": {"observer": {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "low"}}}))
        self.prepare("run")
        self.cli.answer(json.dumps({"result": json.dumps({"note": "Fine.", "issues": []})}))
        self.assertIn("Fine.", observer.review(self.project, "run"))
        self.assertEqual(self.cli.call()["argv"][:5], ["claude", "--model", "claude-opus-5-5", "--effort", "low"])

    def test_two_reviews_at_once_both_keep_their_results(self):
        for run_id in ("run-1", "run-2"):
            self.prepare(run_id)
        event = {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps({"issues": [TIMEOUT]})}}
        self.cli.answer(json.dumps(event) + "\n", delay=0.5)
        with ThreadPoolExecutor(2) as pool:
            printed = "".join(pool.map(lambda run_id: observer.review(self.project, run_id), ("run-1", "run-2")))
        for issue in ("OBS-1", "OBS-2"):
            self.assertIn("New issue " + issue, printed)
            self.assertIn(issue, observer.issues(self.project))


class DecisionTests(ObserverCase):
    def test_a_decision_keeps_the_users_words_and_the_approved_wording(self):
        self.review("run-1", TIMEOUT)
        for decision in ("approved", "dismissed"):
            with self.subTest(decision=decision), self.assertRaisesRegex(Refused, "Quote the user's words"):
                observer.decide(self.project, "OBS-1", decision, "  ")
        with self.assertRaisesRegex(Refused, "No issue OBS-7"):
            observer.decide(self.project, "OBS-7", "approved", "Go on OBS-7")
        self.assertEqual(observer.decide(self.project, "OBS-1", "approved", "Go on OBS-1"), "OBS-1 is approved.")
        again = {**TIMEOUT, "id": "OBS-1", "suggestion": "Raise the limit."}
        self.assertIn("Happened again: OBS-1 (2 runs)", self.review("run-2", again))
        full = observer.issues(self.project, "OBS-1")
        self.assertIn("OBS-1 (approved): Unit check runs out of time\nSuggestion: Split the unit check.", full)
        self.assertIn("approved: Go on OBS-1", full)
        # Forgetting the run that raised the issue keeps what the user approved.
        self.answer({**again, "title": "Another title"})
        observer.review(self.project, "run-2")
        for run_id in ("run-1", "run-2"):
            self.answer()
            observer.review(self.project, run_id)
            self.assertIn("OBS-1 (approved): Unit check runs out of time\nSuggestion: Split the unit check.",
                          observer.issues(self.project, "OBS-1"))

    def test_a_dismissed_issue_collects_runs_without_being_raised(self):
        self.review("run-1", TIMEOUT)
        observer.decide(self.project, "OBS-1", "dismissed", "Not worth it")
        self.assertIn("No issue to raise.", self.review("run-2", {**TIMEOUT, "id": "OBS-1"}))
        shown, = self.shown_issues()
        self.assertEqual((shown["state"], shown["decisions"]),
                         ("dismissed", [{"decision": "dismissed", "words": "Not worth it"}]))
        self.assertNotIn("occurrences", shown)
        self.assertEqual(observer.issues(self.project), "No open issues.\nClosed: OBS-1 (dismissed)")
        self.assertIn("Run run-2: The unit check stopped at 300 s.", observer.issues(self.project, "OBS-1"))

    def test_a_fix_counts_until_the_problem_returns_despite_it(self):
        self.review("run-1", TIMEOUT)
        observer.decide(self.project, "OBS-1", "approved", "Go on OBS-1")
        with self.assertRaisesRegex(Refused, "Name the commit"):
            observer.decide(self.project, "OBS-1", "fixed")
        git(self.factory, "switch", "-qc", "feature")
        unlanded = self.advance_factory()
        with self.assertRaisesRegex(Refused, "main does not contain"):
            observer.decide(self.project, "OBS-1", "fixed", commit=unlanded)
        git(self.factory, "switch", "-q", "main")
        fix = self.advance_factory()
        observer.decide(self.project, "OBS-1", "fixed", commit=fix[:12])
        again = {**TIMEOUT, "id": "OBS-1", "suggestion": "Drop the slow tests."}
        held = [{"id": "OBS-1", "evidence": "The unit check took 90 s."}]
        # A run on a Factory without the fix proves nothing about it.
        printed = self.review("run-2", again)
        self.assertIn("No issue to raise.", printed)
        self.assertEqual(self.shown_issues()[0]["fix"], {"commit": fix, "in_the_factory_of_this_run": False})
        self.assertIn("cannot confirm", self.review("run-3", held=held))
        self.assertIn("OBS-1 (fixed)", observer.issues(self.project, "OBS-1"))
        newer = self.advance_factory()
        self.assertIn("The fix for OBS-1 held: The unit check took 90 s.", self.review("run-4", held=held, factory=newer))
        self.assertIn("Reopened OBS-1 (3 runs)", self.review("run-5", again, factory=fix))
        full = observer.issues(self.project, "OBS-1")
        for text in ("OBS-1 (open)", "Suggestion: Drop the slow tests.", "Run run-5, with the fix in place",
                     "approved: Go on OBS-1", f"fixed in {fix}", "The fix held in run run-4"):
            with self.subTest(text=text):
                self.assertIn(text, full)
        self.answer()
        observer.review(self.project, "run-5")
        self.assertIn("OBS-1 (fixed)", observer.issues(self.project, "OBS-1"))


class CommandTests(FactoryCase):
    def setUp(self):
        super().setUp()
        self.cli = StandInAgents(self.area / "bin")
        installed = self.cli.installed()
        installed.start()
        self.addCleanup(installed.stop)

    def observer(self, *args, expected=0):
        process = subprocess.run([sys.executable, str(self.framework / "neumann-factory"), "--project", str(self.root),
                                  "observer", *args], capture_output=True, text=True)
        self.assertEqual(process.returncode, expected, process.stderr)
        return process.stdout if expected == 0 else process.stderr

    def cancel(self):
        """Cancel a new run and return its ID, the phase it reports and what else is shown."""
        self.create_run()
        process = subprocess.run([sys.executable, str(self.framework / "neumann-factory"), "--project", str(self.root),
                                  "cancel", "Not needed."], capture_output=True, text=True)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(json.loads(process.stdout)["phase"], "cancelled")
        self.assertEqual(self.state()["phase"], "cancelled")
        return process.stderr

    def test_a_cancelled_run_is_reviewed_and_its_issue_decided(self):
        self.assertEqual(self.cancel(), "")
        self.assertIn("on in this project", self.observer("on"))
        text = json.dumps({"note": "It was cancelled.", "issues": [TIMEOUT]})
        self.cli.answer(json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": text}}))
        self.assertIn("New issue OBS-1", self.cancel())
        question = self.cli.call()["prompt"]
        self.assertIn("Outcome: cancelled", question)
        self.assertIn("Not needed.", question)
        self.assertIn("New issue OBS-2", self.observer("review", self.run_id))
        self.assertIn("OBS-2 (open, 1 run): Unit check runs out of time", self.observer("issues"))
        self.assertIn("Quote the user's words", self.observer("decide", "OBS-2", "approved", expected=2))
        self.assertEqual(self.observer("decide", "OBS-2", "approved", "--words", "Go on it"), "OBS-2 is approved.\n")
        fix = git(self.framework, "rev-parse", "HEAD")
        self.observer("decide", "OBS-2", "fixed", "--commit", fix)
        self.assertIn(f"fixed in {fix}", self.observer("issues", "OBS-2"))
        self.observer("off")
        self.assertEqual(self.cancel(), "")

    def test_a_failed_review_leaves_the_cancellation_intact(self):
        self.observer("on")
        self.cli.answer("usage limit reached", status=1)
        self.assertIn("No Observer review: The agent ended with exit status 1. usage limit reached", self.cancel())


if __name__ == "__main__":
    unittest.main()
