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
TESTS = ROOT / "tests"
JOBS = max(1, (os.cpu_count() or 2) // 2)  # More makes the time limits inside the tests fire under load.


def modules():
    """Map each module that unittest discovery would load to its file, by its name under tests/."""
    found = {}
    for path in TESTS.rglob("test*.py"):
        name = path.relative_to(TESTS).with_suffix("")
        if all((TESTS / folder / "__init__.py").is_file() for folder in name.parents[:-1]):
            found[".".join(name.parts)] = path
    return found


def run(name):
    """Run one module by name. Before Python 3.12 unittest accepts a module without tests."""
    started = time.monotonic()
    result = subprocess.run([sys.executable, "-m", "unittest", "-v", name], cwd=ROOT,
                            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(TESTS)},
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    passed = result.returncode == 0 and re.search(rb"^Ran [1-9]", result.stdout, re.MULTILINE)
    return name, passed, result.stdout, time.monotonic() - started


def main(selected):
    found = modules()
    unknown = sorted(set(selected) - found.keys())
    if unknown or not found:
        sys.exit("No such test module: " + ", ".join(unknown) if unknown else "No test modules found.")
    # Starting with the largest keeps a slow module from finishing alone at the end.
    names = sorted(set(selected) or found, key=lambda name: -found[name].stat().st_size)
    failed = []
    with ThreadPoolExecutor(JOBS) as pool:
        for finished in as_completed([pool.submit(run, name) for name in names]):
            name, passed, output, seconds = finished.result()
            sys.stdout.buffer.write(output)
            print(f"{name}: {'passed' if passed else 'FAILED'} in {seconds:.0f}s\n", flush=True)
            if not passed:
                failed.append(name)
    print(f"{len(names) - len(failed)} of {len(names)} test modules passed.")
    return "Failed: " + ", ".join(sorted(failed)) if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
