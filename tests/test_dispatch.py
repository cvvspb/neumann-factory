"""Launching a worker, capturing its turn and recovering an interrupted one."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest.mock import patch

from commands import write_python_command
from evaluation.runtime_evidence import dispatch_records
from factory_case import FactoryCase, git, read_run, registered_reports, run_record
from neumann_factory.agents import read_turn
from neumann_factory.common import Refused, is_held
from neumann_factory.run import Run


class DispatchTests(FactoryCase):
    def test_builder_refusal_and_interruption_keep_each_invocation(self):
        settings = {"runtime": "claude-code", "model": "claude-sonnet-5", "effort": "medium"}
        self.create_run(*self.start_settings({"builder": settings}))
        self.fixture_executable("claude")
        first = json.loads(self.dispatch(expected=0, env=self.worker_env()).stdout)
        self.assertEqual(first["run"], self.call("resume"))
        self.assertNotIn("JSON", (Path(first["capture_directory"]) / "prompt.md").read_text().split("Factory role: ")[1])
        self.call("integrate")
        self.call("repair")
        refused = json.loads(self.dispatch(expected=1, env=self.worker_env(FACTORY_FIXTURE_UNAVAILABLE="1")).stdout)
        self.assertEqual((refused["resumed"], refused["claude_session_id"]), (True, first["claude_session_id"]))
        self.assertEqual(len(self.state()["invocations"]), 2)
        fresh = json.loads(self.dispatch(expected=0, env=self.worker_env()).stdout)
        self.assertFalse(fresh["resumed"])
        self.assertEqual(fresh["requested"], settings)
        self.assertNotEqual(fresh["claude_session_id"], first["claude_session_id"])
        interrupted = json.loads(self.dispatch(expected=130, env=self.worker_env(FACTORY_FIXTURE_INTERRUPT="1"),
                                               cwd=self.root).stdout)  # The interrupt must reach a real CLI process.
        self.assertTrue(interrupted["interrupted"])
        self.assertEqual(interrupted["claude_session_id"], fresh["claude_session_id"])
        self.assertEqual(len(list(self.directory.glob("artifacts/*-*/invocation.json"))), 4)
        self.assertEqual(len(registered_reports(self.state())), 2)
        replacement = json.loads(self.dispatch("--role", "builder", expected=0, env=self.worker_env()).stdout)
        self.assertFalse(replacement["resumed"])
        self.assertNotEqual(replacement["claude_session_id"], interrupted["claude_session_id"])

    def test_dispatch_from_subdirectory_uses_relative_brief_and_dispatches_at_project_root(self):
        self.start()
        nested = self.directory / "src"
        nested.mkdir()
        brief = nested / "review.md"
        brief.write_text("Review R1 against the accepted change.\n")
        self.fixture_executable("claude")
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "FACTORY_FIXTURE_EXIT": "0"}):
            record = self.invoke("dispatch", "--brief", brief.name, cwd=nested)
        capture = Path(record["capture_directory"])
        self.assertEqual(capture.parent, self.directory.resolve() / "artifacts")
        self.assertEqual(record["project_root"], str(self.root.resolve()))
        self.assertTrue((capture / record["prompt"]).read_bytes().endswith(brief.read_bytes()))
        dispatch = json.loads((capture / record["events"]).read_text().splitlines()[0])
        self.assertEqual(dispatch["launcher_cwd"], str(nested.resolve()))

    def test_both_worker_clis_keep_original_reports_across_repair_and_refused_continuation(self):
        for executable, runtime, model in (
            ("codex", "codex", "gpt-fixture"), ("claude", "claude-code", "claude-fixture"),
        ):
            with self.subTest(runtime=runtime):
                self.fixture_executable(executable)
                settings = {"runtime": runtime, "model": model, "effort": "high"}
                self.create_run(*self.start_settings({role: settings for role in ("builder", "verifier")}))
                builder = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
                self.call("integrate")
                first = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
                self.assertNotEqual(first["session_id"], builder["session_id"])
                self.call("repair")
                failed = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_MISSING="1"), expected=2).stdout)
                self.assertEqual(failed["session_id"], builder["session_id"])
                self.assertIn("report.json", failed["return_problem"])
                corrected = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
                self.assertEqual(corrected["session_id"], builder["session_id"])
                self.assertNotEqual(corrected["report"]["path"], builder["report"]["path"])
                self.call("integrate")
                before = len(self.state()["invocations"])
                refused = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_UNAVAILABLE="1"), expected=1).stdout)
                self.assertEqual((refused["resume_session"], refused["outcome"]), (first["session_id"], "failed"))
                self.assertEqual(refused["return_problem"],
                                 "Worker returned exit status 1. The next dispatch starts a fresh conversation.")
                self.assertIn(first["session_id"], (Path(refused["capture_directory"]) / "stderr.log").read_text())
                self.assertEqual(len(self.state()["invocations"]), before + 1)      # The Factory launched no other worker.
                self.assertIn(refused["return_problem"], self.call("resume")["constraints"])
                self.assertIsNone(self.counting_review())
                fresh = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
                self.assertFalse(fresh["resumed"])
                self.assertNotEqual(fresh["session_id"], first["session_id"])
                opening = (Path(fresh["capture_directory"]) / "prompt.md").read_text()
                self.assertIn("initial independent review", opening)
                self.assertIn(fresh["dispatch_id"], opening)
                self.assertIn(str(Path(fresh["capture_directory"]) / "report.json"), opening)
                first_check, latest = (check["id"] for check in self.state()["checks"])
                self.assertIn(latest, opening)
                self.assertNotIn(first_check, opening)
                state = self.state()
                self.assertEqual(self.counting_review(), fresh["report_id"])
                reports = registered_reports(state)
                for report in reports:
                    self.assertTrue(report["path"].endswith("/report.json"))
                    data = (self.directory / report["path"]).read_bytes()
                    self.assertEqual(hashlib.sha256(data).hexdigest(), report["sha256"])
                self.assertEqual(len(list(self.directory.glob("artifacts/*/report.json"))), len(reports))
                self.call("complete")
                saved = self.area / ("evaluated-" + runtime)
                shutil.copytree(self.directory, saved / "factory-runs" / self.run_id)
                evaluated = dispatch_records(saved)
                self.assertEqual([(row["invocation_id"], row["settlement"], row["report_intact"]) for row in evaluated],
                                 [(item["id"], item["settlement"]["outcome"], item["settlement"]["outcome"] == "registered")
                                  for item in state["invocations"]])

    def test_the_next_command_records_a_finished_handoff_that_its_launcher_could_not(self):
        self.fixture_executable("codex")
        for report_env, outcome in (({}, "registered"), ({"FACTORY_FIXTURE_EXIT": "17"}, "failed"),
                                    ({"FACTORY_FIXTURE_RESULT": "Plain text."}, "registered"),
                                    ({"FACTORY_FIXTURE_MISSING": "1"}, "failed")):
            with self.subTest(report_env=report_env):
                self.create_run()
                env = self.worker_env(FACTORY_HOLD_LOCK="1") | report_env
                result = json.loads(self.dispatch(env=env, expected=int(report_env.get("FACTORY_FIXTURE_EXIT", 2))).stdout)
                self.assertFalse(result["recorded"])
                self.release_checkout_lock()
                before = self.state()
                self.assertEqual(self.call("resume")["unresolved_invocations"][0]["outcome"], "finished")
                self.assertEqual(self.state(), before)
                self.assertEqual(self.call("integrate")["unresolved_invocations"], [])
                state = self.state()
                invocation, = state["invocations"]
                self.assertEqual(invocation["settlement"]["outcome"], outcome)
                self.assertEqual(invocation["settlement"]["report"], result.get("report"))
                self.assertTrue(invocation["recovered"])
                if outcome == "failed":
                    history = next(row for row in state["history"] if row["event"] == "integrate")
                    self.assertIn(result["dispatch_id"], history["reason"])
                self.call("cancel")

    def test_only_a_turn_that_ends_has_its_output_interpreted(self):
        self.create_run()
        self.fixture_executable("codex")
        self.dispatch(env=self.worker_env(FACTORY_HOLD_LOCK="1"), expected=2)
        self.release_checkout_lock()
        with patch("neumann_factory.capture.read_turn", side_effect=AssertionError("Interpreted again.")):
            self.assertEqual(self.call("resume")["unresolved_invocations"][0]["outcome"], "finished")
            self.assertEqual(self.call("integrate")["unresolved_invocations"], [])
        self.assertEqual(len(registered_reports(self.state())), 1)

    def test_output_that_changes_after_it_was_interpreted_does_not_count(self):
        self.create_run()
        self.fixture_executable("codex")

        def read_then_grow(*args):
            output, = self.directory.glob("artifacts/*/stdout.jsonl")
            with output.open("a") as late:
                late.write('{"type": "turn.failed"}\n')
            return read_turn(*args)

        with patch("neumann_factory.capture.read_turn", read_then_grow):
            result = json.loads(self.dispatch(env=self.worker_env(), expected=2).stdout)
        self.assertIn("no trustworthy outcome. Capture output altered", result["return_problem"])
        self.assertEqual(self.call("resume")["unresolved_invocations"][0]["outcome"], "stopped")

    def test_a_damaged_record_is_no_trustworthy_outcome(self):
        """Damage a finished turn before it is settled, then a settled one together with its saved hash."""
        observed = {"runtime": "codex", "model": "gpt-fixture", "effort": "high"}
        damages = [{field: value} for field, values in (
            ("session_id", (None, 5)), ("continuable", (None, "yes")), ("runtime_success", (None, 1)),
            ("mismatches", (None, "model", [5])),
            ("observed", (None, [], "codex", {**observed, "model": 5}, {"runtime": "codex", "model": "gpt-fixture"})),
        ) for value in values]
        self.create_run()
        self.fixture_executable("codex")
        finished = json.loads(self.dispatch(env=self.worker_env(FACTORY_HOLD_LOCK="1"), expected=2).stdout)
        self.release_checkout_lock()
        invocation, capture = finished["dispatch_id"], Path(finished["capture_directory"])
        record = capture / "invocation.json"
        intact = record.read_bytes()

        def damage(changes):
            """Change fields of the record. A field without a value is also removed, in turn."""
            saved = json.loads(record.read_bytes())
            return [json.dumps(saved | changes).encode(),
                    *([json.dumps({key: value for key, value in saved.items() if key not in changes}).encode()]
                      if None in changes.values() else [])]

        def refuse():
            run = Run.read(self.root.resolve(), self.run_id)
            self.assertEqual(run.sessions.summary().latest("builder")["outcome"], "stopped")
            with self.assertRaisesRegex(Refused, "has no trustworthy outcome"):
                run.settle(invocation)
            self.assertIsInstance(run.sessions.read_capture(invocation)["observed"], dict)

        for changes in (*damages, {"duration_ms": -1}, {"exit_status": 3}, {"capture_outputs": None}):
            for damaged in damage(changes):
                with self.subTest(changes=changes, damaged=damaged):
                    record.write_bytes(damaged)
                    refuse()
        record.write_bytes(intact)
        for name in ("prompt.md", "events.jsonl", "stdout.jsonl", "stderr.log"):
            data = (capture / name).read_bytes()
            for change in (lambda path: path.write_bytes(data + b"\n"), Path.unlink):
                with self.subTest(altered=name):
                    change(capture / name)
                    refuse()
                    (capture / name).write_bytes(data)
        record.write_bytes(damage({"observed": None})[0])
        self.assertEqual(self.call("resume")["unresolved_invocations"][0]["outcome"], "stopped")
        latest = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.assertFalse(latest["resumed"])
        self.assertEqual(self.state()["invocations"][0]["settlement"]["outcome"], "lost")

        for field in ("session_id", "continuable", "runtime_success", "mismatches", "observed"):
            with self.subTest(settled_without=field):
                record = Path(latest["capture_directory"]) / "invocation.json"
                damaged = damage({field: None})[1]
                record.write_bytes(damaged)
                state = self.state()
                state["invocations"][-1]["settlement"]["capture"]["sha256"] = hashlib.sha256(damaged).hexdigest()
                (self.directory / "run.json").write_text(run_record(state))
                with self.assertRaisesRegex(Refused, "altered or missing"):
                    Run.read(self.root.resolve(), self.run_id).sessions.read_capture(latest["dispatch_id"])
                latest = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
                self.assertFalse(latest["resumed"])
        self.assertTrue(json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)["resumed"])

    def test_launcher_death_blocks_integration_only_while_the_worker_runs(self):
        self.create_run()
        self.fixture_executable("codex")
        marker = self.area / "live"
        command = [sys.executable, str(self.framework / "neumann-factory"), "dispatch"]
        with subprocess.Popen(command, cwd=self.root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              env=self.worker_env(FACTORY_FIXTURE_PAUSE=str(marker))) as launch:
            deadline = time.monotonic() + 8
            while not marker.exists():
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.02)
            invocation = self.state()["invocations"][-1]["id"]
            launch.kill()
            launch.wait()
            try:
                self.assertIn("Builder is active", self.call("integrate", expected=2).stderr)
                self.assertIn("Builder is active", self.dispatch(expected=2).stderr)
                self.assertNotIn("settlement", self.state()["invocations"][0])
            finally:
                marker.unlink(missing_ok=True)
        deadline = time.monotonic() + 8
        while self.call("resume")["unresolved_invocations"][0]["outcome"] == "running":
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.02)
        self.assertEqual(self.call("resume")["unresolved_invocations"][0]["outcome"], "stopped")
        integrated = self.call("integrate")
        self.assertEqual(integrated["unresolved_invocations"], [])
        self.assertEqual(self.state()["invocations"][0]["settlement"]["outcome"], "lost")
        self.assertIn("stopped without a usable result", (self.directory / "handoff.md").read_text())
        self.assertTrue((self.directory / "artifacts" / ("builder-" + invocation) / "report.json").is_file())
        self.assertEqual(registered_reports(self.state()), [])

    def test_a_builder_that_closes_its_locks_still_excludes_another(self):
        self.create_run()
        self.fixture_executable("codex", before="import os; os.closerange(3, 256)")
        marker = self.area / "live"
        environment = self.worker_env(FACTORY_FIXTURE_PAUSE=str(marker))
        with subprocess.Popen([sys.executable, str(self.framework / "neumann-factory"), "dispatch"], cwd=self.root,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=environment) as launch:
            deadline = time.monotonic() + 8
            while not marker.exists():
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.02)
            launch.kill()
            launch.wait()
        try:
            self.assertEqual(self.call("resume")["unresolved_invocations"][0]["outcome"], "running")
            for command in ("integrate", "dispatch"):
                self.assertIn("Builder is active", self.call(command, expected=2).stderr)
            self.call("cancel")
            self.create_run()
            self.assertIn("Builder is active", self.call("dispatch", expected=2).stderr)
        finally:
            marker.unlink()
        while is_held(self.runs / ".builder.lock"):
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.02)
        self.dispatch(expected=0, env=self.worker_env())

    def test_invalid_input_changes_nothing_while_a_lost_worker_awaits_its_record(self):
        self.create_run()
        self.fixture_executable("codex")
        marker = self.area / "live"
        with subprocess.Popen([sys.executable, str(self.framework / "neumann-factory"), "dispatch"], cwd=self.root,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              env=self.worker_env(FACTORY_FIXTURE_PAUSE=str(marker))) as launch:
            deadline = time.monotonic() + 8
            while not marker.exists():
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.02)
            launch.kill()
            launch.wait()
            marker.unlink()
        while self.call("resume")["unresolved_invocations"][0]["outcome"] == "running":
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.02)
        saved = (self.directory / "run.json").read_bytes()
        for args in (("dispatch", "--model", "unknown"), ("amend", str(self.assignment), "--approval", " "),
                     ("repair", str(self.area / "absent.md")), ("repair", "--approval", "More.")):
            with self.subTest(args=args):
                self.call(*args, expected=2)
                self.assertEqual((self.directory / "run.json").read_bytes(), saved)
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        module = self.framework / "neumann_factory/role.py"
        module.write_bytes(module.read_bytes() + b"\n# local change\n")
        self.assertIn("uncommitted changes: neumann_factory/role.py", self.call("repair", expected=2).stderr)
        self.assertEqual((self.directory / "run.json").read_bytes(), saved)

    def test_recording_rejects_changed_report_and_completion_detects_missing_original(self):
        self.start()
        self.fixture_executable("claude")
        interrupted = json.loads(self.dispatch(env=self.worker_env(FACTORY_HOLD_LOCK="1"), expected=2).stdout)
        self.release_checkout_lock()
        report = self.directory / interrupted["report"]["path"]
        report.write_text("altered")
        self.assertIn("Missing current Verifier report", self.call("complete", expected=2).stderr)
        settled = self.state()["invocations"][0]
        self.assertEqual(settled["settlement"]["report"], interrupted["report"])
        self.assertIn("altered or missing", settled["settlement"]["return_problem"])
        self.assertFalse(registered_reports(self.state()))
        self.assertTrue(settled["recovered"])
        current = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        original = self.directory / current["report"]["path"]
        original.unlink()
        self.assertIn("Verifier report altered or missing", self.call("complete", expected=2).stderr)
        self.assertEqual(list(self.directory.rglob("report.json")), [report])
        self.assertEqual(registered_reports(self.state())[0]["sha256"], current["report"]["sha256"])

    def test_a_dispatch_can_choose_other_settings_and_completion_shows_the_verifier(self):
        self.start()
        self.fixture_executable("claude")
        first = json.loads(self.dispatch(expected=0, env=self.worker_env()).stdout)
        saved = self.state()["role_settings"]
        chosen = json.loads(self.dispatch("--model", "claude-sonnet-5", "--effort", "low", expected=0,
                                          env=self.worker_env(FACTORY_RESPONSE_MODEL="claude-haiku-5",
                                                              FACTORY_OBSERVED_EFFORT="low")).stdout)
        requested = {"runtime": "claude-code", "model": "claude-sonnet-5", "effort": "low"}
        self.assertEqual(chosen["requested"], requested)
        self.assertFalse(chosen["resumed"])
        self.assertNotEqual(chosen["session_id"], first["session_id"])
        self.assertEqual(self.state()["role_settings"], saved)
        mismatch = "model: requested claude-sonnet-5, observed claude-haiku-5"
        self.assertIn(mismatch, (self.directory / "handoff.md").read_text())
        self.assertEqual(self.call("complete")["verifier"], {
            "requested": requested, "observed": requested | {"model": "claude-haiku-5"}, "mismatches": [mismatch]})

    def test_dispatch_refuses_incomplete_or_unusable_settings(self):
        self.start()
        before = self.state()
        for args, problem in ((("--runtime", "codex"), "also needs --model and --effort"),
                              (("--runtime", "codex", "--model", "gpt-6.2-sol"), "also needs --model and --effort"),
                              (("--runtime", "other"), "must be codex or claude-code"),
                              (("--model", "opus"), "must be a concrete model ID"),
                              (("--effort", "default"), "must be an explicit reasoning effort")):
            with self.subTest(args=args):
                self.assertIn(problem, self.dispatch(*args, expected=2).stderr)
        self.assertEqual(self.state(), before)

    def test_dispatch_refuses_a_changed_executable_before_creating_a_capture(self):
        self.start()
        helper = Path(self.copy_helper(self.area / "standalone"))
        with helper.open("a") as file:
            file.write("\n# local edit\n")
        self.fixture_executable("claude")
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"]}):
            result = self.dispatch("--role", "verifier", helper=helper, expected=2)
        self.assertIn("differs from the version that started the run and is not a Git checkout", result.stderr)
        self.assertFalse(list(self.directory.glob("artifacts/*-*/invocation.json")))

    def test_dispatch_return_stays_on_original_run_after_replacement(self):
        """Replace the run before the worker starts, during the sign-in check, and while it runs."""
        cancel = (sys.executable, str(self.framework / "neumann-factory"), "cancel")
        start = (sys.executable, str(self.framework / "neumann-factory"), *self.start_args())
        for moment in ("auth", "-p"):
            with self.subTest(moment=moment):
                self.start()
                old = self.directory
                self.fixture_executable("claude", before=f"""
                    import os
                    import subprocess
                    import sys
                    if sys.argv[1] == {moment!r}:
                        os.environ["NEUMANN_FACTORY_WORKER_RUN"] = ""  # The Coordinator runs these commands.
                        subprocess.run({cancel!r}, check=True, capture_output=True)
                        subprocess.run({start!r}, check=True, capture_output=True)
                    """)
                result = json.loads(self.dispatch(env=self.worker_env(), expected=2).stdout)
                self.assertIn("no longer active", result["return_problem"])
                original = read_run(old)
                self.assertEqual(original["phase"], "cancelled")
                self.assertEqual(registered_reports(original), [])
                self.assertEqual(original["invocations"][-1]["id"], result["dispatch_id"])
                self.assertNotIn("settlement", original["invocations"][-1])
                self.assertTrue((Path(result["capture_directory"]) / "report.json").is_file())
                active = self.call("resume")
                replacement = read_run(self.runs / active["run_id"])
                self.assertEqual(replacement["invocations"], [])
                self.assertEqual(len(replacement["coordinators"]), 1)
                self.call("cancel")

    def test_a_turn_without_a_saved_opening_or_reservation_starts_nothing_and_disturbs_nothing(self):
        self.create_run()
        self.fixture_executable("codex", before=f"from pathlib import Path; Path({str(self.area / 'called')!r}).touch()")
        before = (self.directory / "run.json").read_bytes()
        save = Run._save

        def stop_before_saving(run, event, reason):
            if event == "builder-dispatch":
                raise OSError("Fixture disk is full.")
            return save(run, event, reason)

        for broken in (patch("neumann_factory.capture.atomic", side_effect=OSError("Fixture disk is full.")),
                       patch.object(Run, "_save", stop_before_saving)):
            with self.subTest(broken=broken.attribute), broken:
                self.assertIn("Fixture disk is full", self.dispatch(env=self.worker_env(), expected=2).stderr)
            self.assertEqual((self.directory / "run.json").read_bytes(), before)
        self.assertFalse((self.area / "called").exists())
        self.assertEqual(len(list(self.directory.glob("artifacts/*"))), 2)
        self.assertEqual(self.call("resume")["unresolved_invocations"], [])
        self.assertFalse(json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)["resumed"])
        self.call("integrate")
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")
        self.assertEqual(len(self.state()["invocations"]), 2)

    def test_dispatch_requires_intact_agreement_snapshots_and_allows_recovery(self):
        self.create_run()
        record = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        saved = record.read_bytes(), handoff.read_bytes()
        marker = self.area / "called"
        write_python_command(self.area / "claude", f"from pathlib import Path\nPath({str(marker)!r}).touch()\n")
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"]}
        for item in self.state()["assignments"]:
            snapshot = self.directory / item["path"]
            original = snapshot.read_bytes()
            for condition in ("missing", "changed", "symlink", "fifo"):
                with self.subTest(path=item["path"], condition=condition):
                    snapshot.unlink()
                    if condition == "changed":
                        snapshot.write_bytes(original + b"Changed")
                    elif condition == "symlink":
                        snapshot.symlink_to(self.assignment)
                    elif condition == "fifo":
                        os.mkfifo(snapshot)
                    with patch.dict(os.environ, env):
                        result = self.dispatch("--role", "verifier", expected=2)
                    self.assertIn("Original assignment altered or missing: " + item["path"], result.stderr)
                    self.assertEqual((record.read_bytes(), handoff.read_bytes()), saved)
                    self.assertFalse(marker.exists())
                    self.assertFalse((self.directory / "artifacts").exists())
                    snapshot.unlink(missing_ok=True)
                    snapshot.write_bytes(original)

        self.assertFalse(self.call("resume")["mismatches"])
        snapshot.unlink()
        self.assertEqual(self.call("cancel")["phase"], "cancelled")

    def test_claude_sends_only_the_pinned_role_and_current_task(self):
        self.assignment.write_bytes(
            b"Shared acceptance: retain the frame budget.\r\n"
            b"Builder: read perf/trace/SKILL.md to locate the slow stage.\r\n"
            b"Verifier: release/check/SKILL.md is mandatory for release sign-off.\r\n"
        )
        roles = {role: {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
                 for role in ("builder", "designer", "coordinator")}
        started = self.create_run(*self.start_settings(roles))
        handoff = Path(started["handoff"]).read_text()
        self.assertIn("Phase: building", handoff)
        self.fixture_executable("claude")
        # Launch from just the CLI and package, without a Factory checkout or live roles.
        helper = self.copy_helper(self.area / "standalone")
        snapshots = {Path(item["source"]).stem: (self.directory / item["path"]).read_bytes()
                     for item in self.state()["inputs"]
                     if item["role"] == "framework" and item["source"].startswith("roles/")}

        settings = self.state()["role_settings"]

        def prompt(role, *args):
            with patch.dict(os.environ, {"FACTORY_EXPECTED_MODEL": settings[role]["model"],
                                         "FACTORY_EXPECTED_EFFORT": settings[role]["effort"]}):
                record = json.loads(self.dispatch(*args, expected=0, helper=helper).stdout)
            self.assertEqual(record["worker_role"], role)
            self.assertEqual(record["requested"], {key: settings[role][key] for key in ("runtime", "model", "effort")})
            supplied = (Path(record["capture_directory"]) / record["prompt"]).read_bytes()
            original = (self.directory / "assignments/001.md").resolve()
            self.assertIn(f"Original agreement: {original}\n".encode(), supplied)
            self.assertIn(f"Factory role: {role}\n".encode(), supplied)
            for name, instructions in snapshots.items():
                self.assertEqual(instructions in supplied, name == role)
            return supplied

        review = self.area / "review.md"
        review.write_bytes(b"Verifier: consult docs/api-review/SKILL.md for this interface review.\r\n")
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "FACTORY_FIXTURE_EXIT": "0"}):
            builder = prompt("builder")
            self.assertTrue(builder.endswith(self.assignment.read_bytes()))
            self.assertIn(b"assigned to your role (builder)", builder)
            self.call("integrate")
            default = prompt("verifier")
            self.assertTrue(default.endswith(self.assignment.read_bytes()))
            self.assertIn(b"assigned to your role (verifier)", default)
            self.assertIn(b"other roles' duties and skill references as context only", default)
            self.assertIn(b"run.json", default)
            scoped = prompt("verifier", "--brief", str(review))
            self.assertTrue(scoped.endswith(review.read_bytes()))
            self.assertNotIn(b"perf/trace/", scoped)
            self.assertNotIn(b"release/check/", scoped)
            self.assertNotIn(b"retain the frame budget", scoped)
            next_assignment = self.area / "new-assignment.md"
            next_assignment.write_text("Update the help text.")
            self.call("repair", str(next_assignment))
            fresh = prompt("builder")
            self.assertTrue(fresh.endswith(next_assignment.read_bytes()))
            self.assertNotIn(b"release/check/", fresh)
            self.assertNotIn(b"perf/trace/", fresh)
            self.assertNotIn(b"api-review/", fresh)
            self.call("integrate")
            focused = prompt("verifier", "--brief", str(review))
            current = (self.directory / "assignments/002.md").resolve()
            self.assertIn(f"Current execution brief: {current}\n".encode(), focused)
            self.assertTrue(focused.endswith(review.read_bytes()))

    def test_claude_refuses_an_altered_pinned_role_before_dispatch(self):
        self.start()
        entry = next(item for item in self.state()["inputs"] if item["source"] == "roles/verifier.md")
        (self.directory / entry["path"]).write_text("Altered role")
        result = self.dispatch(expected=2)
        self.assertIn("Snapshot/assignment altered or missing: " + entry["path"], result.stderr)
        self.assertFalse(list(self.directory.glob("artifacts/*-*/invocation.json")))

    def test_dispatch_selects_under_lock_and_releases_it_before_worker(self):
        self.start()
        self.fixture_executable("claude", before="""
            import fcntl
            from pathlib import Path
            with Path(".agent/runs/.coordinator.lock").open() as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            """)
        lock_path = self.runs / ".coordinator.lock"
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "FACTORY_FIXTURE_EXIT": "0"}):
            with lock_path.open() as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.assertIn("Another command is running", self.dispatch(expected=2).stderr)
                for command in (("integrate",), ("repair",), ("cancel",), ("complete",), ("resume", "--takeover"),
                                ("amend", str(self.assignment), "--approval", "Yes."), self.start_args()):
                    self.assertIn("Another command is running", self.call(*command, expected=2).stderr)
                self.assertFalse(list(self.directory.glob("artifacts/*-*/invocation.json")))
            result = json.loads(self.dispatch(expected=0).stdout)
        self.assertEqual(result["run_id"], self.run_id)

    def test_claude_capture_links_dispatch_and_outcome_to_the_saved_assignment(self):
        original_chat = "00000000-0000-4000-8000-000000000031"
        resumed_chat = "00000000-0000-4000-8000-000000000032"
        root_session = "00000000-0000-4000-8000-000000000033"
        with patch.dict(os.environ, {"CODEX_THREAD_ID": original_chat}):
            self.start()
        self.assertEqual(self.state()["coordinators"][0]["thread_id"], original_chat)
        with patch.dict(os.environ, {"CODEX_THREAD_ID": resumed_chat}):
            self.call("resume")
            self.call("resume", "--takeover")
        before = self.state()
        assignment = self.state()["assignments"][-1]
        self.fixture_executable("claude")
        dispatch_ids, conversations = set(), set()
        codex = {"CODEX_THREAD_ID": resumed_chat, "CODEX_SESSION_ID": root_session}
        for exit_status, identity, chat in ((0, codex, resumed_chat), (0, {}, None),
                                            (17, codex | {"CLAUDE_CODE_SESSION_ID": original_chat}, None)):
            with self.subTest(exit_status=exit_status, coordinator=identity):
                env = self.worker_env(FACTORY_FIXTURE_EXIT=str(exit_status), CLAUDE_CODE_SAFE_MODE="1",
                                      FACTORY_EXPECTED_SAFE_MODE="1", **identity)
                with patch.dict(os.environ, env):
                    self.assertFalse(self.call("resume")["mismatches"])
                result = self.dispatch(expected=exit_status, cwd=self.framework, env=env)
                summary = json.loads(result.stdout)
                directory = Path(summary["capture_directory"])
                self.assertEqual(directory.parent, self.directory.resolve() / "artifacts")
                events_path = directory / "events.jsonl"
                dispatch, outcome = map(json.loads, events_path.read_text().splitlines())
                self.assertEqual(dispatch["event"], "worker_dispatched")
                self.assertEqual(outcome["event"], "worker_outcome")
                for key in ("dispatch_id", "project_id", "run_id", "assignment_id", "attempt", "claude_session_id"):
                    self.assertEqual(dispatch[key], outcome[key])
                    self.assertEqual(dispatch[key], summary[key])
                self.assertEqual(dispatch["assignment_id"], assignment["id"])
                self.assertEqual(dispatch["attempt"], assignment["attempt"])
                self.assertEqual(dispatch["launcher_cwd"], str(self.framework.resolve()))
                for record in (summary, dispatch, outcome):
                    self.assertEqual(record["worker_role"], "verifier")
                    self.assertEqual(record.get("coordinator_chat_id"), chat)
                self.assertNotIn(summary["claude_session_id"], (original_chat, resumed_chat, root_session))
                self.assertEqual(outcome["exit_status"], exit_status)
                self.assertEqual(outcome["duration_ms"], summary["duration_ms"])
                manifest = self.directory / outcome["invocation_record"]
                self.assertEqual(json.loads(manifest.read_bytes())["dispatch_id"], dispatch["dispatch_id"])
                self.assertEqual(git(self.root, "check-ignore", str(events_path)), str(events_path))
                dispatch_ids.add(dispatch["dispatch_id"])
                conversations.add(dispatch["claude_session_id"])
        self.assertEqual(len(dispatch_ids), 3)
        self.assertEqual(len(conversations), 1)
        self.assertEqual(self.state()["checks"], before["checks"])
        self.assertEqual(len(self.state()["invocations"]), len(before["invocations"]) + 3)
