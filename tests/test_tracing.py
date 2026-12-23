"""Tracing a finished run with tools/trace_run.py, and delivery without any tracing."""
import ast
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from textwrap import dedent
import time
from unittest.mock import patch
import uuid

from commands import write_python_command
from factory_case import SOURCE, FactoryCase, git, run_record

CODEX = {"runtime": "codex", "model": "gpt-fixture", "effort": "high"}
CLAUDE = {"runtime": "claude-code", "model": "claude-fixture", "effort": "high"}
PRIVATE = "PRIVATE_FIXTURE_WORDS"
LANGSMITH = dedent("""\
    import json
    import os
    from pathlib import Path
    import sys

    assert os.environ["LANGSMITH_ENDPOINT"] == "https://eu.api.smith.langchain.com"
    assert os.environ["LANGSMITH_PROFILE"] == "fixture-eu"
    assert not {"LANGSMITH_API_KEY", "LANGCHAIN_API_KEY", "LANGSMITH_WORKSPACE_ID"} & os.environ.keys()
    if failure := os.environ.get("LANGSMITH_FIXTURE_FAIL"):
        sys.exit(failure)
    args, body = sys.argv[1:], sys.stdin.read()
    with Path(__file__).with_name("requests.jsonl").open("a") as log:
        print(json.dumps({"args": args, "body": json.loads(body) if body else None}), file=log)
    if "get-url" in args:
        print(os.environ.get("LANGSMITH_FIXTURE_LINK")
              or json.dumps({"url": "https://eu.smith.langchain.com/trace/" + args[args.index("--trace-id") + 1]}))
    """)


class TracingCase(FactoryCase):
    def setUp(self):
        super().setUp()
        for name in ("codex", "claude"):
            self.fixture_executable(name)

    def begin(self, builder=CODEX):
        return self.create_run(*self.start_settings({"builder": builder, "verifier": CLAUDE}))

    def work(self, expected=0, **env):
        return json.loads(self.dispatch(expected=expected, env=self.worker_env(**env)).stdout)

    def finish(self, builder=CODEX, **env):
        """Deliver a run with one Builder and one Verifier."""
        self.begin(builder)
        self.work(**env)
        self.call("integrate")
        self.work(**env)
        self.call("complete")

    def run_tracer(self, *args, directory=None, expected=0, cwd=None, **env):
        process = subprocess.run([sys.executable, str(SOURCE / "tools/trace_run.py"), str(directory or self.directory), *args],
                                 cwd=cwd or self.area, env={**self.worker_env(), **env}, capture_output=True, text=True, timeout=60)
        self.assertEqual(process.returncode, expected, process.stdout + process.stderr)
        return process

    def trace(self, **options):
        return json.loads(self.run_tracer(**options).stdout)

    def log_codex(self, launch, tool, model="gpt-logged"):
        """Append what Codex would log during a finished turn: one response that calls a tool, and the result."""
        capture = Path(launch["capture_directory"])
        record = json.loads((capture / "invocation.json").read_bytes())
        thread = json.loads((capture / "stdout.jsonl").read_text().splitlines()[0])["thread_id"]
        started = datetime.fromisoformat(record["started_at"])
        finished = record["finished_at"] and datetime.fromisoformat(record["finished_at"])
        when = (started + (finished - started) / 2 if finished else started).isoformat()
        log = self.area / f"home/.codex/sessions/2026/12/22/rollout-fixture-{thread}.jsonl"
        log.parent.mkdir(parents=True, exist_ok=True)
        call = {"call_id": "call-" + tool}
        with log.open("a") as out:
            for kind, payload in (
                    ("turn_context", {"model": model, "cwd": PRIVATE}),
                    ("response_item", {"type": "reasoning", "summary": PRIVATE}),
                    ("response_item", {"type": "function_call", "name": tool, "arguments": PRIVATE, **call}),
                    ("token_usage_record", {"model": model, "turn_id": tool, "usage": {"input_tokens": 3},
                                            "turn_token_usage": {"input_tokens": 7},
                                            "thread_token_usage": {"input_tokens": 999}}),
                    ("response_item", {"type": "function_call_output", "output": PRIVATE, **call})):
                print(json.dumps({"timestamp": when, "type": kind, "payload": payload}), file=out)


