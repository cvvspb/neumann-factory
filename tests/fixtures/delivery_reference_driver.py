#!/usr/bin/env python3
"""Exercise real offline phases using published reference patches without model calls."""

import argparse
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from evaluation.codex_solver import TargetChecks, json_write
from evaluation.grading import Case


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("attempt-root", "workspace", "brief", "result", "factory"):
        parser.add_argument(f"--{name}", type=Path)
    for name in ("mode", "baseline", "image", "platform"):
        parser.add_argument(f"--{name}", required=True)
    args = parser.parse_args()

    registry = Path(__file__).resolve().parents[2] / "evaluation/cases"
    cases = [Case(path) for path in registry.glob("*/case.json")]
    case, = (case for case in cases if case.target == args.baseline)
    with TargetChecks(args) as checks:
        subprocess.run([sys.executable, str(checks.client)], check=True)
    subprocess.run(["git", "apply", "-"], cwd=args.workspace, input=case.reference, check=True)
    json_write(args.result, {"completion_claim": True, "rescue": False,
                             "runtime": "Deterministic reference fixture"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
