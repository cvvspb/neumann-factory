#!/bin/bash
# Grade with the pinned SWE-bench recipe. The agent's changes are already in the checkout.
set -u
mkdir -p /logs/verifier/upstream
echo 0 > /logs/verifier/reward.txt
ln -sfn /tests /case-inputs
ln -sfn /logs/verifier/upstream /case-evidence
: > /submission.patch
cd /testbed
/opt/miniconda3/bin/python /tests/grade_django.py | tee /logs/verifier/observations.txt
/opt/miniconda3/bin/python - <<'P'
import json
result = json.loads(open("/logs/verifier/observations.txt").read().split("evaluation:observations ", 1)[1])
checks = result.get("checks")
passed = (
    result["upstream_resolved"] and "error" not in result
    and bool(checks) and all(check.get("status") == "passed" for check in checks.values())
)
open("/logs/verifier/reward.txt", "w").write(f"{int(passed)}\n")
P