class TraceTests(TracingCase):
    def test_a_run_shows_its_steps_and_each_worker_turn(self):
        self.begin()
        launches = [self.work(FACTORY_OBSERVED_MODEL="")]
        self.call("integrate")
        launches.append(self.work(FACTORY_FIXTURE_VERDICT="fail"))
        self.call("repair")
        launches.append(self.work(expected=17, FACTORY_FIXTURE_EXIT="17", FACTORY_OBSERVED_MODEL=""))
        launches.append(self.work())
        self.call("integrate")
        launches.append(self.work(FACTORY_OBSERVED_MODEL="", FACTORY_RESPONSE_MODEL=""))
        for number, model in ((0, "gpt-first"), (2, "gpt-second"), (3, "gpt-fixture")):
            self.log_codex(launches[number], f"tool-{number}", model)
        self.assertEqual(launches[2]["session_id"], launches[0]["session_id"])  # One log holds both turns.
        self.call("complete")

        state, trace = self.state(), self.trace()
        self.assertEqual({key: trace[key] for key in ("project_id", "run_id", "outcome", "factory_versions")},
                         {"project_id": "fixture-one", "run_id": self.run_id, "outcome": "complete",
                          "factory_versions": [self.config["framework_ref"]]})
        self.assertEqual((trace["started_at"], trace["finished_at"]), (state["created_at"], state["updated_at"]))
        self.assertEqual([(step["event"], step["at"]) for step in trace["steps"]],
                         [(entry["event"], entry["at"]) for entry in state["history"]])
        workers = trace["workers"]
        self.assertEqual([tuple(worker[key] for key in ("role", "runtime", "model", "assignment", "attempt", "outcome"))
                          for worker in workers],
                         [("builder", "codex", "gpt-first", 1, 1, "registered"),
                          ("verifier", "claude-code", "claude-fixture", 1, 1, "registered"),
                          ("builder", "codex", "gpt-second", 1, 2, "failed"),
                          ("builder", "codex", "gpt-fixture", 1, 2, "registered"),
                          ("verifier", "claude-code", "unknown", 1, 2, "registered")])
        for worker, launch in zip(workers, launches):
            self.assertEqual([worker[key] for key in ("invocation_id", "started_at", "finished_at", "duration_ms")],
                             [launch[key] for key in ("dispatch_id", "started_at", "finished_at", "duration_ms")])
            self.assertIsNone(worker["no_steps_because"])
        self.assertEqual([[step.get("name", step["kind"]) for step in worker["steps"]] for worker in workers],
                         [["response", "tool-0"], ["response", "Read"], ["response", "tool-2"], ["response", "tool-3"],
                          ["response", "Read"]])
        self.assertEqual([[step.get("outcome", step.get("model")) for step in worker["steps"]] for worker in workers],
                         [["gpt-first", "returned"], ["claude-fixture", "returned"], ["gpt-second", "returned"],
                          ["gpt-fixture", "returned"], ["unknown", "returned"]])
        self.assertEqual([worker["steps"][0]["tokens"] for worker in workers[:2]], [{"input_tokens": 3}, {"input_tokens": 42}])
        self.assertEqual([worker["tokens"] for worker in workers[:3]],
                         [{"input_tokens": 7}, {"input_tokens": 42}, {"input_tokens": 7}])
        parts = [trace, *trace["steps"], *workers, *(step for worker in workers for step in worker["steps"])]
        self.assertEqual(len({uuid.UUID(part["id"]) for part in parts}), len(parts))

    def test_a_trace_holds_no_content_and_changes_nothing(self):
        self.begin()
        self.log_codex(self.work(), "shell")
        self.call("integrate")
        self.work()
        self.call("cancel", PRIVATE)

        def files():
            return {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in self.root.rglob("*") if path.is_file()}

        before = files()
        saved = b"".join(data for data, _ in before.values()).decode(errors="replace")
        printed = self.run_tracer().stdout
        self.assertEqual(files(), before)
        self.assertEqual(json.loads(printed)["outcome"], "cancelled")
        for private in ("PRIVATE_FIXTURE", self.assignment.read_text().strip(), "Builder fixture"):
            self.assertIn(private, saved)
            self.assertNotIn(private, printed)
        self.assertNotIn(str(self.area), printed)

        archive = self.area / "archive" / self.run_id
        shutil.copytree(self.directory, archive)
        shutil.rmtree(self.root)
        self.assertEqual(self.run_tracer(directory=archive).stdout, printed)

    def test_a_missing_codex_log_leaves_the_rest_of_the_trace(self):
        self.begin()
        self.work(FACTORY_OBSERVED_MODEL="")
        self.call("repair")
        self.work(FACTORY_OBSERVED_MODEL="")
        self.call("integrate")
        self.work()
        self.call("complete")
        first, resumed, verifier = self.trace()["workers"]
        for builder in (first, resumed):
            self.assertEqual((builder["steps"], builder["outcome"], builder["model"]), ([], "registered", "unknown"))
            self.assertIn("is not on this computer", builder["no_steps_because"])
        self.assertEqual((first["tokens"], resumed["tokens"]), ({"input_tokens": 7}, {}))
        self.assertEqual(len(verifier["steps"]), 2)

    def test_a_worker_without_a_recorded_end_is_still_shown(self):
        marker = self.area / "live"
        for closing, outcome in ((("integrate", "cancel"), "lost"), (("cancel",), "stopped")):
            with self.subTest(outcome=outcome):
                self.begin()
                command = [sys.executable, str(self.framework / "neumann-factory"), "dispatch"]
                deadline = time.monotonic() + 15
                with subprocess.Popen(command, cwd=self.root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      env=self.worker_env(FACTORY_FIXTURE_PAUSE=str(marker))) as launch:
                    while not marker.exists():
                        self.assertLess(time.monotonic(), deadline)
                        time.sleep(.02)
                    launch.kill()
                    launch.wait()
                    marker.unlink()
                while self.call("resume")["unresolved_invocations"][0]["outcome"] == "running":
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.02)
                capture, = self.directory.glob("artifacts/builder-*")
                self.log_codex({"capture_directory": str(capture)}, "shell")
                for name in closing:
                    self.call(name)
                worker, = self.trace()["workers"]
                self.assertEqual((worker["outcome"], worker["finished_at"], worker["duration_ms"], worker["model"]),
                                 (outcome, None, None, "gpt-logged"))
                self.assertIsNotNone(worker["started_at"])
                self.assertEqual([step["kind"] for step in worker["steps"]], ["response", "tool"])

    def refuse(self, message, directory=None):
        """Expect a diagnostic and no trace, even with a request to upload it."""
        write_python_command(self.area / "langsmith", LANGSMITH)
        for key, value in (("langsmithEuProject", "fixture-project"), ("langsmithProfile", "fixture-eu")):
            git(self.root, "config", "--local", "neumannFactory." + key, value)
        refused = self.run_tracer("--langsmith", directory=directory, expected=2)
        self.assertEqual(refused.stdout, "")
        self.assertTrue(refused.stderr.startswith("No trace: "), refused.stderr)
        self.assertIn(message, refused.stderr)
        self.assertFalse((self.area / "requests.jsonl").exists())

    def test_a_finished_run_with_a_damaged_file_prints_no_trace(self):
        self.finish(CLAUDE)
        archive = shutil.copytree(self.directory, self.area / "archive" / self.run_id)
        state = self.state()
        builder, verifier = (item["settlement"]["report"]["path"] for item in state["invocations"])
        for path in (state["assignments"][0]["path"], state["inputs"][0]["path"], state["checks"][0]["outputs"][0]["path"],
                     builder, verifier):
            saved = (archive / path).read_bytes()
            for damage in ("altered", "missing"):
                with self.subTest(path=path, damage=damage):
                    (archive / path).write_bytes(saved + b"DAMAGE") if damage == "altered" else (archive / path).unlink()
                    self.refuse("altered or missing: " + path, archive)
            (archive / path).write_bytes(saved)
        self.assertEqual(self.trace(directory=archive), self.trace())

    def test_evidence_that_the_run_replaced_or_withdrew_does_not_block_its_trace(self):
        def alter(artifact):
            (self.directory / artifact["path"]).write_text("altered")

        self.begin(CLAUDE)
        self.work()
        self.call("integrate")
        alter(self.state()["checks"][0]["outputs"][0])
        self.call("integrate")      # This withdraws the altered result and runs the check again.
        self.work(FACTORY_FIXTURE_VERDICT="fail")
        self.assertEqual(len(self.state()["alterations"]), 1)
        self.call("repair")
        self.work()
        self.call("integrate")
        alter(self.state()["checks"][1]["outputs"][0])
        for invocation in self.state()["invocations"][:2]:
            alter(invocation["settlement"]["report"])
        self.work()
        self.call("complete")
        self.assertEqual([worker["outcome"] for worker in self.trace()["workers"]], ["registered"] * 4)

    def test_a_run_that_cannot_be_traced_prints_no_trace(self):
        self.begin(CLAUDE)
        self.refuse("is still building")
        launch = self.work()
        self.call("integrate")
        self.refuse("is still verifying")
        self.call("cancel")
        self.refuse("", self.area / "absent")
        record, output = self.directory / "run.json", Path(launch["capture_directory"]) / "stdout.jsonl"
        for path, changed, message in (
                (record, record.read_bytes()[:-9], "run record"),
                (record, record.read_bytes().replace(b"cancelled", b"complete!"), "run.json"),
                (record, json.dumps(self.state()).encode(), "run"),
                (record, run_record({**self.state(), "run_id": "another"}).encode(), "run"),
                (output, output.read_bytes() + b"\n", "is altered or missing")):
            with self.subTest(path=path.name, message=message):
                saved = path.read_bytes()
                path.write_bytes(changed)
                self.refuse(message)
                path.write_bytes(saved)
        self.trace()


