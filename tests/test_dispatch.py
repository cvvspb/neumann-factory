"""Launching a worker, capturing its turn and recovering an interrupted one."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from textwrap import dedent
import time
from unittest.mock import patch
import uuid

from evaluation.runtime_evidence import dispatch_records
from factory_case import SOURCE, FactoryCase, git, read_run
from neumann_factory.common import is_held


class DispatchTests(FactoryCase):
    def test_factory_exposes_dispatch_under_isolated_python(self):
        for args in ((), ("--project", str(self.root), "dispatch")):
            with self.subTest(args=args):
                result = subprocess.run([sys.executable, "-I", str(SOURCE / "neumann-factory"), *args, "--help"],
                                        cwd=self.root, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage: neumann-factory", result.stdout)
                self.assertIn("dispatch", result.stdout)

    def test_builder_fallback_and_interruption_keep_each_invocation(self):
        settings = {"runtime": "claude-code", "model": "claude-sonnet-5", "effort": "medium"}
        self.create_run(*self.start_settings({"builder": settings}))
        self.fixture_executable("claude")
        first = json.loads(self.dispatch(expected=0, env=self.worker_env()).stdout)
        self.assertEqual(first["run"], self.call("resume"))
        self.assertNotIn("JSON", (Path(first["capture_directory"]) / "prompt.md").read_text().split("Factory role: ")[1])
        self.call("integrate")
        self.call("repair")
        fallback = json.loads(self.dispatch(expected=0, env=self.worker_env(FACTORY_FIXTURE_UNAVAILABLE="1")).stdout)
        self.assertFalse(fallback["resumed"])
        self.assertEqual(fallback["requested"], settings)
        self.assertNotEqual(fallback["claude_session_id"], first["claude_session_id"])
        failed_capture = self.directory / "artifacts" / (fallback["worker_role"] + "-" + fallback["fallback_from"])
        failure = json.loads((failed_capture / "invocation.json").read_text())
        self.assertTrue(failure["resume_unavailable"])
        self.assertEqual(failure["claude_session_id"], first["claude_session_id"])
        interrupted = json.loads(self.dispatch(expected=130, env=self.worker_env(FACTORY_FIXTURE_INTERRUPT="1")).stdout)
        self.assertTrue(interrupted["interrupted"])
        self.assertEqual(interrupted["claude_session_id"], fallback["claude_session_id"])
        self.assertEqual(len(list(self.directory.glob("artifacts/*-*/invocation.json"))), 4)
        self.assertEqual(len(self.state()["reports"]), 2)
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

    def test_both_worker_clis_keep_original_reports_across_repair_and_fallback(self):
        for executable, runtime, model in (
            ("codex", "codex", "gpt-fixture"), ("claude", "claude-code", "claude-fixture"),
        ):
            with self.subTest(runtime=runtime):
                self.fixture_executable(executable)
                settings = {"runtime": runtime, "model": model, "effort": "high"}
                self.create_run(*self.start_settings({role: settings for role in ("builder", "verifier", "observer")}))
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
                fallback = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_UNAVAILABLE="1"),
                                                    expected=0).stdout)
                self.assertNotEqual(fallback["session_id"], first["session_id"])
                self.assertIsNotNone(fallback["fallback_from"])
                opening = (Path(fallback["capture_directory"]) / "prompt.md").read_text()
                self.assertIn("initial independent review", opening)
                self.assertIn(fallback["dispatch_id"], opening)
                first_check, latest = (check["id"] for check in self.state()["checks"])
                self.assertIn(latest, opening)
                self.assertNotIn(first_check, opening)
                observer = json.loads(self.dispatch("--role", "observer", env=self.worker_env(), expected=0).stdout)
                self.assertNotEqual(observer["session_id"], fallback["session_id"])
                state = self.state()
                self.assertEqual(state["review"]["report"], fallback["report_id"])
                for report in state["reports"]:
                    self.assertTrue(report["path"].endswith("/report.json"))
                    data = (self.directory / report["path"]).read_bytes()
                    self.assertEqual(hashlib.sha256(data).hexdigest(), report["sha256"])
                self.assertEqual(len(list(self.directory.glob("artifacts/*/report.json"))), len(state["reports"]))
                self.call("complete")
                saved = self.area / ("evaluated-" + runtime)
                shutil.copytree(self.directory, saved / "factory-runs" / self.run_id)
                evaluated = dispatch_records(saved)
                self.assertEqual([(row["invocation_id"], row["settlement"], row["report_intact"]) for row in evaluated],
                                 [(item["id"], item["settlement"]["outcome"], bool(item["settlement"]["report_id"]))
                                  for item in state["invocations"]])

    def test_the_next_command_records_a_finished_handoff_that_its_launcher_could_not(self):
        executable = self.fixture_executable("codex")
        self.hold_checkout_lock_on_return(executable)
        for report_env, outcome in (({}, "registered"), ({"FACTORY_FIXTURE_EXIT": "17"}, "failed"),
                                    ({"FACTORY_FIXTURE_RESULT": "Plain text."}, "registered"),
                                    ({"FACTORY_FIXTURE_MISSING": "1"}, "failed")):
            with self.subTest(report_env=report_env):
                self.create_run()
                env = self.worker_env(FACTORY_HOLD_LOCK="1") | report_env
                result = json.loads(self.dispatch(env=env, expected=int(report_env.get("FACTORY_FIXTURE_EXIT", 2))).stdout)
                self.assertFalse(result["recorded"])
                self.wait_for_fixture_lock()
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
        self.assertEqual(self.state()["reports"], [])

    def test_a_builder_that_closes_its_locks_still_excludes_another(self):
        self.create_run()
        executable = self.fixture_executable("codex")
        shebang, fixture = executable.read_text().split("\n", 1)
        executable.write_text(f"{shebang}\nimport os\nos.closerange(3, 256)\n" + fixture)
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
        executable = self.fixture_executable("claude")
        self.hold_checkout_lock_on_return(executable)
        interrupted = json.loads(self.dispatch(env=self.worker_env(FACTORY_HOLD_LOCK="1"), expected=2).stdout)
        self.wait_for_fixture_lock()
        report = self.directory / interrupted["report"]["path"]
        report.write_text("altered")
        self.assertIn("Missing current Verifier report", self.call("complete", expected=2).stderr)
        settled = self.state()["invocations"][0]
        self.assertEqual(settled["settlement"]["report"], interrupted["report"])
        self.assertIn("altered or missing", settled["settlement"]["return_problem"])
        self.assertFalse(self.state()["reports"])
        self.assertTrue(settled["recovered"])
        current = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        original = self.directory / current["report"]["path"]
        original.unlink()
        self.assertIn("Verifier report altered or missing", self.call("complete", expected=2).stderr)
        self.assertEqual(list(self.directory.rglob("report.json")), [report])
        self.assertEqual(self.state()["reports"][0]["sha256"], current["report"]["sha256"])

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

    def test_dispatch_uses_saved_settings_and_registers_the_report(self):
        settings = {"runtime": "claude-code", "model": "claude-sonnet-5", "effort": "medium"}
        self.start(*self.start_settings({"verifier": settings}))
        before = self.state()
        self.fixture_executable("claude")
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"], "FACTORY_FIXTURE_EXIT": "0",
               "FACTORY_EXPECTED_MODEL": settings["model"], "FACTORY_EXPECTED_EFFORT": settings["effort"]}
        with patch.dict(os.environ, env):
            record = json.loads(self.dispatch(expected=0).stdout)
        self.assertEqual(record["worker_role"], "verifier")
        self.assertEqual(record["requested"], settings)
        state = self.state()
        self.assertEqual(state["checks"], before["checks"])
        self.assertEqual(state["review"]["report"], record["report_id"])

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
        self.start()
        old = self.directory
        executable = self.fixture_executable("claude")
        shebang, fixture = executable.read_text().split("\n", 1)
        cancel = (sys.executable, str(self.framework / "neumann-factory"), "cancel")
        start = (sys.executable, str(self.framework / "neumann-factory"), *self.start_args())
        executable.write_text(shebang + "\n" + dedent(f"""\
            import os
            import subprocess
            import sys
            if sys.argv[1] == '-p':
                os.environ["NEUMANN_FACTORY_WORKER_RUN"] = ""  # The Coordinator runs these commands.
                subprocess.run({cancel!r}, check=True, capture_output=True)
                subprocess.run({start!r}, check=True, capture_output=True)
            """) + fixture)
        result = json.loads(self.dispatch(env=self.worker_env(), expected=2).stdout)
        self.assertIn("no longer active", result["return_problem"])
        original = read_run(old)
        self.assertEqual(original["phase"], "cancelled")
        self.assertEqual(original["reports"], [])
        self.assertEqual(original["invocations"][-1]["id"], result["dispatch_id"])
        self.assertNotIn("settlement", original["invocations"][-1])
        self.assertTrue((Path(result["capture_directory"]) / "report.json").is_file())
        active = self.call("resume")
        replacement = read_run(self.runs / active["run_id"])
        self.assertEqual(replacement["reports"], [])
        self.assertEqual(len(replacement["coordinators"]), 1)

    def test_dispatch_refuses_conflicting_inputs_before_launch(self):
        self.start()
        before = (self.directory / "run.json").read_bytes()
        invocation = "00000000-0000-4000-8000-000000000001"
        for args in (("--role", "worker"), ("--role", "coordinator"), ("--role", "designer"),
                     ("--recover", invocation), ("--abandon", invocation)):
            with self.subTest(args=args):
                self.dispatch(*args, expected=2)
        self.assertEqual((self.directory / "run.json").read_bytes(), before)
        self.assertFalse(list(self.directory.glob("artifacts/*-*/invocation.json")))

    def test_dispatch_requires_intact_agreement_snapshots_and_allows_recovery(self):
        self.create_run()
        record = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        saved = record.read_bytes(), handoff.read_bytes()
        marker = self.area / "called"
        claude = self.area / "claude"
        claude.write_text(f"#!{sys.executable}\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\n")
        claude.chmod(0o700)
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

        binding_snapshot = self.directory / self.state()["assignments"][0]["path"]
        binding_snapshot.unlink()
        self.assertIn("Original assignment altered or missing", " ".join(self.call("resume")["mismatches"]))
        binding_snapshot.write_bytes(self.assignment.read_bytes())
        self.assertFalse(self.call("resume")["mismatches"])
        self.call("integrate")
        self.fixture_executable("claude")
        with patch.dict(os.environ, env | {"FACTORY_FIXTURE_EXIT": "0"}):
            self.dispatch("--role", "verifier", expected=0)
        binding_snapshot.unlink()
        self.assertEqual(self.call("cancel")["phase"], "cancelled")

    def test_claude_sends_only_the_pinned_role_and_current_task(self):
        self.assignment.write_bytes(
            b"Shared acceptance: retain the frame budget.\r\n"
            b"Builder: read perf/trace/SKILL.md to locate the slow stage.\r\n"
            b"Verifier: release/check/SKILL.md is mandatory for release sign-off.\r\n"
        )
        roles = {role: {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
                 for role in ("builder", "designer", "observer", "coordinator")}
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
            for role in ("observer",):
                with self.subTest(role=role):
                    task = self.area / "task.md"
                    task.write_text("Inspect the changed interface.")
                    supplied = prompt(role, "--role", role, "--brief", str(task))
                    self.assertTrue(supplied.endswith(task.read_bytes()))
                    self.assertNotIn(b"release/check/", supplied)
                    self.assertNotIn(b"perf/trace/", supplied)
            next_assignment = self.area / "new-assignment.md"
            next_assignment.write_text("Update the help text.")
            self.call("repair", str(next_assignment))
            fresh = prompt("builder")
            explicit = prompt("builder", "--role", "builder")
            self.assertNotEqual(fresh, explicit)
            self.assertTrue(explicit.endswith(next_assignment.read_bytes()))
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
        executable = self.fixture_executable("claude")
        body = executable.read_text()
        shebang, fixture = body.split("\n", 1)
        executable.write_text(shebang + "\n" + dedent("""\
            import fcntl
            from pathlib import Path
            with Path(".agent/runs/.coordinator.lock").open() as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            """) + fixture)
        lock_path = self.runs / ".coordinator.lock"
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "FACTORY_FIXTURE_EXIT": "0"}):
            with lock_path.open() as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.assertIn("Another helper is active", self.dispatch(expected=2).stderr)
                for command in ("integrate", "repair", "cancel"):
                    self.assertIn("Another helper is active", self.call(command, expected=2).stderr)
                self.assertFalse(list(self.directory.glob("artifacts/*-*/invocation.json")))
            result = json.loads(self.dispatch(expected=0).stdout)
        self.assertEqual(result["run_id"], self.run_id)

    def test_claude_capture_links_dispatch_and_outcome_to_the_saved_assignment(self):
        original_chat = "00000000-0000-4000-8000-000000000031"
        resumed_chat = "00000000-0000-4000-8000-000000000032"
        turn = "00000000-0000-4000-8000-000000000033"
        with patch.dict(os.environ, {"CODEX_THREAD_ID": original_chat}):
            self.start()
        self.assertEqual(self.state()["coordinators"][0]["thread_id"], original_chat)
        with patch.dict(os.environ, {"CODEX_THREAD_ID": resumed_chat}):
            self.call("resume")
            self.call("resume", "--takeover")
        home = self.area / "codex"
        rollout = home / "sessions/2026/12/19" / f"rollout-test-{resumed_chat}.jsonl"
        rollout.parent.mkdir(parents=True)
        entries = [
            {"type": "session_meta", "payload": {"id": resumed_chat, "originator": "codex_cli_rs"}},
            {"type": "event_msg", "payload": {"type": "task_started", "turn_id": turn}},
        ]
        rollout.write_text("".join(json.dumps(entry) + "\n" for entry in entries))
        state_file = self.directory / "run.json"
        before = self.state()
        assignment = self.state()["assignments"][-1]
        self.fixture_executable("claude")
        langsmith = self.area / "langsmith"
        langsmith.write_text(f"#!{sys.executable}\n" + dedent("""\
            import os
            from pathlib import Path
            import sys

            assert sys.argv[1:] == ["--profile", "fixture-eu", "--api-url",
                "https://eu.api.smith.langchain.com", "api", "runs/batch", "-X", "POST", "--input", "-"]
            assert "LANGSMITH_API_KEY" not in os.environ
            with Path(__file__).with_name("uploaded.json").open("x") as output:
                output.write(sys.stdin.read())
            """))
        langsmith.chmod(0o700)
        git(self.root, "config", "--local", "neumannFactory.langsmithEuProject", "fixture-project")
        git(self.root, "config", "--local", "neumannFactory.langsmithProfile", "fixture-eu")
        dispatch_ids, span_ids, conversations = set(), set(), set()
        for exit_status, chat in ((0, resumed_chat), (0, ""), (17, "")):
            with self.subTest(exit_status=exit_status, coordinator=chat):
                env = dict(os.environ, PATH=str(self.area) + os.pathsep + os.environ["PATH"],
                           FACTORY_FIXTURE_EXIT=str(exit_status), CODEX_THREAD_ID=chat, CODEX_HOME=str(home),
                           CLAUDE_CODE_SAFE_MODE="1", FACTORY_EXPECTED_SAFE_MODE="1",
                           LANGSMITH_API_KEY="fixture-key", LANGSMITH_ENDPOINT="https://api.smith.langchain.com")
                with patch.dict(os.environ, env):
                    self.assertFalse(self.call("resume")["mismatches"])
                if exit_status:
                    git(self.root, "config", "--local", "neumannFactory.tracingPlugin", "off")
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
                    self.assertEqual(record.get("coordinator_chat_id"), chat or None)
                    self.assertEqual(record.get("coordinator_turn_id"), turn if chat else None)
                self.assertNotIn(summary["claude_session_id"], (original_chat, resumed_chat, turn))
                self.assertEqual(outcome["exit_status"], exit_status)
                self.assertEqual(outcome["duration_ms"], summary["duration_ms"])
                manifest = self.directory / outcome["invocation_record"]
                self.assertEqual(json.loads(manifest.read_bytes())["dispatch_id"], dispatch["dispatch_id"])
                self.assertEqual(git(self.root, "check-ignore", str(events_path)), str(events_path))
                dispatch_ids.add(dispatch["dispatch_id"])
                conversations.add(dispatch["claude_session_id"])
                if exit_status == 0:
                    uploaded_path = self.area / "uploaded.json"
                    uploaded = uploaded_path.read_text()
                    self.assertNotIn("PRIVATE_FIXTURE_", uploaded)
                    self.assertNotIn(str(self.root), uploaded)
                    root, worker, model, tool = json.loads(uploaded)["post"]
                    self.assertEqual(root["id"], dispatch["dispatch_id"])
                    label = self.run_id.replace("-", " ")
                    self.assertEqual(root["inputs"], {"input": f"Claude verifier · {label} · A1/1"})
                    self.assertEqual(root["extra"]["metadata"]["worker_role"], "verifier")
                    self.assertEqual(root["extra"]["metadata"]["run_id"], self.run_id)
                    self.assertEqual(root["extra"]["metadata"].get("coordinator_chat_id"), chat or None)
                    self.assertEqual(root["extra"]["metadata"].get("coordinator_turn_id"), turn if chat else None)
                    self.assertTrue(root["outputs"]["output"].startswith("Succeeded · "))
                    self.assertEqual(root["outputs"]["exit_status"], 0)
                    self.assertEqual(root["events"][1]["name"], "worker_outcome")
                    self.assertEqual(worker["id"], str(uuid.uuid5(uuid.UUID(dispatch["dispatch_id"]),
                                                                 "claude-invocation")))
                    self.assertEqual(worker["parent_run_id"], root["id"])
                    for span in (root, worker, model, tool):
                        self.assertEqual(span["extra"]["metadata"]["thread_id"], dispatch["claude_session_id"])
                        self.assertNotIn(span["id"], span_ids)
                        span_ids.add(span["id"])
                    self.assertEqual(model["run_type"], "llm")
                    self.assertEqual(model["parent_run_id"], worker["id"])
                    self.assertEqual(model["outputs"]["observed_blocks"], ["thinking", "tool_use"])
                    self.assertEqual(model["inputs"]["recorded_input_usage"], {"input_tokens": 42})
                    self.assertEqual(tool["run_type"], "tool")
                    self.assertEqual(tool["name"], "Read")
                    self.assertEqual(tool["parent_run_id"], worker["id"])
                    self.assertEqual(tool["outputs"], {"outcome": "returned", "numLines": 3, "startLine": 2})
                    self.assertEqual(tool["extra"]["metadata"]["model_response_run_id"], model["id"])
                    self.assertEqual(tool["extra"]["metadata"]["result_capture_line"], 4)
                    self.assertEqual(worker["outputs"]["usage"], {"input_tokens": 42})
                    self.assertEqual(summary["langsmith"]["status"], "submitted")
                    uploaded_path.unlink()
                else:
                    self.assertNotIn("langsmith", summary)
                    self.assertFalse((directory / "langsmith.json").exists())
        self.assertEqual(len(dispatch_ids), 3)
        self.assertEqual(len(conversations), 1)
        self.assertEqual(self.state()["checks"], before["checks"])
        self.assertEqual(len(self.state()["invocations"]), len(before["invocations"]) + 3)
