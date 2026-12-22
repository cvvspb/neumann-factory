"""Shared process, file and Git helpers."""
import os
import signal
import subprocess
import sys
import time
import unittest

from neumann_factory.common import stop_group


class StopGroupTests(unittest.TestCase):
    def test_an_exited_worker_awaiting_collection_counts_as_stopped(self):
        with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True) as process:
            os.killpg(process.pid, signal.SIGKILL)
            os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOWAIT)
            stop_group(process)
        self.assertEqual(process.returncode, -signal.SIGKILL)

    def test_a_worker_that_ignores_termination_is_killed(self):
        script = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(flush=True); time.sleep(30)"
        with subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, start_new_session=True) as process:
            process.stdout.readline()
            started = time.monotonic()
            stop_group(process)
        self.assertEqual(process.returncode, -signal.SIGKILL)
        self.assertLess(time.monotonic() - started, 10)


if __name__ == "__main__":
    unittest.main()