class UploadTests(TracingCase):
    def setUp(self):
        super().setUp()
        write_python_command(self.area / "langsmith", LANGSMITH)

    def configure(self):
        for key, value in (("langsmithEuProject", "fixture-project"), ("langsmithProfile", "fixture-eu")):
            git(self.root, "config", "--local", "neumannFactory." + key, value)

    def requests(self):
        path = self.area / "requests.jsonl"
        lines = path.read_text().splitlines() if path.exists() else []
        path.unlink(missing_ok=True)
        return [json.loads(line) for line in lines]

    def test_only_the_flag_uploads_and_a_second_upload_uses_the_same_identities(self):
        self.finish(CLAUDE)
        self.configure()
        trace = self.trace()
        self.assertEqual(self.requests(), [])
        link = "https://eu.smith.langchain.com/trace/" + trace["id"]
        accounts = {"LANGSMITH_API_KEY": "key", "LANGCHAIN_API_KEY": "key", "LANGSMITH_WORKSPACE_ID": "other"}
        uploaded = self.run_tracer("--langsmith", **accounts)
        self.assertEqual(json.loads(uploaded.stdout), trace)
        self.assertEqual(uploaded.stderr, f"Uploaded to LangSmith: {link}\n")
        sent, asked = self.requests()
        self.assertEqual(sent["args"], ["api", "runs/batch", "-X", "POST", "--input", "-"])
        self.assertIn("fixture-project", asked["args"])
        spans = sent["body"]["post"]
        workers = trace["workers"]
        self.assertEqual([span["id"] for span in spans],
                         [trace["id"], *(step["id"] for step in trace["steps"]),
                          *(part["id"] for worker in workers for part in (worker, *worker["steps"]))])
        self.assertEqual({(span["trace_id"], span["session_name"]) for span in spans}, {(trace["id"], "fixture-project")})
        orders = {}
        for span in spans:
            parent = orders.get(span.get("parent_run_id"))      # A parent comes first.
            self.assertEqual(parent is None, span["id"] == trace["id"])
            prefix, _, own = span["dotted_order"].rpartition(".")
            self.assertEqual((prefix, own[-36:]), (parent or "", span["id"]))
            orders[span["id"]] = span["dotted_order"]
        self.assertEqual([span["run_type"] for span in spans if span["run_type"] != "chain"], ["llm", "tool"] * 2)
        self.assertNotIn("PRIVATE_FIXTURE", json.dumps(spans))
        self.run_tracer("--langsmith")
        self.assertEqual(self.requests()[0], sent)

    def test_a_failed_upload_keeps_the_printed_trace_and_names_the_problem(self):
        self.finish(CLAUDE)
        trace = self.trace()

        def fail(message, **env):
            failed = self.run_tracer("--langsmith", expected=1, **env)
            self.assertEqual(json.loads(failed.stdout), trace)
            self.assertTrue(failed.stderr.startswith("Not uploaded: "), failed.stderr)
            self.assertIn(message, failed.stderr)

        fail("neumannFactory.langsmithEuProject is missing")
        self.configure()
        fail("exit status 1. no access", LANGSMITH_FIXTURE_FAIL="no access")
        self.assertEqual(self.requests(), [])
        for reply in ("not JSON", '{"url": "https://elsewhere.invalid/"}', "[]"):
            with self.subTest(reply=reply):
                self.assertIn("LangSmith gave no link yet", self.run_tracer("--langsmith", LANGSMITH_FIXTURE_LINK=reply).stderr)
        (self.area / "langsmith").unlink()
        os.symlink(shutil.which("git"), self.area / "git")
        fail("The LangSmith CLI did not start", PATH=str(self.area))    # Never find a real one.

    def test_a_run_outlives_its_checkout_and_uploads_from_another_of_the_project(self):
        self.finish(CLAUDE)
        self.configure()
        archive = shutil.copytree(self.directory, self.area / "archive" / self.run_id)
        moved = self.root.rename(self.area / "moved")
        refused = self.run_tracer("--langsmith", directory=archive, expected=1)
        self.assertIn("The checkout of this run is gone", refused.stderr)
        self.assertEqual(self.requests(), [])
        self.assertIn("Uploaded to LangSmith: https://", self.run_tracer("--langsmith", directory=archive, cwd=moved).stderr)
        config = json.loads((moved / ".agent/project.json").read_bytes())
        (moved / ".agent/project.json").write_text(json.dumps(config | {"project_id": "another"}))
        self.requests()
        self.run_tracer("--langsmith", directory=archive, cwd=moved, expected=1)
        self.assertEqual(self.requests(), [])


