import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import UUID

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

    def make_case(self, name):
        case = SimpleNamespace(
            id=name, target="a" * 40, reference=b"fixture reference",
            public_check=b'{"argv":["python3", "-V"]}',
            native={"workspace": "/app"}, recipe_argv=["python3", "/case-inputs/recipe"],
            checks=("fix", "preserve"), criteria={"fail_to_pass": ["fix"], "pass_to_pass": ["preserve"]},
            baseline=None,
        )
        case.manifest = {
            "case": name, "platform": "linux/amd64", "image_pin": "registry/image@sha256:fixture",
            "reference_patch_sha256": grading.sha256(case.reference),
            "public_check_sha256": grading.sha256(case.public_check),
        }
        return case

    def docker_command(self, case):
        return ["docker", "run", "--platform", case.manifest["platform"], "--network", "none"]

    def process(self, argv):
        return {"argv": argv, "exit_code": 0, "timed_out": False, "error": None,
                "dispatch_monotonic": 1, "end_monotonic": 7, "elapsed_seconds": 6}

    def write_replay(self, folder, case, resolved):
        verifier = folder / "upstream" / "verifier"
        verifier.mkdir(parents=True)
        status = "passed" if resolved else "failed"
        vector = {"fix": status, "preserve": "passed"}
        checks = {
            name: {"status": result, "upstream_status": result.upper(), "executed": True,
                   "evidence": "upstream/verifier/output.json"}
            for name, result in vector.items()
        }
        commands = [["/bin/bash", "/tests/test.sh"]]
        if resolved:
            commands.insert(0, ["git", "apply", "/submission.patch"])
            (folder / "upstream/patch-apply.txt").write_text("Applied fixture patch.\n")
        evidence = {
            "commands": commands, "output": "upstream/test-output.txt",
            "verifier": "upstream/verifier", "exit_code": 0 if resolved else 1,
        }
        observations = {"checks": checks, "upstream_resolved": resolved,
                        "evidence": evidence, "grading_seconds": 4}
        (folder / "grader.stdout").write_text(
            "evaluation:setup-ready\nevaluation:observations " + json.dumps(observations) + "\n"
        )
        (folder / "grader.stderr").touch()
        (folder / "upstream/test-output.txt").write_text("RESULT: " + status.upper() + "\n")
        (verifier / "reward.txt").write_text("1\n" if resolved else "0\n")
        (verifier / "run-script-stdout.txt").write_text("Fixture named test execution.\n")
        (verifier / "run-script-stderr.txt").touch()
        resources.write_json(verifier / "output.json", {
            "tests": [{"name": name, "status": check.upper()} for name, check in vector.items()],
        })
        timings = {"setup_seconds": 2, "grading_seconds": 4}
        resources.write_json(folder / "grade.json", {
            "case": case.manifest, "status": status, "classification": status, "error": None,
            "submission_sha256": grading.sha256(case.reference if resolved else b""),
            "upstream_resolved": resolved, "checks": checks, "upstream_evidence": evidence, "timings": timings,
            "criteria": {"fail_to_pass": status, "pass_to_pass": "passed"},
            "process": self.process([*self.docker_command(case), case.manifest["image_pin"],
                                     "delivery-evaluation", "/app", case.target, *case.recipe_argv]),
        })
        return vector, timings

    def write_probe(self, folder, case, mode, *, names=()):
        folder.mkdir(parents=True)
        root = folder / "attempt-root"
        workspace = root / "workspace"
        probe = root / "test-command" / "probe.py"
        argv = ["codex_solver.py", "--mode", mode, "--workspace", str(workspace),
                "--attempt-root", str(root), "--baseline", case.target, "--image", case.manifest["image_pin"],
                "--platform", case.manifest["platform"], "--probe-config", str(root / "isolation-probe.json")]
        if mode == "factory":
            argv.extend(["--factory", str(root / "factory")])
        argv.append("--runtime-preflight" if names else "--preflight")
        process = self.process(argv)
        resources.write_json(folder / "prepare.json", {
            **self.process([*self.docker_command(case), case.manifest["image_pin"], "delivery-evaluation", case.target]),
            "head": case.target, "clean": True, "reachable_commits": 1, "remotes": [],
        })
        for log in ("driver.stderr", "prepare.stdout", "prepare.stderr"):
            (folder / log).touch()
        nonce = "a" * 32
        result = {"error": None, "runtime": self.settings["runtime"], "probe_nonce": nonce,
                  "isolation_probe_passed": True, "public_check_passed": True, "process": process}
        relay_output = runtime_evidence.PUBLIC_ISOLATION + "\nFixture public check output.\n"
        checks = folder / "public-checks"
        checks.mkdir()
        for index in range(len(names) or 1):
            request = UUID(int=index + 20).hex
            resources.write_json(checks / (request + ".json"), {
                "status": 0, "output": relay_output, "timed_out": False, "start_monotonic": 2, "end_monotonic": 3,
                "argv": [*self.docker_command(case), "--read-only", *resources.bind(workspace, "/workspace"),
                         "--tmpfs", "/app", "--tmpfs", "/testbed", "--entrypoint", "/bin/sh",
                         case.manifest["image_pin"], "-eu", "-c", runtime_evidence.PUBLIC_RELAY_SCRIPT,
                         "public-check", *json.loads(case.public_check)["argv"]],
            })
        stdout = "brief readable; public network and private paths unavailable\n"
        if names:
            runtime_root = root / "private-runtime" / "sessions"
            root_id = str(UUID(int=1))
            for index, role in enumerate(names):
                name = str(UUID(int=index + 1))
                request = UUID(int=index + 20).hex
                children = [{"agent_id": str(UUID(int=i + 1))} for i in range(1, len(names))] if index == 0 else []
                self.write_rollout(runtime_root, name, parent=root_id if index else None, role=role,
                                   spawn=children, probe=(probe, nonce, request))
            result.update(session_id=root_id, requested_model=self.settings["model"],
                          requested_effort=self.settings["effort"])
            evidence = runtime_evidence.collect_runtime(root, folder, result, self.settings, mode, process)
            self.assertTrue(runtime_evidence.evidence_ready(evidence, mode))
            result["runtime_evidence"] = evidence
            stdout += json.dumps({"type": "thread.started", "thread_id": root_id}) + "\n"
            stdout += json.dumps({"type": "turn.completed"}) + "\n"
        else:
            stdout += relay_output + "evaluation:runtime-probe:" + nonce + "\n"
        (folder / "driver.stdout").write_text(stdout)
        resources.write_json(folder / "preflight.json", result)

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
            case = self.make_case(item["id"])
            source = self.root / item["id"]
            source.mkdir()
            admissions.append(source)
            definitions.append(case)
            review[item["id"]] = {"fix": "The baseline performed the operation and reproduced the stated defect."}
            baseline, baseline_times = self.write_replay(source / "baseline", case, False)
            reference, reference_times = self.write_replay(source / "reference", case, True)
            for mode in pilot.SOLVER_MODES:
                self.write_probe(source / "solver-preflight" / mode, case, mode)
            resources.write_json(source / "admission.json", {
                "eligible": True, "case": case.manifest, "factory_revision": "factory", "environment": environment,
                "calibration": True, "solver_preflight": True, "error": None, "exclusion": None,
            })
            resources.write_json(source / "calibration.json", {
                "passed": True, "case": case.manifest, "criteria": case.criteria, "expected_baseline": None,
                "baseline": "failed", "reference": "passed", "observed_baseline": baseline,
                "observed_reference": reference, "timings": {"baseline": baseline_times, "reference": reference_times},
            })
        by_name = {case.id: case for case in definitions}
        with patch.object(pilot, "FIXTURES", docs), patch.object(
            pilot, "runtime_environment", return_value=environment
        ), patch.object(
            pilot, "Case", side_effect=lambda path: by_name[path.parent.name]
        ):
            with self.assertRaisesRegex(resources.EvaluationError, "six ordered"):
                pilot.create_freeze(self.root, admissions[:-1], review, self.settings, "factory", definitions)
            with self.assertRaisesRegex(resources.EvaluationError, "out-of-order"):
                pilot.create_freeze(self.root, admissions[::-1], review, self.settings, "factory", definitions)
            with self.assertRaisesRegex(resources.EvaluationError, "explain every"):
                pilot.create_freeze(self.root, admissions, review | {"case-0": {}},
                                    self.settings, "factory", definitions)
            for missing in ("baseline/grade.json", "reference/upstream/verifier/reward.txt",
                            "baseline/upstream/verifier/run-script-stderr.txt",
                            "solver-preflight/factory/driver.stdout",
                            "solver-preflight/standalone/public-checks/" + UUID(int=20).hex + ".json"):
                with self.subTest(missing=missing):
                    path = admissions[0] / missing
                    raw = path.read_bytes()
                    path.unlink()
                    with self.assertRaises(resources.EvaluationError):
                        pilot.create_freeze(self.root, admissions, review, self.settings, "factory", definitions)
                    path.write_bytes(raw)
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

    def write_rollout(self, directory, name, model="test-model", effort="high", runtime="fixture",
                      parent=None, usage=True, spawn=(), role=None, agent_path=None, probe=None,
                      filename=None):
        directory.mkdir(parents=True, exist_ok=True)
        prompt = {"id": name, "cli_version": runtime}
        if parent:
            prompt["source"] = {"subagent": {"thread_spawn": {
                "parent_thread_id": parent, "agent_role": role, "agent_path": agent_path,
            }}}
        entries = [("session_meta", prompt),
                   ("turn_context", {"model": model, "effort": effort}),
                   ("event_msg", {"type": "task_started", "turn_id": name})]
        if usage:
            for tokens in (10, 20):
                entries.append(("event_msg", {"type": "token_count", "info": {
                    "total_token_usage": {"input_tokens": tokens, "cached_input_tokens": 4, "output_tokens": 9}
                }}))
        for index, outcome in enumerate(spawn):
            call = f"spawn-{index}"
            entries.extend([
                ("response_item", {"type": "function_call", "name": "spawn_agent", "call_id": call}),
                ("response_item", {"type": "function_call_output", "call_id": call,
                                   "output": json.dumps(outcome)}),
            ])
        if probe:
            path, nonce, request = probe
            entries.extend([
                ("response_item", {"type": "function_call", "name": "exec_command", "call_id": "probe",
                                   "arguments": json.dumps({"cmd": ["python3", str(path)]})}),
                ("response_item", {"type": "function_call_output", "call_id": "probe",
                                   "output": runtime_evidence.PUBLIC_ISOLATION + "\n"
                                   + runtime_evidence.PUBLIC_REQUEST + request + "\n"
                                   + "evaluation:runtime-probe:" + nonce + "\n"}),
            ])
        entries.append(("event_msg", {"type": "task_complete", "turn_id": name}))
        (directory / ((filename or name) + ".jsonl")).write_text("".join(
            json.dumps({"type": kind, "payload": data}) + "\n" for kind, data in entries
        ))

    def test_worker_rollouts_control_match_and_whole_attempt_usage(self):
        runtime_root = self.root / "private-runtime" / "sessions"
        coordinator, builder, repair, observer = (str(UUID(int=i)) for i in range(1, 5))
        metadata = {"session_id": coordinator, "runtime": self.settings["runtime"]}
        process = {"exit_code": 0}
        self.write_rollout(runtime_root, coordinator, spawn=[{"task_name": "/root/builder"}])
        self.write_rollout(runtime_root, builder, parent=coordinator, spawn=[{"agent_id": repair}],
                           agent_path="/root/builder")

        def capture(label, process=process):
            folder = self.root / label
            folder.mkdir()
            return runtime_evidence.collect_runtime(
                self.root, folder, metadata, self.settings, "factory", process
            )

        missing = capture("missing")
        self.assertEqual((missing["match_status"], missing["usage_coverage"]), ("unverified", "partial"))
        self.write_rollout(runtime_root, repair, parent=builder)
        matched = capture("matched")
        self.assertEqual((matched["match_status"], matched["usage_coverage"]), ("matched", "whole_attempt"))
        self.assertEqual(matched["usage"]["input_tokens"], 60)
        self.assertEqual(matched["cost"]["amount"], 0.000105)
        self.assertEqual(matched["cost_coverage"], "whole_attempt")

        self.write_rollout(runtime_root, observer, parent=coordinator, effort=None, usage=False)
        unknown = capture("unknown")
        self.assertEqual((unknown["match_status"], unknown["usage_coverage"]), ("unverified", "partial"))
        self.assertIsNone(unknown["cost"])
        self.write_rollout(runtime_root, observer, parent=coordinator, effort="low")
        self.assertEqual(capture("mismatch")["match_status"], "mismatched")
        self.write_rollout(runtime_root, observer, parent=coordinator, runtime="upgraded")
        self.assertEqual(capture("new-version")["match_status"], "unverified")
        timeout = capture("timeout", {"exit_code": None, "timed_out": True})
        self.assertEqual(timeout["usage_coverage"], "partial")
        self.assertIsNotNone(timeout["usage"])
        self.assertIsNone(timeout["cost"])
        self.assertEqual(timeout["cost_coverage"], "partial")

    def test_runtime_inventory_rejects_missing_session_id_and_unresolved_spawn(self):
        runtime_root = self.root / "private-runtime" / "sessions"
        coordinator = str(UUID(int=1))
        metadata = {"session_id": coordinator, "runtime": self.settings["runtime"]}

        def capture(label):
            folder = self.root / label
            folder.mkdir()
            result = runtime_evidence.collect_runtime(
                self.root, folder, metadata, self.settings, "factory", {"exit_code": 0},
            )
            self.assertFalse(result["inventory_complete"])
            self.assertEqual(result["match_status"], "unverified")
            self.assertEqual(result["usage_coverage"], "partial")

        self.write_rollout(runtime_root, coordinator, spawn=[{"status": "ok"}])
        capture("unrecognized")
        self.write_rollout(runtime_root, coordinator, spawn=[{"task_name": "/root/builder"}])
        self.write_rollout(runtime_root, None, parent=coordinator, agent_path="/root/builder",
                           filename="missing-id")
        capture("missing-id")

    def test_runtime_preflight_requires_linked_raw_evidence(self):
        case = self.make_case("fixture")
        suite = {"settings": self.settings, "cases": [{"case": case.manifest}],
                 "freeze_id": "freeze", "factory_revision": "factory"}
        sessions = self.root / "sessions"
        standalone = sessions / "standalone"
        factory = sessions / "factory"
        self.write_probe(standalone, case, "standalone", names=(None,))
        self.write_probe(factory, case, "factory", names=(None, "builder", "verifier", "observer", "builder"))
        receipt = self.root / "runtime-preflight.json"

        def verify():
            resources.write_json(receipt, {
                "passed": True, "settings": self.settings, "freeze_id": "freeze", "factory_revision": "factory",
                "evidence": pilot.evidence_hashes(sessions),
            })
            with patch.object(delivery, "Case", return_value=case), patch.object(delivery, "case_path"):
                delivery.verify_runtime_preflight(receipt, suite)

        verify()
        changes = (
            (standalone / "runtime-records/000.jsonl", None, "missing its saved rollouts"),
            (factory / "runtime-records/004.jsonl", b"{}\n", "do not establish linked sessions"),
            (factory / "public-checks" / (UUID(int=24).hex + ".json"), None, "lack their linked"),
        )
        for path, replacement, message in changes:
            with self.subTest(path=path):
                original = path.read_bytes()
                if replacement is None:
                    path.unlink()
                else:
                    path.write_bytes(replacement)
                with self.assertRaisesRegex(resources.EvaluationError, message):
                    verify()
                path.write_bytes(original)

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
