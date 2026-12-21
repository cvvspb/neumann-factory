"""Write a saved run that the Factory modules accept, without running a delivery."""
import hashlib
import json
from pathlib import Path

from neumann_factory.project import HELPER_SOURCES, fingerprint_inputs
from neumann_factory.role import RUN_ROLES

SOURCE = Path(__file__).resolve().parents[1]
REVIEW = "8f98e2b0-380b-42bf-8deb-26a781b9db2a"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_run(root, *, project, config, base, candidate, phase="complete", agreement="Deliver the change.\n",
              helper=None, reports=None, invocations=()):
    """Save a passing run. `helper` replaces the recorded helper hashes and `reports` the review."""
    def write(name, body):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
        return {"path": name, "sha256": sha256(path)}

    checks, names = config["checks"], [check["id"] for check in config["checks"]]
    pin = {"commit": candidate, "status": "", "dirty_fingerprint": "0" * 64}
    assignment = {"id": 1, "attempt": 1, **write("assignments/001.md", agreement)}
    inputs = [{"role": "framework", "source": name, "path": "inputs/" + name,
               "sha256": helper or sha256(SOURCE / name)} for name in HELPER_SOURCES]
    files = [(item["role"], item["source"], item["sha256"]) for item in inputs]
    fingerprint = fingerprint_inputs(base, [*files, ("agreement", assignment["path"], assignment["sha256"])])
    attempt = {"assignment_id": 1, "attempt": 1}
    results = [{"id": check["id"], "check_id": check["id"], "outcome": "passed", "exit_status": 0,
                "eligible": True, "started_at": "recorded", "finished_at": "recorded", "pid": 1,
                "command": check["argv"], "cwd": check.get("cwd", "."),
                "timeout_seconds": check.get("timeout_seconds", 300), "before": pin, "after": pin,
                "outputs": [write(f"checks/{check['id']}/{name}", "captured") for name in ("stdout", "stderr")],
                "accepted_input_fingerprint": fingerprint, "required_check_ids": names, **attempt}
               for check in checks]
    if reports is None:
        folder = f"artifacts/verifier-{REVIEW}"
        output = write(f"{folder}/stdout.jsonl", "captured")
        manifest = write(f"{folder}/invocation.json", json.dumps({"capture_outputs": [output]}))
        reports = [{
            "id": "review", "kind": "verifier", "invocation_id": REVIEW, **attempt, "capture": [manifest, output],
            "review_context": {"candidate": pin, "integration": 1, "accepted_input_fingerprint": fingerprint,
                               "checks": {name: name for name in names}},
            **write(f"{folder}/report.json", json.dumps({
                "review_id": REVIEW, "verdict": "pass", "candidate_commit": candidate,
                "accepted_input_fingerprint": fingerprint, "required_check_ids": names, "evidence_ids": names,
                "requirement_references": ["R1"], "omissions": []})),
        }]
        invocations = [{"id": REVIEW, "role": "verifier", "context": {}, "requested": {}, "settlement": {
            "outcome": "registered", "report_id": "review"}}, *invocations]
    settings = {"runtime": "codex", "model": "fixture", "effort": "high",
                "sources": dict.fromkeys(("runtime", "model", "effort"), "fixture")}
    write("run.json", json.dumps({
        "run": {"run_id": root.name, "project_id": config["project_id"], "checkout_root": str(project),
                "created_at": "recorded", "updated_at": "recorded", "framework_revision": base,
                "accepted_input_fingerprint": fingerprint, "inputs": inputs, "config": config,
                "required_check_ids": sorted(names), "starting_commit": base, "candidate": pin,
                "phase": phase, "assignments": [assignment], "run_repairs": 0,
                "role_settings": dict.fromkeys(RUN_ROLES, settings),
                "history": [{"at": "recorded", "event": "integrate", "reason": "fixture"}]},
        "evidence": {"checks": results, "reports": reports, "review": {
            "pending": None, "report": next((item["id"] for item in reports if item["kind"] == "verifier"), None)}},
        "sessions": {"coordinators": [], "invocations": list(invocations)},
    }))
    return root / "run.json"
