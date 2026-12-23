"""Write a saved run that the Factory modules accept, without running a delivery."""
import hashlib
import json
from pathlib import Path

from neumann_factory.common import digest, encoded
from neumann_factory.project import HELPER_SOURCES, fingerprint_inputs
from neumann_factory.role import RUN_ROLES

SOURCE = Path(__file__).resolve().parents[1]
REVIEW = "8f98e2b0-380b-42bf-8deb-26a781b9db2a"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def seal(record):
    """Return the text of a record with the hash that matches its sections, as if the Factory had saved them."""
    sections = {key: value for key, value in record.items() if key != "sha256"}
    return json.dumps({**sections, "sha256": digest(encoded(sections))})


def write_run(root, *, project, config, base, candidate, phase="complete", agreement="Deliver the change.\n",
              helper=None, reviewed=True, invocations=()):
    """Save a run with passing checks and, if `reviewed`, a passing review. `helper` replaces the recorded helper hashes."""
    def write(name, body):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
        return {"path": name, "sha256": sha256(path)}

    checks = config["checks"]
    pin = {"commit": candidate, "status": "", "dirty_fingerprint": "0" * 64}
    assignment = {"id": 1, "attempt": 1, **write("assignments/001.md", agreement)}
    inputs = [{"role": "framework", "source": name, "path": "inputs/" + name,
               "sha256": helper or sha256(SOURCE / name)} for name in HELPER_SOURCES]
    files = [(item["role"], item["source"], item["sha256"]) for item in inputs]
    fingerprint = fingerprint_inputs(base, [*files, ("agreement", assignment["path"], assignment["sha256"])])
    results = [{"id": check["id"], "check_id": check["id"], "integration": 1, "outcome": "passed", "exit_status": 0,
                "started_at": "recorded", "finished_at": "recorded",
                "command": check["argv"], "cwd": check.get("cwd", "."),
                "timeout_seconds": check.get("timeout_seconds", 300), "before": pin, "after": pin,
                "outputs": [write(f"checks/{check['id']}/{name}", "captured") for name in ("stdout", "stderr")]}
               for check in checks]
    if reviewed:
        folder = f"artifacts/verifier-{REVIEW}"
        output = write(f"{folder}/stdout.jsonl", "captured")
        capture = write(f"{folder}/invocation.json", json.dumps({"capture_outputs": [output]}))
        report = write(f"{folder}/report.json", json.dumps({"verdict": "pass", "omissions": [], "findings": "R1 holds."}))
        invocations = [{"id": REVIEW, "role": "verifier", "integration": 1, "requested": {},
                        "context": {"checks": {check["id"]: check["id"] for check in checks}, "alterations": 0},
                        "settlement": {"outcome": "registered", "capture": capture, "report": report}}, *invocations]
    settings = {"runtime": "codex", "model": "fixture", "effort": "high",
                "sources": dict.fromkeys(("runtime", "model", "effort"), "fixture")}
    write("run.json", seal({
        "run": {"run_id": root.name, "project_id": config["project_id"], "checkout_root": str(project),
                "created_at": "recorded", "updated_at": "recorded", "framework_revision": base,
                "accepted_input_fingerprint": fingerprint, "inputs": inputs, "config": config,
                "starting_commit": base, "candidate": pin, "integration": {"number": 1, "commit": candidate},
                "phase": phase, "assignments": [assignment], "run_repairs": 0,
                "role_settings": dict.fromkeys(RUN_ROLES, settings),
                "history": [{"at": "recorded", "event": "integrate", "reason": "fixture"}]},
        "evidence": {"checks": results, "alterations": []},
        "sessions": {"coordinators": [], "invocations": list(invocations)},
    }))
    return root / "run.json"
