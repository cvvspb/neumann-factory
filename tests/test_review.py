"""Verifier dispatch, conversation reuse and report acceptance."""
import json
import os
from pathlib import Path
from unittest.mock import patch

from commands import write_command
from factory_case import commit, FactoryCase, git, registered_reports


class ReviewTests(FactoryCase):
    def test_review_dispatch_captures_git_changes_without_diff_helpers(self):
        self.create_run()
        base = git(self.root, "rev-parse", "HEAD")
        (self.root / ".gitattributes").write_text("code.py diff=fixture\n")
        source = self.root / "code.py"
        source.write_text("print('committed')\n")
        commit(self.root)
        head = git(self.root, "rev-parse", "HEAD")
        ignored = self.directory / "local-evidence.txt"
        ignored.write_text("Ignored evidence remains directly readable.\n")
        helper = write_command(self.area / "fixture-diff", f"#!/bin/sh\ntouch {self.area / 'diff-called'}\nexit 77\n")
        git(self.root, "config", "diff.external", str(helper))
        git(self.root, "config", "diff.fixture.textconv", str(helper))
        self.fixture_executable("claude")
        self.call("integrate")
        record = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        capture = Path(record["capture_directory"])
        diff = (capture / "review.diff").read_text()
        self.assertIn(f"Committed changes from {base} to pinned candidate {head}", diff)
        self.assertIn("+print('committed')", diff)
        self.assertNotIn(ignored.read_text(), diff)
        self.assertIn(f"Pinned candidate: {head}\n", (capture / "prompt.md").read_text())
        self.assertFalse((self.area / "diff-called").exists())

        source.write_text("print('drift after integration')\n")
        pinned = self.state()
        refused = self.dispatch(expected=2)
        self.assertIn("Pinned candidate HEAD or working-tree contents changed.", refused.stderr)
        self.assertEqual(self.state(), pinned)

    def test_a_review_does_not_count_if_the_checkout_or_its_inputs_changed_since_the_reservation(self):
        """Change them before the worker starts, during the sign-in check, and while it runs."""
        self.start()
        candidate, guide = git(self.root, "rev-parse", "HEAD"), self.root / "requirements.md"
        output = self.directory / self.state()["checks"][0]["outputs"][0]["path"]
        captured = output.read_bytes()
        edit, move = "Path('code.py').write_text('changed')", "subprocess.run(['git', 'commit', '--allow-empty', '-qm', 'x'])"
        for moment, settled_by, action, problem in (
            ("auth", "launcher", edit, "Pinned candidate"), ("auth", "launcher", move, "Pinned candidate"),
            ("-p", "launcher", edit, "Pinned candidate"), ("-p", "launcher", move, "Pinned candidate"),
            ("-p", "launcher", f"Path({str(guide)!r}).unlink()", "Pinned candidate"),
            ("-p", "launcher", f"Path({str(output)!r}).write_text('changed')", "Check output altered"),
            ("auth", "dispatch", edit, "Pinned candidate"), ("-p", "dispatch", move, "Pinned candidate"),
        ):
            with self.subTest(moment=moment, settled_by=settled_by, action=action):
                self.fixture_executable("claude", before=f"""
                    from pathlib import Path
                    import subprocess
                    import sys
                    if sys.argv[1] == {moment!r}:
                        {action}
                    """)
                before = self.state()
                late = {"FACTORY_HOLD_LOCK": "1"} if settled_by == "dispatch" else {}
                returned = json.loads(self.dispatch(env=self.worker_env(**late), expected=2).stdout)
                self.assertEqual((returned["recorded"], returned["exit_status"]), (not late, 0))
                if late:
                    self.release_checkout_lock()
                    # The checkout is still changed, so this command settles the return and then refuses a review.
                    self.assertIn(problem, self.dispatch(env=self.worker_env(), expected=2).stderr)
                after = self.state()
                self.assertEqual(after["checks"], before["checks"])
                self.assertEqual(registered_reports(after), registered_reports(before))
                invocation = after["invocations"][-1]
                self.assertEqual((invocation["id"], invocation["recovered"]), (returned["dispatch_id"], bool(late)))
                self.assertEqual(invocation["settlement"]["outcome"], "failed")
                self.assertIn(problem, invocation["settlement"]["return_problem"])
                self.assertEqual(invocation["settlement"]["report"], returned["report"])
                capture = Path(returned["capture_directory"])
                self.assertTrue((capture / "report.json").is_file() and (capture / "stdout.jsonl").stat().st_size)
                output.write_bytes(captured)
                git(self.root, "reset", "-q", "--hard", candidate)
                self.assertIsNone(self.counting_review())
                self.fixture_executable("claude")
                fresh = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
                self.assertFalse(fresh["resumed"])      # The earlier conversation saw another checkout.
                self.assertEqual(self.counting_review(), fresh["report_id"])
                self.assertTrue(json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)["resumed"])

    def test_review_diff_includes_work_committed_before_the_run(self):
        base = git(self.root, "rev-parse", "HEAD")
        git(self.root, "switch", "-qc", "feature")
        (self.root / "code.py").write_text("print('before the run')\n")
        commit(self.root)
        self.create_run()
        (self.root / "later.py").write_text("print('during the run')\n")
        commit(self.root)
        head = git(self.root, "rev-parse", "HEAD")
        self.call("integrate")
        self.fixture_executable("claude")
        record = json.loads(self.dispatch(expected=0, env=self.worker_env()).stdout)
        diff = (Path(record["capture_directory"]) / "review.diff").read_text()
        self.assertIn(f"Committed changes from {base} to pinned candidate {head}", diff)
        self.assertIn("+print('before the run')", diff)
        self.assertIn("+print('during the run')", diff)

    def test_claude_verifier_continues_after_repair_and_revised_assignment(self):
        self.start()
        self.fixture_executable("claude")
        first = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_VERDICT="fail"), expected=0).stdout)
        self.call("complete", expected=2)
        first_path = Path(first["capture_directory"])
        original = {path: path.read_bytes() for path in first_path.iterdir()}
        earlier_report = self.directory / registered_reports(self.state())[-1]["path"]
        self.call("repair")
        (self.root / "code.py").write_text("print('repaired')\n")
        commit(self.root)
        self.call("integrate")
        second = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_VERDICT="fail"), expected=0).stdout)
        self.assignment.write_text("Revised assignment under the original agreement.")
        self.call("repair", str(self.assignment))
        self.call("integrate")
        third = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.assertEqual({item["claude_session_id"] for item in (first, second, third)}, {first["claude_session_id"]})
        self.assertEqual(len({item["dispatch_id"] for item in (first, second, third)}), 3)
        self.assertEqual(len({item["capture_directory"] for item in (first, second, third)}), 3)
        self.assertEqual(len({item["report_id"] for item in (first, second, third)}), 3)
        # One conversation wrote all three reports, so only the invocation tells them apart.
        self.assertEqual([item["invocation_id"] for item in registered_reports(self.state())],
                         [item["dispatch_id"] for item in (first, second, third)])
        self.assertEqual((second["assignment_id"], second["attempt"]), (1, 2))
        self.assertEqual((third["assignment_id"], third["attempt"]), (2, 1))
        self.assertEqual({path: path.read_bytes() for path in original}, original)
        self.assertIn(str(earlier_report), (Path(second["capture_directory"]) / "prompt.md").read_text())
        self.assertEqual(self.call("complete")["verifier_report"], third["report_id"])

    def test_claude_verifier_interruption_and_unknown_outcome_do_not_resume(self):
        self.start()
        self.fixture_executable("claude")
        initial = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        interrupted = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_INTERRUPT="1"),
                                               expected=130, cwd=self.root).stdout)
        self.assertTrue(interrupted["interrupted"])
        self.assertEqual(interrupted["claude_session_id"], initial["claude_session_id"])
        fresh = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.assertNotEqual(fresh["claude_session_id"], initial["claude_session_id"])
        unknown = json.loads(self.dispatch(env=self.worker_env(FACTORY_HOLD_LOCK="1"), expected=2).stdout)
        self.assertFalse(unknown["recorded"])
        self.assertEqual(unknown["claude_session_id"], fresh["claude_session_id"])
        self.release_checkout_lock()
        self.assertIsNone(self.counting_review())
        self.assertEqual(self.call("complete")["verifier_report"], "verifier-" + unknown["dispatch_id"])

    def test_claude_verifier_isolates_conversations_by_run_checkout_and_role(self):
        selection = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
        self.project_roles({"builder": selection})
        self.create_run()
        self.fixture_executable("claude")
        builder = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.call("integrate")
        first = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.call("cancel")
        self.start()
        replacement = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)

        other = self.area / "other"
        git(self.root, "clone", "--local", str(self.root), str(other))
        self.call(*self.start_args(), root=other)
        self.call("integrate", root=other)
        with patch.dict(os.environ, self.worker_env()):
            separate = self.call("dispatch", root=other)
        identities = {item["claude_session_id"] for item in (builder, first, replacement, separate)}
        self.assertEqual(len(identities), 4)

    def test_claude_uses_saved_arguments_and_shows_what_it_observed(self):
        self.start()
        self.fixture_executable("claude")
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"], "FACTORY_FIXTURE_EXIT": "0",
               "FACTORY_EXPECTED_MODEL": "claude-opus-5-5", "FACTORY_EXPECTED_EFFORT": "high"}
        launch = ("--role", "verifier")
        with patch.dict(os.environ, env):
            with patch.dict(os.environ, {"FACTORY_RESPONSE_MODEL": "claude-sonnet-5", "FACTORY_OBSERVED_EFFORT": "low"}):
                first = json.loads(self.dispatch(*launch, expected=0).stdout)
            self.assertEqual(first["exit_status"], 0)
            self.assertEqual(first["observed"], {
                "runtime": "claude-code", "model": "claude-sonnet-5", "effort": "low",
            })
            self.assertEqual(first["mismatches"], ["model: requested claude-opus-5-5, observed claude-sonnet-5",
                                                   "effort: requested high, observed low"])
            self.assertEqual(self.counting_review(), first["report_id"])
            self.assertEqual(self.state()["invocations"][-1]["requested"], first["requested"])
            self.assertEqual(self.state()["invocations"][-1]["observed"], first["observed"])
            with patch.dict(os.environ, {"FACTORY_OBSERVED_EFFORT": "high"}):
                matched = json.loads(self.dispatch(*launch, expected=0).stdout)
            self.assertEqual(matched["observed"], matched["requested"])
            second = json.loads(self.dispatch(*launch, expected=0).stdout)
            self.assertEqual(second["observed"], second["requested"] | {"effort": "unknown"})
            self.assertNotEqual(second["claude_session_id"], first["claude_session_id"])
            self.assertEqual(self.counting_review(), second["report_id"])
            self.assertEqual(self.call("complete")["phase"], "complete")

    def test_verifier_report_needs_only_a_verdict_and_omissions(self):
        self.start()
        self.fixture_executable("claude")
        for report, problem in (({"omissions": []}, "Invalid verifier verdict"),
                                ({"verdict": "pass"}, "Missing verifier omissions array")):
            with self.subTest(report=report):
                env = self.worker_env(FACTORY_FIXTURE_RESULT=json.dumps(report))
                self.assertIn(problem, self.dispatch(env=env, expected=2).stderr)
                self.assertEqual(registered_reports(self.state()), [])
        env = self.worker_env(FACTORY_FIXTURE_RESULT=json.dumps({"verdict": "pass", "omissions": []}))
        self.dispatch(env=env, expected=0)
        self.call("complete")
