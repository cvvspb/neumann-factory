"""Verifier dispatch, conversation reuse and report acceptance."""
import json
import os
from pathlib import Path
import subprocess
import sys
from textwrap import dedent
from unittest.mock import patch
import uuid

from factory_case import commit, FactoryCase, git


class ReviewTests(FactoryCase):
    def test_review_dispatch_captures_git_changes_without_diff_helpers(self):
        observer = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
        self.create_run(*self.start_settings({"observer": observer}))
        base = git(self.root, "rev-parse", "HEAD")
        (self.root / ".gitattributes").write_text("code.py diff=fixture\n")
        source = self.root / "code.py"
        source.write_text("print('committed')\n")
        commit(self.root)
        head = git(self.root, "rev-parse", "HEAD")
        source.write_text("print('staged')\n")
        git(self.root, "add", "code.py")
        source.write_text("print('working tree')\n")
        ignored = self.directory / "local-evidence.txt"
        ignored.write_text("Ignored evidence remains directly readable.\n")
        helper = self.area / "fixture-diff"
        helper.write_text("#!/bin/sh\ntouch " + str(self.area / "diff-called") + "\nexit 77\n")
        helper.chmod(0o700)
        git(self.root, "config", "diff.external", str(helper))
        git(self.root, "config", "diff.fixture.textconv", str(helper))
        self.fixture_executable("claude")
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "FACTORY_FIXTURE_EXIT": "0"}):
            record = self.call("dispatch", "--role", "observer")
        diff = (Path(record["capture_directory"]) / "review.diff").read_text()
        committed, working_tree = diff.split("Tracked working-tree changes relative to dispatch HEAD")
        self.assertIn(f"Committed changes from {base} to dispatch HEAD {head}", committed)
        self.assertIn("+print('committed')", committed)
        self.assertIn("-print('committed')", working_tree)
        self.assertIn("+print('working tree')", working_tree)
        self.assertNotIn(ignored.read_text(), diff)
        self.assertFalse((self.area / "diff-called").exists())
        self.assertIsNotNone(record["report_id"])
        source.write_text("print('committed')\n")
        git(self.root, "add", "code.py")
        self.call("integrate")
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "FACTORY_FIXTURE_EXIT": "0"}):
            record = self.call("dispatch", "--role", "observer")
        capture = Path(record["capture_directory"])
        diff = (capture / "review.diff").read_text()
        self.assertIn(f"Committed changes from {base} to pinned candidate {head}", diff)
        self.assertIn("+print('committed')", diff)
        self.assertNotIn("Tracked working-tree changes", diff)
        self.assertIn(f"Pinned candidate: {head}\n", (capture / "prompt.md").read_text())
        self.assertFalse((self.area / "diff-called").exists())

        source.write_text("print('drift after integration')\n")
        pinned = self.state()
        refused = self.dispatch(expected=2)
        self.assertIn("Pinned candidate HEAD or working-tree contents changed.", refused.stderr)
        self.assertEqual(self.state(), pinned)

    def test_review_dispatch_revalidates_after_subscription_preflight(self):
        self.start()
        executable = self.fixture_executable("claude")
        shebang, fixture = executable.read_text().split("\n", 1)
        original = (self.root / "code.py").read_bytes()
        for action, message in (
            ("Path('code.py').write_text('changed during preflight')", "Pinned candidate"),
            ("subprocess.run(['git', 'commit', '--allow-empty', '-qm', 'moved'], check=True)", "Pinned candidate"),
        ):
            with self.subTest(action=action):
                executable.write_text(shebang + "\n" + dedent(f"""\
                    from pathlib import Path
                    import subprocess
                    import sys
                    if sys.argv[1:3] == ['auth', 'status']:
                        {action}
                    """) + fixture)
                before = self.state()
                self.assertIn(message, self.dispatch(env=self.worker_env(), expected=2).stderr)
                after = self.state()
                self.assertEqual(after["checks"], before["checks"])
                self.assertEqual(after["reports"], before["reports"])
                self.assertEqual(after["invocations"][-1]["settlement"]["outcome"], "failed")
                (self.root / "code.py").write_bytes(original)

    def test_observer_report_cannot_claim_another_session(self):
        self.create_run(*self.start_settings({"observer": {"runtime": "claude-code", "model": "claude-opus-5-5",
                                                           "effort": "high"}}))
        self.fixture_executable("claude")
        other = str(uuid.uuid4())
        for claim in ({"session_id": other}, {"session": {"session_id": other}}):
            with self.subTest(claim=claim):
                env = self.worker_env(FACTORY_FIXTURE_REPORT_FIELDS=json.dumps(claim))
                result = json.loads(self.dispatch("--role", "observer", env=env, expected=2).stdout)
                self.assertIn("different worker session", result["return_problem"])
        self.assertEqual(self.state()["reports"], [])
        self.dispatch("--role", "observer", env=self.worker_env(), expected=0)

    def test_review_dispatch_refuses_last_minute_checkout_drift_after_tracing(self):
        self.start()
        before = self.state()
        self.fixture_executable("claude")
        plugin = self.fixture_executable("record_trace")
        with plugin.open("a") as hook:
            hook.write('\nif event["event"] == "worker_dispatched":\n    Path("code.py").write_text("changed")\n')
        git(self.root, "config", "--local", "neumannFactory.tracingPlugin", str(plugin))
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "TRACE_FIXTURE_PROJECT": str(self.root), "FACTORY_FIXTURE_EXIT": "0"}):
            refused = self.dispatch(expected=2)
        self.assertIn("Pinned candidate HEAD or working-tree contents changed.", refused.stderr)
        manifest, = self.directory.glob("artifacts/*-*/invocation.json")
        invocation = json.loads(manifest.read_bytes())
        self.assertIsNone(invocation["exit_status"])
        self.assertIn("Pinned candidate", invocation["launch_error"])
        self.assertIsNotNone(invocation["finished_at"])
        self.assertEqual(self.state()["checks"], before["checks"])
        self.assertIn("Pinned candidate", self.state()["invocations"][-1]["settlement"]["return_problem"])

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

    def test_review_dispatch_preserves_drift_detected_on_worker_return(self):
        self.start()
        executable = self.fixture_executable("claude")
        shebang, fixture = executable.read_text().split("\n", 1)
        source = self.root / "code.py"
        original = source.read_bytes()
        executable.write_text(shebang + "\n" + dedent("""\
            from pathlib import Path
            import sys
            if sys.argv[1] == '-p':
                Path('code.py').write_text('dirty on return')
            """) + fixture)
        refused = self.dispatch(env=self.worker_env(), expected=2)
        source.write_bytes(original)
        result = json.loads(refused.stdout)
        self.assertIn("Pinned candidate", result["review_problem"])
        self.assertEqual(result["exit_status"], 0)
        capture = Path(result["capture_directory"])
        outcome = json.loads((capture / "events.jsonl").read_text().splitlines()[-1])
        self.assertIn("Pinned candidate", outcome["review_problem"])
        self.assertIn("Pinned candidate", result["return_problem"])
        self.assertIsNone(self.state()["review"]["report"])

    def test_claude_verifier_continues_after_repair_and_revised_assignment(self):
        self.start()
        self.fixture_executable("claude")
        first = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_VERDICT="fail"), expected=0).stdout)
        self.call("complete", expected=2)
        first_path = Path(first["capture_directory"])
        original = {path: path.read_bytes() for path in first_path.iterdir()}
        earlier_report = self.directory / self.state()["reports"][-1]["path"]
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
        self.assertEqual([item["invocation_id"] for item in self.state()["reports"]],
                         [item["dispatch_id"] for item in (first, second, third)])
        self.assertEqual((second["assignment_id"], second["attempt"]), (1, 2))
        self.assertEqual((third["assignment_id"], third["attempt"]), (2, 1))
        self.assertEqual({path: path.read_bytes() for path in original}, original)
        self.assertIn(str(earlier_report), (Path(second["capture_directory"]) / "prompt.md").read_text())
        self.call("report", "verifier", str(earlier_report), "--session-id", first["claude_session_id"], expected=2)
        self.assertEqual(self.call("complete")["verifier_report"], third["report_id"])

    def test_claude_verifier_missing_conversation_falls_back_and_explicit_role_starts_fresh(self):
        self.start()
        self.fixture_executable("claude")
        first = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        fallback = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_UNAVAILABLE="1"),
                                            expected=0).stdout)
        failed = self.directory / "artifacts" / (fallback["worker_role"] + "-" + fallback["fallback_from"])
        failure = json.loads((failed / "invocation.json").read_bytes())
        self.assertTrue(failure["resume_unavailable"])
        self.assertEqual(first["claude_session_id"], failure["claude_session_id"])
        self.assertNotEqual(first["claude_session_id"], fallback["claude_session_id"])
        self.assertEqual(first["requested"], fallback["requested"])
        self.assertEqual(len(self.state()["reports"]), 2)
        self.assertEqual(self.state()["review"]["report"], fallback["report_id"])
        explicit = json.loads(self.dispatch("--role", "verifier", env=self.worker_env(), expected=0).stdout)
        self.assertFalse(explicit["resumed"])
        self.assertNotEqual(explicit["claude_session_id"], fallback["claude_session_id"])
        self.call("complete")

    def test_claude_verifier_interruption_and_unknown_outcome_do_not_resume(self):
        self.start()
        self.fixture_executable("claude")
        initial = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        interrupted = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_INTERRUPT="1"),
                                               expected=130).stdout)
        self.assertTrue(interrupted["interrupted"])
        self.assertEqual(interrupted["claude_session_id"], initial["claude_session_id"])
        fresh = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.assertNotEqual(fresh["claude_session_id"], initial["claude_session_id"])
        self.hold_checkout_lock_on_return(self.area / "claude")
        unknown = json.loads(self.dispatch(env=self.worker_env(FACTORY_HOLD_LOCK="1"), expected=2).stdout)
        self.assertFalse(unknown["recorded"])
        self.assertEqual(unknown["claude_session_id"], fresh["claude_session_id"])
        self.wait_for_fixture_lock()
        self.assertIsNone(self.state()["review"]["report"])
        self.assertEqual(self.call("complete")["verifier_report"], "verifier-" + unknown["dispatch_id"])

    def test_claude_verifier_isolates_conversations_by_run_checkout_and_role(self):
        selection = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
        self.project_roles({"builder": selection, "observer": selection})
        self.create_run()
        self.fixture_executable("claude")
        builder = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.call("integrate")
        first = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        observer = json.loads(self.dispatch("--role", "observer", env=self.worker_env(), expected=0).stdout)
        second = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.assertEqual(first["claude_session_id"], second["claude_session_id"])
        self.call("cancel")
        self.start()
        replacement = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)

        other = self.area / "other"
        git(self.root, "clone", "--local", str(self.root), str(other))
        self.call(*self.start_args(), root=other)
        self.call("integrate", root=other)
        with patch.dict(os.environ, self.worker_env()):
            separate = self.call("dispatch", root=other)
        identities = {item["claude_session_id"] for item in (builder, observer, first, replacement, separate)}
        self.assertEqual(len(identities), 5)

    def test_default_verifier_refuses_original_assignment_damage_and_head_drift(self):
        self.start()
        state = self.state()
        self.assertTrue(state["checks"][0]["eligible"])
        assignment = state["assignments"][0]
        snapshot = self.directory / assignment["path"]
        original = snapshot.read_bytes()
        record = self.directory / "run.json"
        before = record.read_bytes()
        marker = self.area / "called"
        claude = self.area / "claude"
        claude.write_text(f"#!{sys.executable}\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\n")
        claude.chmod(0o700)
        env = self.worker_env()
        snapshot.unlink()
        for damage in ("absent", "altered"):
            with self.subTest(snapshot=damage):
                if damage == "altered":
                    snapshot.write_bytes(original + b"Altered\n")
                refused = self.dispatch(env=env, expected=2)
                self.assertIn("Original assignment altered or missing: " + assignment["path"], refused.stderr)
                self.assertEqual(record.read_bytes(), before)
                self.assertFalse(marker.exists())
                self.assertFalse(list(self.directory.glob("artifacts/*-*/invocation.json")))
        snapshot.write_bytes(original)
        git(self.root, "commit", "--allow-empty", "-qm", "Move HEAD without changing files")
        self.assertEqual(git(self.root, "status", "--porcelain"), "")
        refused = self.dispatch(env=env, expected=2)
        self.assertIn("Pinned candidate HEAD or working-tree contents changed.", refused.stderr)
        self.assertEqual(record.read_bytes(), before)
        self.assertFalse(marker.exists())
        self.assertFalse(list(self.directory.glob("artifacts/*-*/invocation.json")))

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
            self.assertEqual(self.state()["review"]["report"], first["report_id"])
            self.assertEqual(self.state()["invocations"][-1]["requested"], first["requested"])
            self.assertEqual(self.state()["invocations"][-1]["observed"], first["observed"])
            with patch.dict(os.environ, {"FACTORY_OBSERVED_EFFORT": "high"}):
                matched = json.loads(self.dispatch(*launch, expected=0).stdout)
            self.assertEqual(matched["observed"], matched["requested"])
            second = json.loads(self.dispatch(*launch, expected=0).stdout)
            self.assertEqual(second["observed"], second["requested"] | {"effort": "unknown"})
            self.assertNotEqual(second["claude_session_id"], first["claude_session_id"])
            self.assertEqual(self.state()["review"]["report"], second["report_id"])
            self.assertEqual(self.call("complete")["phase"], "complete")

    def test_missing_report_fields_paths_and_dirty_framework_are_rejected(self):
        self.start()
        path = self.area / "bad-report.json"
        path.write_text('{"verdict":"pass"}')
        self.call("report", "verifier", str(path), expected=2)
        self.call("resume", "--run", "../escape", expected=2)
        helper = self.framework / "neumann-factory"
        original = helper.read_bytes()
        try:
            helper.write_bytes(original + b"\n# uncommitted change\n")
            self.assertTrue(self.call("resume")["mismatches"])
            self.call("integrate", expected=2)
        finally:
            helper.write_bytes(original)

    def test_verifier_report_needs_only_a_verdict_and_omissions(self):
        self.start()
        self.fixture_executable("claude")
        for report, problem in (({"omissions": []}, "Invalid verifier verdict"),
                                ({"verdict": "pass"}, "Missing verifier omissions array")):
            with self.subTest(report=report):
                env = self.worker_env(FACTORY_FIXTURE_RESULT=json.dumps(report))
                self.assertIn(problem, self.dispatch(env=env, expected=2).stderr)
                self.assertEqual(self.state()["reports"], [])
        env = self.worker_env(FACTORY_FIXTURE_RESULT=json.dumps({"verdict": "pass", "omissions": []}))
        self.dispatch(env=env, expected=0)
        self.call("complete")
