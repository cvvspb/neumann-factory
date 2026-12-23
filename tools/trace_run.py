#!/usr/bin/env python3
"""Print the trace of a finished run as JSON, without prompts, responses, tool arguments or results."""
import os
import sys

if __name__ == "__main__":
    FACTORY = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    # Python can search the Factory folder and tools/, by any spelling of their paths. Drop both, so that a stray file
    # there cannot replace a standard-library module. neumann-factory and tools/land.py have the same lines.
    OWN = [folder for folder in (FACTORY, os.path.join(FACTORY, "tools")) if os.path.isdir(folder)]
    sys.path[:] = [entry for entry in sys.path if not os.path.isdir(entry or ".")
                   or not any(os.path.samefile(entry or ".", folder) for folder in OWN)]

import argparse
import json
from pathlib import Path

if __name__ == "__main__":
    # -B prevents writes only. A same-size checkout within a second can leave stale .pyc files.
    sys.dont_write_bytecode = True
    sys.pycache_prefix = os.devnull
    # Load the package beside this folder and nothing else from the checkout.
    sys.path.insert(0, FACTORY)
    import neumann_factory
    sys.path.remove(FACTORY)

from neumann_factory import tracing
from neumann_factory.common import Refused, explain
from neumann_factory.run import Run

PROBLEMS = (Refused, OSError, ValueError, KeyError, TypeError, AttributeError, IndexError)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("run", type=Path, metavar="RUN_DIRECTORY", help="A finished run in its checkout or in an archive.")
    parser.add_argument("--langsmith", action="store_true",
                        help="Also upload the trace to the EU LangSmith project that the project's checkout configures.")
    args = parser.parse_args()
    try:
        run = Run.inspect(args.run)
        trace = tracing.build(run)
    except PROBLEMS as error:
        print("No trace: " + (explain(error) or repr(error)), file=sys.stderr)
        return 2
    print(json.dumps(trace, indent=2), flush=True)
    if args.langsmith:
        try:
            link = tracing.upload(run, trace)
        except PROBLEMS as error:
            print("Not uploaded: " + (explain(error) or repr(error)), file=sys.stderr)
            return 1
        print("Uploaded to LangSmith: " + (link or f"trace {trace['id']}. LangSmith gave no link yet."), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