class DeliveryWithoutTracingTests(TracingCase):
    def test_earlier_tracing_settings_change_nothing(self):
        for name in ("langsmith", "plugin"):
            write_python_command(self.area / name, "from pathlib import Path\nPath(__file__).with_name('sent').touch()\n")
        self.fixture_executable("claude", before="""
            import json, os, sys
            from pathlib import Path
            if sys.argv[1] == "-p":
                with Path(__file__).with_name("launches.jsonl").open("a") as log:
                    print(json.dumps({"argv": sys.argv[1:], "env": dict(os.environ)}), file=log)
            """)

        def deliver():
            """Return what one delivery launched, answered and recorded, without its own IDs and times."""
            started = self.create_run(*self.start_settings({role: CLAUDE for role in ("builder", "verifier")}))
            answers = [started, self.work(), self.call("integrate"), self.work(), self.call("complete")]
            launches = [json.loads(line) for line in (self.area / "launches.jsonl").read_text().splitlines()]
            (self.area / "launches.jsonl").unlink()
            for launch in launches:
                launch["argv"][launch["argv"].index("--session-id") + 1] = "own"
                launch["env"].pop("NEUMANN_FACTORY_WORKER_RUN", None)
            records = [json.loads(path.read_bytes()) for path in sorted(self.directory.glob("artifacts/*/invocation.json"))]
            files = sorted(path.name for path in self.directory.rglob("*") if path.is_file())
            return launches, [shape(value) for value in (*answers, *records, self.state())], files

        def shape(value):
            if isinstance(value, dict):
                return {key: shape(item) for key, item in value.items()}
            return [shape(item) for item in value] if isinstance(value, list) else type(value).__name__

        expected = deliver()
        for key, value in (("tracingPlugin", str(self.area / "plugin")), ("langsmithRunTracing", "true"),
                           ("langsmithEuProject", "fixture-project"), ("langsmithProfile", "fixture-eu"),
                           ("langsmithNativePlugin", "/missing/native"), ("langsmithCodexNesting", "true")):
            git(self.root, "config", "--local", "neumannFactory." + key, value)
        with patch.dict(os.environ, TRACE_TO_LANGSMITH="true"):
            self.assertEqual(deliver(), expected)
        self.assertFalse((self.area / "sent").exists())

    def test_no_delivery_module_imports_tracing(self):
        paths = [SOURCE / "neumann-factory", *(SOURCE / "neumann_factory").glob("*.py")]
        for path in paths:
            if path.name == "tracing.py":
                continue
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = [getattr(node, "module", None) or "", *(alias.name for alias in node.names)]
                    self.assertFalse([name for name in names if "tracing" in name.split(".")], path.name)
