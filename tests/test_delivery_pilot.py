import json
import os
from pathlib import Path
import shlex
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import UUID

from evaluation import codex_solver, delivery, grading, pilot, runner_resources as resources, runtime_evidence
from evaluation.cases._upstream import django
from evaluation.worker_relay import worker_arguments
from run_records import write_run


FIX = "test/units/test_fixture.py::test_fix"
PRESERVE = "test/units/test_fixture.py::test_preserve"
FACTORY_REVISION = "f" * 40
WORKER_TURNS = (("builder", 2), ("builder", 2), ("verifier", 3), ("observer", 4))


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
        parser = next((pilot.EVALUATION / "cases").glob("instance_ansible__ansible-709*/tests/parser.py"))
        case = SimpleNamespace(
            id=name, target="a" * 40, reference=b"fixture reference",
            public_check=b'{"argv":["python3", "-V"]}',
            native={"workspace": "/app"}, recipe_argv=["python3", "/case-inputs/recipe"],
            checks=(FIX, PRESERVE), criteria={"fail_to_pass": [FIX], "pass_to_pass": [PRESERVE]},
            baseline=None, inputs={"tests/parser.py": parser.read_bytes()},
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

    def write_replay(self, folder, case, resolved, *, batch_id="b" * 32):
        verifier = folder / "upstream" / "verifier"
        verifier.mkdir(parents=True)
        status = "passed" if resolved else "failed"
        vector = {FIX: status, PRESERVE: "passed"}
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
        (verifier / "run-script-stdout.txt").write_text(f"[gw0] [50%] {status.upper()} {FIX}\n")
        (verifier / "run-script-stderr.txt").write_text(f"[gw1] [100%] PASSED {PRESERVE}\n")
        resources.write_json(verifier / "output.json", {
            "tests": [{"name": name, "status": check.upper()} for name, check in vector.items()],
        })
        timings = {"setup_seconds": 2, "grading_seconds": 4}
        resources.write_json(folder / "grade.json", {
            "case": case.manifest, "status": status, "classification": status, "error": None,
            "submission_sha256": grading.sha256(case.reference if resolved else b""),
            "upstream_resolved": resolved, "checks": checks, "upstream_evidence": evidence, "timings": timings,
            "criteria": {"fail_to_pass": status, "pass_to_pass": "passed"},
            "process": self.process([*self.docker_command(case), "--name", f"fixture-{resolved}",
                                     "--label", resources.docker_owner(batch_id), case.manifest["image_pin"],
                                     "delivery-evaluation", "/app", case.target, *case.recipe_argv]),
        })
        return vector, timings

    def write_calibration(self, folder, case):
        baseline, baseline_times = self.write_replay(folder / "baseline", case, False)
        reference, reference_times = self.write_replay(folder / "reference", case, True)
        resources.write_json(folder / "calibration.json", {
            "passed": True, "case": case.manifest, "criteria": case.criteria, "expected_baseline": None,
            "baseline": "failed", "reference": "passed", "observed_baseline": baseline,
            "observed_reference": reference, "timings": {"baseline": baseline_times, "reference": reference_times},
        })

    def write_probe(self, folder, case, mode, *, runtime=False):
        folder.mkdir(parents=True)
        root = folder / "attempt-root"
        workspace = root / "workspace"
        probe = root / "test-command" / "probe.py"
        argv = ["codex_solver.py", "--mode", mode, "--workspace", str(workspace),
                "--attempt-root", str(root), "--baseline", case.target, "--image", case.manifest["image_pin"],
                "--platform", case.manifest["platform"], "--probe-config", str(root / "isolation-probe.json")]
        if mode == "factory":
            argv.extend(["--factory", str(root / "factory")])
        argv.append("--runtime-preflight" if runtime else "--preflight")
        process = self.process(argv)
        resources.write_json(folder / "prepare.json", {
            **self.process([*self.docker_command(case), case.manifest["image_pin"], "delivery-evaluation", case.target]),
            "head": case.target, "clean": True, "reachable_commits": 1, "remotes": [],
        })
        for log in ("driver.stderr", "prepare.stdout", "prepare.stderr"):
            (folder / log).touch()
        nonce = "a" * 32
        marker = runtime_evidence.RUNTIME_PROBE.format(
            nonce=nonce, revision=FACTORY_REVISION if mode == "factory" else "standalone",
        )
        result = {"error": None, "runtime": self.settings["runtime"], "probe_nonce": nonce,
                  "isolation_probe_passed": True, "public_check_passed": True, "process": process}
        relay_output = runtime_evidence.PUBLIC_ISOLATION + "\nFixture public check output.\n"
        checks = folder / "public-checks"
        checks.mkdir()
        for index in range(5 if runtime and mode == "factory" else 1):
            request = self.request(index)
            resources.write_json(checks / (request + ".json"), {
                "status": 0, "output": relay_output, "timed_out": False, "start_monotonic": 2, "end_monotonic": 3,
                "argv": [*self.docker_command(case), "--read-only", *resources.bind(workspace, "/workspace"),
                         "--tmpfs", "/app", "--tmpfs", "/testbed", "--entrypoint", "/bin/sh",
                         case.manifest["image_pin"], "-eu", "-c", runtime_evidence.PUBLIC_RELAY_SCRIPT,
                         "public-check", *json.loads(case.public_check)["argv"]],
            })
        stdout = "brief readable; public network and private paths unavailable\n"
        if runtime:
            root_id = str(UUID(int=1))
            self.write_rollout(root / "private-runtime/sessions", root_id, probe=(probe, marker, self.request(0)))
            if mode == "factory":
                self.write_workers(root, folder, WORKER_TURNS, probe=(probe, marker))
            result.update(session_id=root_id, requested_model=self.settings["model"],
                          requested_effort=self.settings["effort"])
            evidence = runtime_evidence.collect_runtime(root, folder, result, self.settings, mode, process,
                                                        factory_revision=FACTORY_REVISION)
            self.assertTrue(runtime_evidence.evidence_ready(evidence, mode))
            result["runtime_evidence"] = evidence
            stdout += json.dumps({"type": "thread.started", "thread_id": root_id}) + "\n"
            stdout += json.dumps({"type": "turn.completed"}) + "\n"
        else:
            stdout += relay_output + marker + "\n"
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
            review[item["id"]] = {FIX: "The baseline performed the operation and reproduced the stated defect."}
            self.write_calibration(source, case)
            for mode in pilot.SOLVER_MODES:
                self.write_probe(source / "solver-preflight" / mode, case, mode)
            resources.write_json(source / "admission.json", {
                "eligible": True, "case": case.manifest, "factory_revision": FACTORY_REVISION,
                "environment": environment,
                "calibration": True, "solver_preflight": True, "error": None, "exclusion": None,
            })
        by_name = {case.id: case for case in definitions}
        with patch.object(pilot, "FIXTURES", docs), patch.object(
            pilot, "runtime_environment", return_value=environment
        ), patch.object(
            pilot, "Case", side_effect=lambda path: by_name[path.parent.name]
        ):
            with self.assertRaisesRegex(resources.EvaluationError, "six ordered"):
                pilot.create_freeze(self.root, admissions[:-1], review, self.settings, FACTORY_REVISION, definitions)
            with self.assertRaisesRegex(resources.EvaluationError, "out-of-order"):
                pilot.create_freeze(self.root, admissions[::-1], review, self.settings, FACTORY_REVISION, definitions)
            with self.assertRaisesRegex(resources.EvaluationError, "explain every"):
                pilot.create_freeze(self.root, admissions, review | {"case-0": {}},
                                    self.settings, FACTORY_REVISION, definitions)
            for missing in ("baseline/grade.json", "reference/upstream/verifier/reward.txt",
                            "baseline/upstream/verifier/run-script-stderr.txt",
                            "solver-preflight/factory/driver.stdout",
                            "solver-preflight/standalone/public-checks/" + UUID(int=20).hex + ".json"):
                with self.subTest(missing=missing):
                    path = admissions[0] / missing
                    raw = path.read_bytes()
                    path.unlink()
                    with self.assertRaises(resources.EvaluationError):
                        pilot.create_freeze(self.root, admissions, review, self.settings, FACTORY_REVISION, definitions)
                    path.write_bytes(raw)
            source, case = admissions[0], definitions[0]
            for replay in ("baseline", "reference"):
                raw_log = source / replay / "upstream/verifier/run-script-stdout.txt"
                original_log = raw_log.read_bytes()
                raw_log.write_text("No tests executed.\n")
                with self.assertRaisesRegex(resources.EvaluationError, "disagree with the pinned parser"):
                    pilot.verify_admission(source, case, case.manifest, FACTORY_REVISION, environment)
                raw_log.write_bytes(original_log)
            stale_revision = "d" * 40
            summary = resources.read_json(source / "admission.json")
            resources.write_json(source / "admission.json", summary | {"factory_revision": stale_revision})
            with self.assertRaisesRegex(resources.EvaluationError, "Factory revision"):
                pilot.verify_admission(source, case, case.manifest, stale_revision, environment)
            resources.write_json(source / "admission.json", summary)
            pilot.create_freeze(self.root, admissions, review, self.settings, FACTORY_REVISION, definitions)
            receipt = pilot.open_freeze(self.root / "freeze.json", FACTORY_REVISION)
            self.assertEqual([pin["case"]["case"] for pin in receipt["cases"]], [item["id"] for item in fixtures])
            (admissions[-1] / "calibration.json").write_text("{}\n")
            with self.assertRaisesRegex(resources.EvaluationError, "evidence has changed"):
                pilot.open_freeze(self.root / "freeze.json", FACTORY_REVISION)

    def test_admit_renews_probes_only_after_revalidating_captured_replays(self):
        case = self.make_case("fixture")
        case.validate_environment = lambda git: None
        source = self.root / "source"
        self.write_calibration(source, case)
        environment = {"codex": self.settings["runtime"], "docker": "fixture", "docker_daemon": "fixture"}
        resources.write_json(source / "admission.json", {
            "eligible": False, "case": case.manifest, "calibration": True, "environment": environment,
            "factory_revision": "d" * 40, "error": "Old probes did not pass.",
        })
        resources.write_json(source / "batch-state.json", {"batch_id": "b" * 32})
        resources.write_json(source / "cleanup.json", {"batch_id": "b" * 32, "status": "complete", "error": None})
        original = pilot.evidence_hashes(source)
        repo = self.root / "factory"

        def probe_methods(case, folder, repo, commit):
            self.assertEqual(commit, FACTORY_REVISION)
            for mode in pilot.SOLVER_MODES:
                self.write_probe(folder / mode, case, mode)
            return {mode: resources.read_json(folder / mode / "preflight.json") for mode in pilot.SOLVER_MODES}

        def renew(name):
            destination = self.root / name
            destination.mkdir()
            return delivery.admit(case, destination, repo, FACTORY_REVISION, replays=source)

        with (
            patch.object(pilot, "checked_registration", return_value={"reference_file_count": 1}),
            patch.object(pilot, "file_count", return_value=1),
            patch.object(pilot, "runtime_environment", return_value=environment),
            patch.object(delivery, "factory_case_exclusion", return_value=None),
            patch.object(delivery, "calibrate") as grade,
            patch.object(delivery, "probe_methods", side_effect=probe_methods) as probe,
        ):
            admitted = renew("valid")
            self.assertTrue(admitted["eligible"], admitted["error"])
            for path in ("baseline", "reference"):
                self.assertEqual(pilot.evidence_hashes(source / path),
                                 pilot.evidence_hashes(self.root / "valid" / path))
            self.assertEqual(pilot.evidence_hashes(source), original)
            raw_log = source / "reference/upstream/verifier/run-script-stderr.txt"
            raw = raw_log.read_bytes()
            raw_log.write_text("No preserved test executed.\n")
            rejected = renew("contradictory")
            self.assertFalse(rejected["eligible"])
            self.assertIn("disagree with the pinned parser", rejected["error"])
            raw_log.write_bytes(raw)
            with patch.object(pilot, "runtime_environment", return_value=environment | {"docker_daemon": "other"}):
                rejected = renew("different-runtime")
            self.assertFalse(rejected["eligible"])
            self.assertIn("different registration or runtime", rejected["error"])
            grade.assert_not_called()
            probe.assert_called_once()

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
                      parent=None, usage=True, spawn=(), probe=None, filename=None, native_transport=False,
                      opening=None):
        directory.mkdir(parents=True, exist_ok=True)
        prompt = {"id": name, "cli_version": runtime}
        if parent:
            prompt["source"] = {"subagent": {"thread_spawn": {"parent_thread_id": parent}}}
        entries = [("session_meta", prompt),
                   ("turn_context", {"model": model, "effort": effort}),
                   ("event_msg", {"type": "task_started", "turn_id": name})]
        if opening:
            # Codex records the opening as either event.
            entries.append(("response_item", {"type": "message", "role": "user", "content": [
                {"type": "input_text", "text": opening}]}) if "Factory role: builder" in opening
                else ("event_msg", {"type": "user_message", "message": opening}))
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
            path, marker, request = probe
            output = (runtime_evidence.PUBLIC_ISOLATION + "\n" + runtime_evidence.PUBLIC_REQUEST
                      + request + "\n" + marker + "\n")
            if native_transport:
                command = json.dumps(f"python3 {shlex.quote(str(path))}")
                events = (
                    self.native_call("probe", f"text(await tools.exec_command({{cmd:{command}}}));"),
                    self.native_result("probe", session_id=4812, output=""),
                    self.native_call("poll", 'text(await tools.write_stdin({session_id:4812,chars:""}));'),
                    self.native_result("poll", exit_code=0, output=output),
                )
            else:
                events = (
                    {"type": "function_call", "name": "exec_command", "call_id": "probe",
                     "arguments": json.dumps({"cmd": ["python3", str(path)]})},
                    {"type": "function_call_output", "call_id": "probe", "output": output},
                )
            entries.extend(("response_item", event) for event in events)
        entries.append(("event_msg", {"type": "task_complete", "turn_id": name}))
        (directory / ((filename or name) + ".jsonl")).write_text("".join(
            json.dumps({"type": kind, "payload": data}) + "\n" for kind, data in entries
        ))

    def test_dispatch_probe_does_not_inherit_the_launching_coordinator(self):
        workspace = self.root / "workspace"
        workspace.mkdir()
        brief = workspace / "brief.md"
        brief.write_text("Implement the scored case.")
        probe = self.root / "test-command/probe.py"
        launch = (None, self.root / "overrides.json")
        args = SimpleNamespace(workspace=workspace, brief=brief, factory=self.root / "factory",
                               attempt_root=self.root)
        identity = {key: str(UUID(int=index)) for index, key in enumerate(
            ("CODEX_THREAD_ID", "CODEX_SESSION_ID", "CLAUDE_CODE_SESSION_ID"), start=1)}
        with (patch.dict(os.environ, identity),
              patch("evaluation.codex_solver.subprocess.run") as command,
              patch("evaluation.codex_solver.subprocess.check_output", return_value="fixture-head")):
            self.assertEqual(codex_solver.prepare_dispatch_probe(args, launch, probe), "fixture-head")
        start = command.call_args_list[-1]
        guide = workspace / codex_solver.PROBE_GUIDE
        self.assertEqual(start.args[0][2:4], ["start", str(guide)])
        self.assertFalse(identity.keys() & start.kwargs["env"].keys())
        self.assertEqual(json.loads((workspace / ".agent/project.json").read_text())["documents"], [guide.name])
        self.assertIn(str(probe), guide.read_text())
        self.assertNotIn(brief.read_text(), guide.read_text())

    def test_worker_relay_accepts_only_saved_launch_arguments(self):
        worker = {"builder": self.settings}
        tail = ["--json", "--model", self.settings["model"], "-c",
                "model_reasoning_effort=" + json.dumps(self.settings["effort"]), "-"]
        prompt = "Factory role: builder"
        session = str(UUID(int=2))
        for resume in ([], ["resume", session]):
            argv = ["exec", *resume, *tail]
            self.assertEqual(worker_arguments({"argv": argv, "prompt": prompt}, worker),
                             (resume, tail, prompt))
        for argv in (["exec", "--add-dir", "/tmp", *tail],
                     ["exec", "resume", "--last", *tail],
                     ["exec", *tail[:2], "other-model", *tail[3:]]):
            with self.subTest(argv=argv), self.assertRaises(ValueError):
                worker_arguments({"argv": argv, "prompt": prompt}, worker)

    def request(self, index):
        return UUID(int=index + 20).hex

    def write_workers(self, attempt, folder, turns, *, probe=None, **last_turn):
        """Save each worker turn's rollout and the invocation the Factory recorded for it."""
        private = attempt / "private-runtime/sessions"
        run = folder / "factory-runs/run"
        reports, invocations, opened = [], [], set()
        for index, (role, session_number) in enumerate(turns, start=1):
            invocation, session = str(UUID(int=index + 10)), str(UUID(int=session_number))
            resumed = session in opened
            opened.add(session)
            rollout = private / f"{session}.jsonl"
            earlier = rollout.read_text() if resumed else ""
            self.write_rollout(private, session, probe=probe and (*probe, self.request(index)),
                               native_transport=role == "verifier",
                               opening=f"Factory role: {role}\nCurrent invocation ID: {invocation}\n",
                               **(last_turn if index == len(turns) else {}))
            if resumed:
                rollout.write_text(earlier + "".join(rollout.read_text().splitlines(keepends=True)[1:]))
            path = f"artifacts/{role}-{invocation}"
            capture_dir = run / path
            capture_dir.mkdir(parents=True)
            capture = capture_dir / "invocation.json"
            capture.write_text(json.dumps({
                "dispatch_id": invocation, "worker_role": role, "run_id": "run", "session_id": session,
                "resumed": resumed, "finished_at": "recorded", "requested": {"runtime": "codex"},
            }))
            report = capture_dir / "report.json"
            report.write_text("{}")
            artifact = {"path": f"{path}/report.json", "sha256": grading.sha256(report.read_bytes())}
            invocations.append({"id": invocation, "role": role, "context": {}, "requested": {}, "settlement": {
                "capture": {"sha256": grading.sha256(capture.read_bytes())}, "report": artifact,
                "report_id": invocation, "outcome": "registered",
            }})
            reports.append({**artifact, "id": invocation, "invocation_id": invocation, "kind": role,
                            "assignment_id": 1, "attempt": 1, "review_context": None, "capture": []})
        write_run(run, project=self.root, config={"project_id": "fixture", "checks": [{"id": "unit", "argv": ["true"]}]},
                  base="a" * 40, candidate="b" * 40, reports=reports, invocations=invocations)
        return report

    def test_dispatch_preflight_links_four_turns_to_captures_and_distinct_receipts(self):
        attempt = self.root / "attempt"
        folder = self.root / "saved"
        folder.mkdir()
        probe = attempt / "test-command/probe.py"
        metadata = {"runtime": self.settings["runtime"], "session_id": str(UUID(int=1)), "probe_nonce": "a" * 32}
        marker = runtime_evidence.runtime_probe_marker(metadata, "factory", FACTORY_REVISION)
        self.write_rollout(attempt / "private-runtime/sessions", metadata["session_id"],
                           probe=(probe, marker, self.request(0)))
        report = self.write_workers(attempt, folder, WORKER_TURNS, probe=(probe, marker))
        process = {"exit_code": 0}
        result = runtime_evidence.collect_runtime(attempt, folder, metadata, self.settings, "factory",
                                                  process, factory_revision=FACTORY_REVISION)
        self.assertTrue(runtime_evidence.evidence_ready(result, "factory"))
        self.assertEqual(result["usage"]["input_tokens"], 80)
        self.assertEqual(len(set(runtime_evidence.probe_requests(result))), 5)
        self.assertEqual(runtime_evidence.verify_runtime_records(
            folder, result, metadata, self.settings, "factory", process, attempt, FACTORY_REVISION), result)
        report.write_text("altered")
        with self.assertRaises(resources.EvaluationError):
            runtime_evidence.verify_runtime_records(
                folder, result, metadata, self.settings, "factory", process, attempt, FACTORY_REVISION)

    def native_call(self, call_id, script):
        return {"type": "custom_tool_call", "call_id": call_id, "name": "exec", "input": script}

    def native_result(self, call_id, **result):
        return {"type": "custom_tool_call_output", "call_id": call_id, "output": [
            {"type": "input_text", "text": "Script completed\nWall time 1.2 seconds\nOutput:\n"},
            {"type": "input_text", "text": json.dumps({"chunk_id": "fixture", "wall_time_seconds": 1, **result})},
        ]}

    def test_native_probe_transport_requires_one_complete_command_chain(self):
        probe = self.root / "quoted path" / "test-command" / "probe.py"
        command = json.dumps(f"python3 {shlex.quote(str(probe))}")
        workspace = json.dumps(str(probe.parent.parent / "workspace"))
        marker = f"evaluation:runtime-probe:{UUID(int=5).hex}:{FACTORY_REVISION}"
        request = UUID(int=20).hex
        output = f"evaluation:public-isolation-ok\nevaluation:public-check-request:{request}\n{marker}\n"
        wrapped = self.native_call("start", f'text(await tools.exec_command({{cmd:{command}}}));')
        bound = self.native_call(
            "start",
            f'const r = await tools.exec_command({{cmd:{command}, workdir:{workspace}, yield_time_ms:1000}}); text(r)',
        )
        completed = self.native_result("start", exit_code=0, output=output)
        yielded = self.native_result("start", session_id=4812, output=output[:43])
        poll = self.native_call("poll", 'text(await tools.write_stdin({session_id:4812,chars:"",yield_time_ms:5000}))')
        finished = self.native_result("poll", exit_code=0, output=output[43:])
        repoll = self.native_call(
            "repoll", 'const r = await tools.write_stdin({"session_id":4812,chars:"",}); text(r);',
        )
        both_states = self.native_result("poll", exit_code=0, session_id=4812, output=output[43:])
        duplicate_exit = self.native_result("start", exit_code=0, output=output)
        duplicate_exit["output"][1]["text"] = duplicate_exit["output"][1]["text"].replace(
            '"exit_code": 0', '"exit_code": 1, "exit_code": 0'
        )
        wrong_output_type = self.native_result("start", exit_code=0, output=output)
        wrong_output_type["output"][1]["type"] = "output_text"

        def inspect(events, file="rollout"):
            path = self.root / (file + ".jsonl")
            path.write_text("".join(json.dumps({"type": "response_item", "payload": event}) + "\n"
                                    for event in events))
            result = runtime_evidence.inspect_rollout(path, marker, probe)
            return result["public_check_request"]

        for label, events in {
            "inline": [wrapped, completed],
            "binding": [bound, completed],
            "one poll": [bound, yielded, poll, finished],
            "two polls": [wrapped, yielded, poll, self.native_result("poll", session_id=4812, output=""),
                          repoll, finished | {"call_id": "repoll"}],
        }.items():
            with self.subTest(label=label):
                self.assertEqual(inspect(events), request)

        for label, events in {
            "unrelated shell command": [
                self.native_call("start", f'text(await tools.exec_command({{cmd:{json.dumps("echo probe")}}}));'),
                completed,
            ],
            "extra command": [wrapped | {"input": wrapped["input"] + "text(1);"}, completed],
            "computed argument": [wrapped | {"input": wrapped["input"].replace("cmd:", "cmd: '' + ")}, completed],
            "duplicate arguments": [wrapped | {"input": wrapped["input"].replace("cmd:", 'cmd:"false",cmd:')},
                                    completed],
            "different return": [bound | {"input": bound["input"].replace("text(r)", "text({})")}, completed],
            "unrecognized tool": [wrapped | {"name": "other"}, completed],
            "untyped output": [wrapped, completed | {"output": output}],
            "wrong block type": [wrapped, wrong_output_type],
            "nonzero exit": [wrapped, self.native_result("start", exit_code=1, output=output)],
            "boolean exit": [wrapped, self.native_result("start", exit_code=False, output=output)],
            "duplicate result field": [wrapped, duplicate_exit],
            "duplicate call": [wrapped, wrapped | {"name": "other"}, completed],
            "duplicate result": [wrapped, completed, completed],
            "duplicate probes": [wrapped, completed, bound | {"call_id": "again"},
                                 completed | {"call_id": "again"}],
            "unmatched result": [wrapped, completed | {"call_id": "unknown"}],
            "poll in another rollout": [poll, finished],
            "poll before start result": [wrapped, poll, yielded, finished],
            "unmatched poll": [wrapped, yielded, finished],
            "wrong process": [wrapped, yielded, poll | {"input": poll["input"].replace("4812", "4813")}, finished],
            "changed process": [wrapped, yielded, poll, self.native_result("poll", session_id=4813, output=""),
                                repoll, finished | {"call_id": "repoll"}],
            "concurrent polls": [wrapped, yielded, poll, repoll,
                                 self.native_result("poll", session_id=4812, output=""),
                                 finished | {"call_id": "repoll"}],
            "nonempty poll": [wrapped, yielded, poll | {"input": poll["input"].replace('""', '"x"')}, finished],
            "ambiguous start": [wrapped, yielded,
                                wrapped | {"call_id": "other", "input": wrapped["input"].replace(command, '"ls"')},
                                self.native_result("other", session_id=4812, output=""), poll, finished],
            "unfinished": [wrapped, self.native_result("start", session_id=4812, output=output)],
            "absent exit or process": [wrapped, self.native_result("start", output=output)],
            "conflicting completion fields": [wrapped, yielded, poll, both_states],
            "incorrect nonce or revision": [wrapped, self.native_result("start", exit_code=0,
                                                                       output=output.replace(marker, marker + "x"))],
            "missing isolation marker": [wrapped, self.native_result("start", exit_code=0,
                                                                    output=output.split("\n", 1)[1])],
            "duplicated request marker": [wrapped, self.native_result(
                "start", exit_code=0, output=output + f"evaluation:public-check-request:{request}\n",
            )],
            "assistant summary": [wrapped, {"type": "message", "call_id": "start", "output": output}],
        }.items():
            with self.subTest(label=label):
                if label == "poll in another rollout":
                    self.assertIsNone(inspect([wrapped, yielded], "other"))
                self.assertIsNone(inspect(events))

    def capture_workers(self, label, process=None, **observer):
        """Collect a Coordinator, two turns of one Builder and an Observer with the given rollout."""
        attempt, folder = self.root / label, self.root / (label + "-saved")
        folder.mkdir()
        coordinator = str(UUID(int=1))
        self.write_rollout(attempt / "private-runtime/sessions", coordinator)
        missing = observer.pop("missing", False)
        self.write_workers(attempt, folder, (("builder", 2), ("builder", 2), ("observer", 3)), **observer)
        if missing:
            (attempt / "private-runtime/sessions" / f"{UUID(int=3)}.jsonl").unlink()
        metadata = {"session_id": coordinator, "runtime": self.settings["runtime"]}
        return runtime_evidence.collect_runtime(attempt, folder, metadata, self.settings, "factory",
                                                process or {"exit_code": 0})

    def test_worker_rollouts_control_match_and_whole_attempt_usage(self):
        missing = self.capture_workers("missing", missing=True)
        self.assertEqual((missing["match_status"], missing["usage_coverage"]), ("unverified", "partial"))
        matched = self.capture_workers("matched")
        self.assertEqual((matched["match_status"], matched["usage_coverage"]), ("matched", "whole_attempt"))
        self.assertEqual(matched["usage"]["input_tokens"], 60)
        self.assertEqual(matched["cost"]["amount"], 0.000105)
        self.assertEqual(matched["cost_coverage"], "whole_attempt")

        unknown = self.capture_workers("unknown", effort=None, usage=False)
        self.assertEqual((unknown["match_status"], unknown["usage_coverage"]), ("unverified", "partial"))
        self.assertIsNone(unknown["cost"])
        self.assertEqual(self.capture_workers("mismatch", effort="low")["match_status"], "mismatched")
        spawned = self.capture_workers("mismatch-and-spawn", effort="low", spawn=[{"agent_id": str(UUID(int=9))}])
        self.assertEqual((spawned["match_status"], spawned["inventory_complete"]), ("unverified", False))
        self.assertEqual(self.capture_workers("new-version", runtime="upgraded")["match_status"], "unverified")
        timeout = self.capture_workers("timeout", {"exit_code": None, "timed_out": True})
        self.assertEqual(timeout["usage_coverage"], "partial")
        self.assertIsNotNone(timeout["usage"])
        self.assertIsNone(timeout["cost"])
        self.assertEqual(timeout["cost_coverage"], "partial")

    def test_runtime_inventory_accepts_only_sessions_the_factory_dispatched(self):
        coordinator, other = str(UUID(int=1)), str(UUID(int=2))
        metadata = {"session_id": coordinator, "runtime": self.settings["runtime"]}
        cases = (
            ("refused-spawn", [{"error": "agents are disabled"}], None, True),
            ("unrecognised-spawn", [{"status": "ok"}], None, False),
            ("spawned", [{"agent_id": other}], None, False),
            ("named-spawn", [{"task_name": "/root/builder"}], None, False),
            ("spawned-session", (), {"name": other, "parent": coordinator}, False),
            ("undispatched-session", (), {"name": other}, False),
            ("undispatched-mismatch", (), {"name": other, "effort": "low"}, False),
            ("unknown-invocation", (), {"name": other, "effort": "low", "opening": (
                f"Factory role: builder\nCurrent invocation ID: {UUID(int=9)}\n")}, False),
            ("missing-id", (), {"name": None, "filename": "missing-id"}, False),
        )
        for label, spawn, extra, complete in cases:
            with self.subTest(label):
                attempt, folder = self.root / label, self.root / (label + "-saved")
                folder.mkdir()
                private = attempt / "private-runtime/sessions"
                self.write_rollout(private, coordinator, spawn=spawn)
                if extra:
                    self.write_rollout(private, **extra)
                result = runtime_evidence.collect_runtime(attempt, folder, metadata, self.settings, "factory",
                                                          {"exit_code": 0})
                self.assertEqual(result["inventory_complete"], complete)
                self.assertEqual(result["match_status"], "matched" if complete else "unverified")
                self.assertEqual(result["usage_coverage"], "whole_attempt" if complete else "partial")
                self.assertFalse(runtime_evidence.evidence_ready(result, "factory"))

    def test_runtime_preflight_requires_linked_raw_evidence(self):
        case = self.make_case("fixture")
        suite = {"settings": self.settings, "cases": [{"case": case.manifest}],
                 "freeze_id": "freeze", "factory_revision": FACTORY_REVISION}
        sessions = self.root / "sessions"
        standalone = sessions / "standalone"
        factory = sessions / "factory"
        self.write_probe(standalone, case, "standalone", runtime=True)
        self.write_probe(factory, case, "factory", runtime=True)
        receipt = self.root / "runtime-preflight.json"

        def verify(commit=FACTORY_REVISION):
            current = suite | {"factory_revision": commit}
            resources.write_json(receipt, {
                "passed": True, "settings": self.settings, "freeze_id": "freeze", "factory_revision": commit,
                "evidence": pilot.evidence_hashes(sessions),
            })
            with patch.object(delivery, "Case", return_value=case), patch.object(delivery, "case_path"):
                delivery.verify_runtime_preflight(receipt, current)

        verify()
        with self.assertRaisesRegex(resources.EvaluationError, "do not establish linked sessions"):
            verify("d" * 40)
        changes = (
            (standalone / "runtime-records/000.jsonl", None, "missing its saved rollouts"),
            (factory / "runtime-records/003.jsonl", b"{}\n", "do not establish linked sessions"),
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
