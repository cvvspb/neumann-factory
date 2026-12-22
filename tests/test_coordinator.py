"""Coordinator identity, ownership and takeover."""
import json
import os
from pathlib import Path
import shutil
import sys
from textwrap import dedent
from unittest.mock import patch
import uuid

from factory_case import FactoryCase


class CoordinatorTests(FactoryCase):
    def test_start_records_only_unambiguous_native_identity(self):
        root_session = "00000000-0000-4000-8000-000000000001"
        thread = "00000000-0000-4000-8000-000000000002"
        claude_session = "00000000-0000-4000-8000-000000000003"
        scenarios = (
            ({"CODEX_SESSION_ID": root_session}, ("codex", root_session, "unknown")),
            ({"CODEX_THREAD_ID": thread}, ("codex", "unknown", thread)),
            ({"CLAUDE_CODE_SESSION_ID": claude_session}, ("claude-code", claude_session, "unknown")),
            ({"CODEX_SESSION_ID": root_session, "CODEX_THREAD_ID": "../not-id"},
             ("codex", root_session, "unknown")),
            ({"CODEX_SESSION_ID": "unknown", "CODEX_THREAD_ID": " ", "CLAUDE_CODE_SESSION_ID": "invalid"},
             ("unknown", "unknown", "unknown")),
            ({"CODEX_SESSION_ID": root_session, "CLAUDE_CODE_SESSION_ID": claude_session},
             ("unknown", "unknown", "unknown")),
            ({"CODEX_THREAD_ID": thread, "CLAUDE_CODE_SESSION_ID": claude_session},
             ("unknown", "unknown", "unknown")),
        )
        for env, expected in scenarios:
            with self.subTest(env=env), patch.dict(os.environ, env):
                self.create_run()
                initial, = self.state()["coordinators"]
                self.assertEqual((initial["observed"]["runtime"], initial["session_id"], initial["thread_id"]),
                                 expected)
                self.assertEqual((initial["observed"]["model"], initial["observed"]["effort"]),
                                 ("unknown", "unknown"))
                self.call("cancel")

    def test_coordinator_threads_share_a_root_session_with_independent_ownership(self):
        root_session = "00000000-0000-4000-8000-000000000001"
        first = "00000000-0000-4000-8000-000000000002"
        second = "00000000-0000-4000-8000-000000000003"
        with patch.dict(os.environ, {"CODEX_SESSION_ID": root_session, "CODEX_THREAD_ID": first}):
            self.start()
            original, = self.state()["coordinators"]
            self.assertEqual((original["session_id"], original["thread_id"]), (root_session, first))
            with patch.dict(os.environ, {"CODEX_THREAD_ID": second}):
                self.assertIn("different Coordinator", self.call("integrate", expected=2).stderr)
                self.call("resume", "--takeover")
                resumed = self.state()["coordinators"][-1]
                self.assertEqual((resumed["session_id"], resumed["thread_id"]), (root_session, second))
                self.call("cancel")
                self.create_run()
                separate, = self.state()["coordinators"]
                self.assertEqual((separate["session_id"], separate["thread_id"]), (root_session, second))

    def test_delayed_coordinator_commands_require_explicit_takeover(self):
        first, second, root = [str(uuid.uuid4()) for _ in range(3)]
        for identity in ("CODEX_THREAD_ID", "CODEX_SESSION_ID", "CLAUDE_CODE_SESSION_ID"):
            with self.subTest(identity=identity):
                common = {"CODEX_SESSION_ID": root} if identity == "CODEX_THREAD_ID" else {}
                with patch.dict(os.environ, common | {identity: first}):
                    self.start()
                    self.call("cancel")
                with patch.dict(os.environ, common | {identity: second}):
                    self.start()
                state_file = self.directory / "run.json"
                before = state_file.read_bytes()
                with patch.dict(os.environ, common | {identity: first}):
                    for command in (("dispatch",),
                                    ("cancel", "Delayed cancellation"),
                                    ("integrate",), ("repair",),
                                    ("complete",)):
                        refused = self.call(*command, expected=2)
                        self.assertIn("different Coordinator", refused.stderr)
                        self.assertIn("resume --takeover", refused.stderr)
                    self.assertEqual(state_file.read_bytes(), before)
                    self.assertFalse(list(self.directory.glob("artifacts/*-*/invocation.json")))
                    resumed = self.call("resume")
                    self.assertEqual(resumed["run_id"], self.run_id)
                    self.assertTrue(any("different Coordinator" in item for item in resumed["constraints"]))
                    self.assertEqual(state_file.read_bytes(), before)
                    self.call("resume", "--takeover")
                    session = self.state()["coordinators"][-1]
                    field = "thread_id" if identity == "CODEX_THREAD_ID" else "session_id"
                    self.assertEqual(session[field], first)
                with patch.dict(os.environ, common | {identity: second}):
                    self.assertIn("different Coordinator", self.call("integrate", expected=2).stderr)
                self.call("cancel")

    def test_returning_coordinator_can_take_over_to_repair_a_changed_checkout(self):
        with patch.dict(os.environ, {"CODEX_THREAD_ID": str(uuid.uuid4())}):
            self.start()
            self.call("repair")
            self.call("integrate")
            self.report()
        before = self.state()
        (self.root / "code.py").write_text("# uncommitted repair\n")
        with patch.dict(os.environ, {"CODEX_THREAD_ID": str(uuid.uuid4())}):
            resumed = self.call("resume")
            self.assertTrue(any("different Coordinator" in item for item in resumed["constraints"]))
            self.assertNotIn("different Coordinator", Path(resumed["handoff"]).read_text())
            self.assertTrue(resumed["mismatches"])
            self.assertIn("different Coordinator", self.call("repair", expected=2).stderr)
            self.call("resume", "--takeover")
            for key in ("phase", "candidate", "run_repairs", "checks", "review"):
                self.assertEqual(self.state()[key], before[key])
            self.assertIn("Pinned candidate", self.call("integrate", expected=2).stderr)
            self.call("repair")
            self.assertIsNone(self.state()["candidate"])
            self.assertIsNone(self.state()["review"]["report"])
            self.assertEqual(self.state()["run_repairs"], 2)

    def test_mismatched_helper_cannot_take_over_the_active_run(self):
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        original, replacement = (str(uuid.uuid4()) for _ in range(2))
        with patch.dict(os.environ, {"CODEX_THREAD_ID": original}):
            self.start()
        state = self.state()
        record, handoff = (self.directory / name for name in ("run.json", "handoff.md"))
        before = record.read_bytes(), handoff.read_bytes()
        module = self.framework / "neumann_factory/role.py"
        module.write_bytes(module.read_bytes() + b"\n# Mismatched helper.\n")
        with patch.dict(os.environ, {"CODEX_THREAD_ID": replacement}):
            refused = self.call("resume", "--takeover", expected=2)
            self.assertIn("Helper differs from selected Factory revision " + state["framework_revision"], refused.stderr)
            self.assertEqual((record.read_bytes(), handoff.read_bytes()), before)
            inspected = self.call("resume")
            self.assertEqual(inspected["run_id"], self.run_id)
            self.assertEqual(inspected["framework_revision"], state["framework_revision"])
            self.assertEqual(inspected["role_settings"], state["role_settings"])
            self.assertIn("Helper differs", inspected["mismatches"][0])
            self.assertEqual(record.read_bytes(), before[0])
        with patch.dict(os.environ, {"CODEX_THREAD_ID": original}):
            self.call("cancel")
        self.assertIn("No active run", self.call("resume", expected=2).stderr)

    def test_interactive_coordinator_can_start_and_resume_with_unknown_settings(self):
        defaults = self.call("roles")["role_settings"]
        self.start()
        self.assertEqual(self.state()["role_settings"], defaults)
        self.assertFalse(self.call("resume")["mismatches"])
        self.call("resume", "--takeover")
        initial, resumed = self.state()["coordinators"]
        self.assertEqual((initial["session_id"], resumed["session_id"]), ("unknown", "unknown"))
        for session in (initial, resumed):
            self.assertEqual(session["observed"], dict.fromkeys(("runtime", "model", "effort"), "unknown"))
            self.assertFalse(session["mismatches"])
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_interactive_coordinator_differences_do_not_change_choices_or_block_delivery(self):
        override = self.role_file({"builder": {"effort": "low"}})
        selection = self.call("roles", "coordinator", "--overrides", override)
        session_id = "00000000-0000-4000-8000-000000000010"
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": session_id}):
            self.start("--overrides", override)
        Path(override).unlink()
        initial, = self.state()["coordinators"]
        self.assertEqual(initial["session_id"], session_id)
        self.assertEqual(initial["requested"], {"runtime": "codex", "model": "gpt-6.2-sol", "effort": "high"})
        self.assertEqual(initial["observed"], {"runtime": "claude-code", "model": "unknown", "effort": "unknown"})
        self.assertEqual(initial["mismatches"], ["runtime: requested codex, observed claude-code"])
        self.assertNotIn("user_confirmed", initial)
        self.assertFalse(self.call("resume")["mismatches"])
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": session_id}):
            self.call("resume", "--takeover")
        self.assertEqual(self.state()["role_settings"], selection["role_settings"])
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")
        self.assertEqual(self.state()["role_settings"], selection["role_settings"])

    def test_takeover_keeps_a_finished_worker_report_usable(self):
        first, second = {"CODEX_THREAD_ID": str(uuid.uuid4())}, {"CODEX_THREAD_ID": str(uuid.uuid4())}
        executable = self.fixture_executable("claude")
        self.hold_checkout_lock_on_return(executable)
        with patch.dict(os.environ, first):
            self.start()
            returned = json.loads(self.dispatch(env=self.worker_env(FACTORY_HOLD_LOCK="1"), expected=2).stdout)
        self.wait_for_fixture_lock()
        invocation = returned["dispatch_id"]
        with patch.dict(os.environ, second):
            handoff = self.call("resume", "--takeover")
            self.assertEqual(handoff["unresolved_invocations"][0]["invocation_id"], invocation)
            self.assertIn("awaiting reconciliation", self.call("complete", expected=2).stderr)
        with patch.dict(os.environ, first):
            self.assertIn("different Coordinator", self.call("dispatch", "--recover", invocation, expected=2).stderr)
        with patch.dict(os.environ, second):
            recovered = self.call("dispatch", "--recover", invocation)
            self.assertEqual(recovered["outcome"], "registered")
            self.assertEqual(self.call("complete")["verifier_report"], recovered["report_id"])

    def test_takeover_during_a_worker_turn_still_registers_its_report(self):
        with patch.dict(os.environ, {"CODEX_THREAD_ID": str(uuid.uuid4())}):
            self.start()
            executable = self.fixture_executable("claude")
            shebang, fixture = executable.read_text().split("\n", 1)
            takeover = [sys.executable, str(self.framework / "neumann-factory"), "resume", "--takeover"]
            executable.write_text(shebang + "\n" + dedent(f"""\
                import os
                import subprocess
                import sys
                if sys.argv[1] == '-p':
                    subprocess.run({takeover!r}, check=True, capture_output=True,
                                   env=os.environ | {{"CODEX_THREAD_ID": {str(uuid.uuid4())!r}}})
                """) + fixture)
            returned = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        state = self.state()
        self.assertEqual(len(state["coordinators"]), 2)
        self.assertEqual(state["review"]["report"], returned["report_id"])
        self.assertEqual(self.call("complete")["phase"], "complete")
