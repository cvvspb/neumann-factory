import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from evaluation import delivery, grading, pilot, runner_resources as resources, runtime_evidence
from evaluation.cases._upstream import django


class ScoredPilotTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.settings = {
            "runtime": "codex-cli fixture",
            "model": "test-model",
            "effort": "high",
            "rate_basis": "fixture rates",
            "rates": {"currency": "USD", "input_per_million": 1,
                      "cached_input_per_million": 0.25, "output_per_million": 2},
        }

    def test_native_resolution_requires_every_named_execution(self):
        case = SimpleNamespace(
            native={"workspace": "/app", "timeout_seconds": 3000}, checks=("fix", "preserve"),
            criteria={"fail_to_pass": ["fix"], "pass_to_pass": ["preserve"]},
            recipe=b"trusted adapter", recipe_argv=["python3", "/case-inputs/recipe"],
            inputs={"tests/test.sh": b"pinned verifier"}, target="a" * 40, manifest={"case": "fixture"},
        )
        proved = {"status": "passed", "executed": True, "evidence": "upstream/raw.txt"}
        results = {
            "checks": {"fix": proved, "preserve": proved},
            "upstream_resolved": True,
            "grading_seconds": 4,
        }

        def fake_docker(case, folder, name, script, mounts, limit, *args, **kwargs):
            self.assertEqual(args[:2], ("/app", case.target))
            self.assertNotIn("git apply", script)
            self.assertEqual(limit, 3000 + resources.SETUP_SECONDS)
            self.assertTrue(kwargs["native"])
            (folder / "upstream/raw.txt").write_text("fixture check execution\n")
            (folder / "grader.stdout").write_text(
                "evaluation:setup-ready\nevaluation:observations " + json.dumps(results) + "\n"
            )
            return {"elapsed_seconds": 6, "exit_code": 0, "timed_out": False}

        with resources.Batch(self.root / "batch") as batch, batch.activate(), patch.object(
            grading, "docker", side_effect=fake_docker
        ):
            passed = grading.grade(case, b"", batch.folder / "pass")
            results["checks"]["preserve"] = proved | {"executed": False}
            missing = grading.grade(case, b"", batch.folder / "missing")
            results["checks"]["preserve"] = proved | {"evidence": "upstream/absent.txt"}
            absent = grading.grade(case, b"", batch.folder / "absent")
            results["checks"]["preserve"] = proved
            results["upstream_resolved"] = False
            unresolved = grading.grade(case, b"", batch.folder / "unresolved")
        self.assertEqual(passed["status"], "passed")
        self.assertEqual(passed["timings"], {"setup_seconds": 2, "grading_seconds": 4})
        self.assertEqual(missing["status"], "ungraded")
        self.assertEqual(missing["group_counts"]["pass_to_pass"], {"passed": 0, "required": 1})
        self.assertEqual(absent["status"], "ungraded")
        self.assertEqual(unresolved["status"], "failed")

    def test_django_observes_exact_failing_subtests_and_rejects_collection_errors(self):
        failure = "test_decimal (forms.Validators)"
        execution = "test_file (forms.Validators)"
        collection = "test_import (forms.Validators)"
        longer = "test_decimal (forms.Validators)wrong"
        separator = "=" * 70 + "\n"
        traceback = "-" * 70 + "\nTraceback (most recent call last):\n"
        fixture = (
            separator + f"FAIL: {failure} [Validator] (value='1')\n" + traceback
            + '  File "/testbed/tests/forms/test_validators.py", line 20, in test_decimal\n'
            + "AssertionError: missing value\n" + separator + f"ERROR: {execution}\n" + traceback
            + '  File "/testbed/tests/forms/test_validators.py", line 30, in test_file\n'
            + "KeyError: 'value'\n" + separator + f"ERROR: {collection}\n" + traceback
            + '  File "/testbed/tests/forms/test_validators.py", line 40, in setUp\n'
            + "ImportError: failed collection\n" + separator + f"FAIL: {longer}\n" + traceback
        )
        observed = django.named_failures(fixture, [failure, execution, collection, "test_missing"])
        self.assertEqual({name: result["status"] for name, result in observed.items()},
                         {failure: "FAIL", execution: "ERROR"})

    def test_freeze_checks_order_review_and_saved_evidence(self):
        fixtures = [{"id": f"case-{i}"} for i in range(6)]
        docs = self.root / "fixtures.json"
        resources.write_json(docs, {"scored_candidates": fixtures, "sources": {}, "scored_platform": "linux/amd64"})
        admissions = []
        definitions = []
        review = {}
        environment = {"codex": self.settings["runtime"], "docker": "fixture", "docker_daemon": "fixture"}
        for item in fixtures:
            case = {"case": item["id"], "image_id": "fixture image"}
            source = self.root / item["id"]
            source.mkdir()
            admissions.append(source)
            definitions.append(SimpleNamespace(manifest=case))
            review[item["id"]] = {"fix": "The baseline performed the operation and reproduced the stated defect."}
            resources.write_json(source / "admission.json", {
                "eligible": True, "case": case, "factory_revision": "factory", "environment": environment,
            })
            resources.write_json(source / "calibration.json", {
                "passed": True, "case": case, "observed_baseline": {"fix": "failed", "preserve": "passed"},
            })
        with patch.object(pilot, "FIXTURES", docs), patch.object(
            pilot, "runtime_environment", return_value=environment
        ):
            with self.assertRaisesRegex(resources.EvaluationError, "six ordered"):
                pilot.create_freeze(self.root, admissions[:-1], review, self.settings, "factory", definitions)
            with self.assertRaisesRegex(resources.EvaluationError, "out-of-order"):
                pilot.create_freeze(self.root, admissions[::-1], review, self.settings, "factory", definitions)
            with self.assertRaisesRegex(resources.EvaluationError, "explain every"):
                pilot.create_freeze(self.root, admissions, review | {"case-0": {}},
                                    self.settings, "factory", definitions)
            pilot.create_freeze(self.root, admissions, review, self.settings, "factory", definitions)
            receipt = pilot.open_freeze(self.root / "freeze.json", "factory")
            self.assertEqual([pin["case"]["case"] for pin in receipt["cases"]], [item["id"] for item in fixtures])
            (admissions[-1] / "calibration.json").write_text("{}\n")
            with self.assertRaisesRegex(resources.EvaluationError, "evidence has changed"):
                pilot.open_freeze(self.root / "freeze.json", "factory")

    def test_suite_checks_all_cases_before_dispatching_either_solver(self):
        for blocked in (None, "case-5"):
            events = []
            cases = [{"id": f"case-{i}", "definition": f"case-{i}", "folder": self.root,
                      "gate": None, "attempts": {}} for i in range(6)]
            solvers = (("standalone", "standalone", None), ("factory-1", "factory", "factory"))
            suite = {"settings": self.settings, "cases": [{"case": name["id"]} for name in cases]}
            output = self.root / ("blocked" if blocked else "ready")
            batch = resources.Batch(output)

            def fake_gate(case, *args):
                events.append(("gated", case))
                return {"eligible": case != blocked}

            def fake_attempt(case, *args):
                self.assertEqual(sum(event == "gated" for event, _ in events), 6)
                events.append(("attempted", case))
                return {"status": "submitted"}

            with batch, patch.object(delivery, "case_gate", side_effect=fake_gate), patch.object(
                delivery, "attempt", side_effect=fake_attempt
            ):
                delivery.dispatch(batch, cases, solvers, 2, delivery.STOCK_DRIVER, self.root,
                                  ["factory"], suite)
            self.assertEqual(sum(event == "attempted" for event, _ in events), 0 if blocked else 12)

    def write_rollout(self, directory, name, model="test-model", effort="high",
                      runtime="fixture", parent=None, usage=True, spawn=False):
        directory.mkdir(parents=True, exist_ok=True)
        prompt = {"id": name, "cli_version": runtime, "parent_thread_id": parent}
        entries = [("session_meta", prompt),
                   ("turn_context", {"model": model, "effort": effort}),
                   ("event_msg", {"type": "task_started", "turn_id": name})]
        if usage:
            for tokens in (10, 20):
                entries.append(("event_msg", {"type": "token_count", "info": {
                    "total_token_usage": {"input_tokens": tokens, "cached_input_tokens": 4, "output_tokens": 9}
                }}))
        if spawn:
            entries.extend([
                ("response_item", {"type": "function_call", "name": "spawn_agent", "call_id": name}),
                ("response_item", {"type": "function_call_output", "call_id": name,
                                   "output": json.dumps({"task_name": "worker"})}),
            ])
        entries.append(("event_msg", {"type": "task_complete", "turn_id": name}))
        (directory / (name + ".jsonl")).write_text("".join(
            json.dumps({"type": kind, "payload": data}) + "\n" for kind, data in entries
        ))

    def test_worker_rollouts_control_match_and_whole_attempt_usage(self):
        runtime_root = self.root / "private-runtime" / "sessions"
        metadata = {"session_id": "coordinator", "runtime": self.settings["runtime"]}
        process = {"exit_code": 0}
        self.write_rollout(runtime_root, "coordinator", spawn=True)
        self.write_rollout(runtime_root, "builder", parent="coordinator", spawn=True)

        def capture(label, process=process):
            folder = self.root / label
            folder.mkdir()
            return runtime_evidence.collect_runtime(
                self.root, folder, metadata, self.settings, "factory", process
            )

        missing = capture("missing")
        self.assertEqual((missing["match_status"], missing["usage_coverage"]), ("unverified", "partial"))
        self.write_rollout(runtime_root, "repair", parent="builder")
        matched = capture("matched")
        self.assertEqual((matched["match_status"], matched["usage_coverage"]), ("matched", "whole_attempt"))
        self.assertEqual(matched["usage"]["input_tokens"], 60)
        self.assertEqual(matched["cost"]["amount"], 0.000105)
        self.assertEqual(matched["cost_coverage"], "whole_attempt")

        self.write_rollout(runtime_root, "observer", parent="coordinator", effort=None, usage=False)
        unknown = capture("unknown")
        self.assertEqual((unknown["match_status"], unknown["usage_coverage"]), ("unverified", "partial"))
        self.assertIsNone(unknown["cost"])
        self.write_rollout(runtime_root, "observer", parent="coordinator", effort="low")
        self.assertEqual(capture("mismatch")["match_status"], "mismatched")
        self.write_rollout(runtime_root, "observer", parent="coordinator", runtime="upgraded")
        self.assertEqual(capture("new-version")["match_status"], "unverified")
        timeout = capture("timeout", {"exit_code": None, "timed_out": True})
        self.assertEqual(timeout["usage_coverage"], "partial")
        self.assertIsNotNone(timeout["usage"])
        self.assertIsNone(timeout["cost"])
        self.assertEqual(timeout["cost_coverage"], "partial")

    def test_pair_separates_uncertain_settings_from_correctness(self):
        standalone = {"mode": "standalone", "status": "timeout", "primary_success": False,
                      "match_status": "unverified", "grade_status": "ungraded"}
        factory = {"mode": "factory", "status": "submitted", "primary_success": True,
                   "match_status": "matched", "grade_status": "passed"}
        result = delivery.paired_results({"standalone": standalone, "factory": factory})
        self.assertEqual(result["delivery_outcome"], "factory_win")
        self.assertEqual(result["pair_outcome"], "incomplete")
        factory["grade_status"] = "ungraded"
        result = delivery.paired_results({"standalone": standalone, "factory": factory})
        self.assertEqual(result["delivery_outcome"], "incomplete")


if __name__ == "__main__":
    unittest.main()
