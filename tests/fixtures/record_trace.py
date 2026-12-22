"""A test-only installed executable implementing the public observation protocol."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

event = json.load(sys.stdin)
assert len(sys.argv) == 1
assert Path.cwd() == Path(os.environ["TRACE_FIXTURE_PROJECT"]).resolve()
log = Path(__file__).with_name("observations.jsonl")
with log.open("a") as out:
    print(json.dumps(event), file=out)
if event["event"] == os.environ.get("TRACE_FIXTURE_FAIL"):
    sys.exit(23)
if event["event"] == os.environ.get("TRACE_FIXTURE_TIMEOUT"):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    Path(__file__).with_name("callback-child").write_text(str(child.pid))
    time.sleep(30)
