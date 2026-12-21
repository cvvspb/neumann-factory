#!/usr/bin/env python3
"""Run every test module in its own process, several at a time.

Pass module names such as `test_run` to run only those. Each module prints its
output when it finishes. The exit status is 0 only if every module runs at least
one test and passes.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
JOBS = max(1, (os.cpu_count() or 2) // 2)  # More makes the time limits inside the tests fire under load.


def run(path):
    """Run one module through unittest discovery. Before Python 3.12 that accepts a module without tests."""
    started = time.monotonic()
    result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", path.name, "-v"],
                            cwd=ROOT, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    passed = result.returncode == 0 and re.search(rb"^Ran [1-9]", result.stdout, re.MULTILINE)
    return path, passed, result.stdout, time.monotonic() - started


def main(names):
    found = {path.stem: path for path in (ROOT / "tests").glob("test*.py")}
    unknown = sorted(set(names) - found.keys())
    if unknown or not found:
        sys.exit("No such test module: " + ", ".join(unknown) if unknown else "No test modules found.")
    # Starting with the largest keeps a slow module from finishing alone at the end.
    paths = sorted((found[name] for name in set(names) or found), key=lambda path: -path.stat().st_size)
    failed = []
    with ThreadPoolExecutor(JOBS) as pool:
        for finished in as_completed([pool.submit(run, path) for path in paths]):
            path, passed, output, seconds = finished.result()
            sys.stdout.buffer.write(output)
            print(f"{path.stem}: {'passed' if passed else 'FAILED'} in {seconds:.0f}s\n", flush=True)
            if not passed:
                failed.append(path.stem)
    print(f"{len(paths) - len(failed)} of {len(paths)} test modules passed.")
    return "Failed: " + ", ".join(sorted(failed)) if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
