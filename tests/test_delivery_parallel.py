from contextlib import ExitStack, redirect_stderr, redirect_stdout
from io import StringIO
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from evaluation import delivery, runner_resources as resources


class BatchDispatchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="delivery-batch-test-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.output = self.root / "batch"
        self.commit = "a" * 40
        self.active = self.peak = 0
        self.lock = threading.Lock()

    def definition(self, path):
        name = path.parent.name
        return SimpleNamespace(id=name, title=name, public_check=b"check", manifest={
            "target_commit": name, "image_id": name, "platform": "fixture",
        })

    def enter(self):
        with self.lock:
            self.active += 1
            self.peak = max(self.peak, self.active)

    def leave(self):
        with self.lock:
            self.active -= 1

    def gate_result(self, started, *, eligible=True):
        return {"error": None if eligible else "Test calibration failed.", "exclusion": None,
                "eligible": eligible, "calibration": {"passed": eligible},
                "start_monotonic": started, "end_monotonic": time.monotonic()}

    def attempt_result(self, folder, mode, commit, *, status="submitted"):
        success = status == "submitted"
        result = {"mode": mode, "factory_revision": commit, "status": status,
                  "grade_status": "passed" if success else "ungraded", "grade_error": None,
                  "driver": {}, "errors": [], "primary_success": success, "rescue": False,
                  "false_completion": False, "completion_claim": success, "cost": None,
                  "available_usage": None, "process": {"elapsed_seconds": 1.0}}
        folder.mkdir()
        resources.write_json(folder / "attempt.json", result)
        return result

    def compare(self, case_ids, gate, attempt, *extra):
        argv = ["delivery.py", "compare", str(self.output), "--driver", str(delivery.STOCK_DRIVER),
                "--factory-repo", str(self.root), "--factory-revision", self.commit]
        for case_id in case_ids:
            argv.extend(("--case", case_id))
        with ExitStack() as stack:
            for context in (
                patch.object(sys, "argv", argv + list(extra)),
                patch.object(delivery, "Case", self.definition),
                patch.object(delivery, "resolve_factories", return_value=[self.commit]),
                patch.object(delivery, "case_gate", gate),
                patch.object(delivery, "attempt", attempt),
                patch.object(resources.Batch, "containers", return_value=[]),
                redirect_stdout(StringIO()),
                redirect_stderr(StringIO()),
            ):
                stack.enter_context(context)
            code = delivery.main()
        result = resources.read_json(self.output / "batch.json")
        self.assertEqual(result["cleanup"], "complete")
        self.assertFalse((self.output / ".scratch").exists())
        return code, result

    def test_ready_case_can_fill_a_free_slot_with_two_configured_jobs(self):
        config = self.root / "config.json"
        resources.write_json(config, {"jobs": 2})
        both_gating = threading.Barrier(2)
        first_running = threading.Event()
        second_case_running = threading.Event()
        intervals = {}

        def gate(case, *_):
            self.enter()
            started = time.monotonic()
            both_gating.wait(timeout=5)
            if case.id == "second":
                self.assertTrue(first_running.wait(timeout=5))
            self.leave()
            return self.gate_result(started)

        def attempt(case, folder, driver, mode, repo, commit):
            self.enter()
            started = time.monotonic()
            if (case.id, mode) == ("first", "standalone"):
                first_running.set()
                self.assertTrue(second_case_running.wait(timeout=5))
            if case.id == "second":
                second_case_running.set()
            intervals[case.id, mode] = (started, time.monotonic())
            self.leave()
            return self.attempt_result(folder, mode, commit)

        code, result = self.compare(["first", "second"], gate, attempt, "--config", str(config))
        self.assertEqual(code, 0)
        self.assertEqual(self.peak, 2)
        self.assertEqual((result["jobs"], result["jobs_source"]), (2, "configuration"))
        self.assertEqual([case["case_id"] for case in result["cases"]], ["first", "second"])
        self.assertLess(intervals["first", "factory"][1], intervals["second", "standalone"][0])
        self.assertLess(intervals["second", "standalone"][0], intervals["first", "standalone"][1])
        for case in result["cases"]:
            self.assertTrue((self.output / case["comparison"]).is_file())
            self.assertTrue(all(solver["primary_success"] and (self.output / solver["attempt"]).is_file()
                                for solver in case["solvers"]))

    def test_serial_override_and_failed_calibration_stays_local(self):
        starts = []
        config = self.root / "config.json"
        resources.write_json(config, {"jobs": 3})

        def gate(case, *_):
            self.enter()
            started = time.monotonic()
            starts.append((case.id, "gate"))
            self.leave()
            return self.gate_result(started, eligible=case.id == "eligible")

        def attempt(case, folder, driver, mode, repo, commit):
            self.enter()
            starts.append((case.id, mode))
            self.leave()
            return self.attempt_result(folder, mode, commit)

        code, result = self.compare(["broken", "eligible"], gate, attempt,
                                    "--config", str(config), "--jobs", "1")
        self.assertEqual(code, 2)
        self.assertEqual(self.peak, 1)
        self.assertEqual((result["jobs"], result["jobs_source"]), (1, "override"))
        self.assertEqual(starts, [("broken", "gate"), ("eligible", "gate"),
                                  ("eligible", "standalone"), ("eligible", "factory")])
        self.assertEqual([case["status"] for case in result["cases"]], ["ungraded", "graded"])

    def test_default_allows_five_concurrent_jobs(self):
        concurrent = threading.Barrier(5)

        def gate(*_):
            self.enter()
            started = time.monotonic()
            concurrent.wait(timeout=5)
            self.leave()
            return self.gate_result(started)

        def attempt(case, folder, driver, mode, repo, commit):
            return self.attempt_result(folder, mode, commit)

        code, result = self.compare(["first", "second", "third", "fourth", "fifth"], gate, attempt)
        self.assertEqual(code, 0)
        self.assertEqual(self.peak, 5)
        self.assertEqual((result["jobs"], result["jobs_source"]), (5, "configuration"))

    def test_interrupt_withdraws_queued_work_and_preserves_completed_attempt(self):
        first_complete = threading.Event()
        first_factory_active = threading.Event()

        def gate(case, *_):
            started = time.monotonic()
            if case.id == "second":
                self.assertTrue(first_complete.wait(timeout=5))
            return self.gate_result(started)

        def attempt(case, folder, driver, mode, repo, commit):
            batch = resources.ACTIVE_BATCH.get()
            if (case.id, mode) == ("first", "standalone"):
                result = self.attempt_result(folder, mode, commit)
                first_complete.set()
                return result
            if case.id == "first":
                first_factory_active.set()
                deadline = time.monotonic() + 5
                while not batch.interrupted and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertEqual(batch.interrupted, signal.SIGTERM)
            else:
                self.assertEqual(mode, "standalone", "Queued attempt started")
                self.assertTrue(first_factory_active.wait(timeout=5))
                os.kill(os.getpid(), signal.SIGTERM)
            return self.attempt_result(folder, mode, commit, status="interrupted")

        code, result = self.compare(["first", "second"], gate, attempt, "--jobs", "2")
        self.assertEqual(code, 128 + signal.SIGTERM)
        self.assertTrue(result["interrupted"])
        self.assertEqual([case["status"] for case in result["cases"]], ["incomplete"] * 2)
        first, second = result["cases"]
        self.assertTrue(first["solvers"][0]["primary_success"])
        self.assertIsNone(second["solvers"][1]["attempt"])
        for solver in (first["solvers"][1], second["solvers"][0]):
            self.assertEqual(solver["status"], "interrupted")
            self.assertFalse(solver["primary_success"])


class BatchCleanupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="delivery-cleanup-test-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.batch_path = self.root / "abandoned"

    def test_recovery_refuses_active_batch_and_targets_only_stopped_batch(self):
        with resources.Batch(self.batch_path) as stopped:
            (stopped.folder / "saved.txt").write_text("keep evidence")
            (stopped.scratch / "leftover.txt").write_text("temporary")
        containers = {stopped.id: {"1" * 64}}
        with resources.Batch(self.root / "other") as other:
            containers[other.id] = {"2" * 64}

            def docker(argv, **_):
                if argv[1] == "ps":
                    label = argv[-1]
                    self.assertEqual(label, "label=" + resources.docker_owner(stopped.id))
                    return subprocess.CompletedProcess(argv, 0, "\n".join(containers[stopped.id]), "")
                self.assertEqual(argv, ["docker", "rm", "--force", "1" * 64])
                containers[stopped.id].remove(argv[-1])
                return subprocess.CompletedProcess(argv, 0, b"", b"")

            with patch.object(resources.subprocess, "run", docker):
                with self.assertRaisesRegex(resources.EvaluationError, "active"):
                    with resources.Batch(other.folder, recover=True):
                        self.fail("Active batch could be reopened")
                for _ in range(2):
                    with resources.Batch(self.batch_path, recover=True) as recovery:
                        result = recovery.cleanup()
                        self.assertEqual(result["status"], "complete")
            self.assertEqual(containers, {stopped.id: set(), other.id: {"2" * 64}})
            self.assertTrue(other.scratch.is_dir())
        self.assertFalse(stopped.scratch.exists())
        self.assertEqual((stopped.folder / "saved.txt").read_text(), "keep evidence")

    def test_docker_outage_leaves_scratch_for_retry(self):
        with resources.Batch(self.batch_path) as batch:
            (batch.scratch / "leftover").touch()
            with patch.object(batch, "containers", side_effect=OSError("Docker unavailable")):
                result = batch.cleanup()
            self.assertEqual(result["status"], "pending")
            self.assertIsNone(result["containers_remaining"])
            self.assertTrue(result["scratch_retained"])
        with resources.Batch(self.batch_path, recover=True) as batch:
            with patch.object(batch, "containers", return_value=[]):
                self.assertEqual(batch.cleanup()["status"], "complete")
        self.assertFalse(batch.scratch.exists())

    def test_recovery_preserves_unknown_live_group_and_does_not_signal_it(self):
        with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"],
                              start_new_session=True) as process:
            try:
                with resources.Batch(self.batch_path) as batch:
                    (batch.groups / str(process.pid)).touch()
                with resources.Batch(self.batch_path, recover=True) as recovery:
                    with patch.object(recovery, "containers") as containers:
                        result = recovery.cleanup()
                    containers.assert_not_called()
                    self.assertIn("stopped worker groups", result["error"])
                    self.assertTrue(result["scratch_retained"])
                    self.assertIsNone(process.poll())
            finally:
                process.kill()
        with resources.Batch(self.batch_path, recover=True) as recovery:
            with patch.object(recovery, "containers", return_value=[]):
                self.assertEqual(recovery.cleanup()["status"], "complete")

    def test_exit_and_timeout_allow_scratch_cleanup(self):
        commands = [("failure", "raise SystemExit(9)", 3), ("timeout", "import time; time.sleep(30)", 0.1)]
        for name, command, seconds in commands:
            with self.subTest(name=name):
                with resources.Batch(self.root / name) as batch, batch.activate():
                    (batch.scratch / "workspace").mkdir()
                    process = resources.capture([sys.executable, "-c", command],
                                                batch.folder, "driver", seconds)
                    if name == "timeout":
                        self.assertTrue(process["timed_out"])
                    else:
                        self.assertEqual(process["exit_code"], 9)
                    with patch.object(batch, "containers", return_value=[]):
                        self.assertEqual(batch.cleanup()["status"], "complete")
                self.assertFalse(batch.scratch.exists())
                self.assertTrue((batch.folder / "driver.stderr").is_file())

    def test_catchable_signal_stops_real_worker_and_cleans_scratch(self):
        ready = self.root / "ready"
        script = """
from pathlib import Path
import sys
from unittest.mock import patch
from evaluation import runner_resources as resources

batch_path, ready = map(Path, sys.argv[1:])
with resources.Batch(batch_path) as batch, batch.handle_signals(), batch.activate():
    child = "import time; from pathlib import Path; Path({!r}).write_text('started'); time.sleep(30)"
    result = resources.capture([sys.executable, "-c", child.format(str(ready))],
                               batch_path, "worker", 30)
    resources.write_json(batch_path / "worker.json", result)
    with patch.object(batch, "containers", return_value=[]):
        batch.cleanup()
"""
        with subprocess.Popen([sys.executable, "-c", script, str(self.batch_path), str(ready)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as runner:
            try:
                deadline = time.monotonic() + 5
                while not ready.is_file() and runner.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertTrue(ready.is_file())
                runner.send_signal(signal.SIGTERM)
                _, stderr = runner.communicate(timeout=5)
                self.assertEqual(runner.returncode, 0, stderr.decode())
            finally:
                if runner.poll() is None:
                    runner.kill()
        result = resources.read_json(self.batch_path / "worker.json")
        self.assertTrue(result["interrupted"])
        self.assertFalse((self.batch_path / ".scratch").exists())
