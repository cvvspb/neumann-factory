"""Tracing plugins, LangSmith publication and nesting."""
import fcntl
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from textwrap import dedent
import time
from unittest.mock import Mock, patch
import uuid

from commands import write_python_command
from factory_case import SOURCE, commit, FactoryCase, git, run_record
from neumann_factory import tracing


class TracingTests(FactoryCase):
    def nesting_capture(self, adapter):
        self.start()
        state = self.state()
        session, chat, turn, dispatch = (str(uuid.uuid4()) for _ in range(4))
        parent = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"langsmith-codex:{chat}:{turn}:0"))
        record = {"project_root": str(self.root.resolve()), "run_id": self.run_id,
                  "project_id": state["project_id"], "finished_at": state["updated_at"],
                  "assignment_id": 1, "attempt": 1, "exit_status": 0,
                  "assignment_sha256": state["assignments"][0]["sha256"],
                  "original_assignment_sha256": state["assignments"][0]["sha256"],
                  "claude_session_id": session, "coordinator_trace_id": parent, "dispatch_id": dispatch,
                  "capture_id": dispatch, "resumed": False,
                  "coordinator_chat_id": chat, "coordinator_turn_id": turn,
                  "worker_role": "verifier", "langsmith_native_plugin": True,
                  "started_at": state["created_at"]}
        directory = self.directory.resolve() / "artifacts" / ("verifier-" + dispatch)
        directory.mkdir(parents=True)
        (directory / "invocation.json").write_text(json.dumps(record))
        (directory / "events.jsonl").write_text("".join(
            json.dumps({**record, "event": kind, "timestamp": record[when]}) + "\n"
            for kind, when in (("worker_dispatched", "started_at"), ("worker_outcome", "finished_at"))
        ))
        publication = {"status": "submitted", "trace_id": dispatch, "api_url": adapter["EU_LANGSMITH_API"],
                       "claude_session_id": session, "trace_start_time": record["started_at"],
                       "project": "fixture-project", "profile": "fixture-eu"}
        (directory / "langsmith.json").write_text(json.dumps(publication))
        return directory, record, publication

    def test_nesting_waits_for_visibility_and_uses_original_capture_and_destination(self):
        adapter = runpy.run_path(str(SOURCE / "tracing/langsmith.py"))
        directory, record, publication = self.nesting_capture(adapter)
        self.call("cancel")
        original_state = (directory.parent.parent / "run.json").read_bytes()
        self.start()
        replacement_state = (self.directory / "run.json").read_bytes()
        # A second capture with the same name cannot redirect the original job.
        duplicate = self.directory / "artifacts" / directory.name
        duplicate.mkdir(parents=True)
        (duplicate / "invocation.json").write_text(json.dumps(record))
        git(self.root, "config", "--local", "neumannFactory.langsmithEuProject", "other")
        git(self.root, "config", "--local", "neumannFactory.langsmithProfile", "other-eu")

        project_id = str(uuid.uuid4())
        nested_id = str(uuid.uuid4())
        parent = record["coordinator_trace_id"]
        worker = record["dispatch_id"]
        url = "https://eu.smith.langchain.com/trace/" + worker
        cloud = Mock(side_effect=[OSError("parent not yet visible"), *(json.dumps(result) for result in (
            {"session_id": project_id}, {"session_id": project_id}, {"url": url}, {"runs": []}, [], None,
            {"session_id": project_id}, {"session_id": project_id}, [{"run_id": nested_id}],
        ))])
        clock = Mock(monotonic=Mock(return_value=0))
        nest = adapter["nest_worker_trace"]
        with (self.runs / ".coordinator.lock").open() as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with patch.dict(nest.__globals__, {"langsmith_cli": cloud, "time": clock,
                                               "worker_children": Mock(return_value=[{"id": nested_id}])}):
                self.assertEqual(nest(self.root.resolve(), directory, record, publication), 0)
                self.assertEqual(nest(self.root.resolve(), directory, record, publication), 0)
        self.assertEqual(clock.sleep.call_count, 2)
        self.assertEqual([request.args[0] for request in cloud.call_args_list], ["fixture-eu"] * 10)
        self.assertEqual(cloud.call_args_list[1].args[2], "runs/" + parent)
        self.assertEqual(cloud.call_args_list[2].args[2], "runs/" + worker)
        self.assertIn("fixture-project", cloud.call_args_list[3].args)
        self.assertEqual(cloud.call_args_list[6].kwargs["payload"], {"post": [{"id": nested_id}]})
        self.assertEqual(json.loads((directory / "codex-nesting.json").read_bytes()), {
            "status": "submitted", "coordinator_trace_id": parent, "worker_trace_id": worker,
            "nested_run_id": nested_id, "span_count": 1,
        })
        self.assertFalse((duplicate / "codex-nesting.json").exists())
        self.assertEqual(json.loads((directory / "langsmith.json").read_bytes()), publication)
        self.assertEqual((directory.parent.parent / "run.json").read_bytes(), original_state)
        self.assertEqual((self.directory / "run.json").read_bytes(), replacement_state)

    def test_nesting_refuses_changed_capture_events_and_receipts_before_cloud_access(self):
        adapter = runpy.run_path(str(SOURCE / "tracing/langsmith.py"))
        directory, record, publication = self.nesting_capture(adapter)
        cloud = Mock()
        nest = adapter["nest_worker_trace"]
        def reject(path, changed, message):
            before = path.read_bytes()
            path.write_bytes(changed)
            with self.assertRaisesRegex(adapter["Refused"], message):
                nest(self.root.resolve(), directory, record, publication)
            self.assertEqual(path.read_bytes(), changed)
            path.write_bytes(before)

        with patch.dict(nest.__globals__, {"langsmith_cli": cloud}):
            manifest = directory / "invocation.json"
            for key in ("project_root", "run_id", "project_id", "claude_session_id", "worker_role", "finished_at"):
                with self.subTest(key=key):
                    reject(manifest, json.dumps(record | {key: "stale"}).encode(), "match the original")
            state_path = self.directory / "run.json"
            state = self.state()
            state["assignments"][0]["sha256"] = "stale"
            reject(state_path, run_record(state).encode(), "saved input fingerprint")
            state = self.state()
            state["assignments"][0]["attempt"] = 0
            reject(state_path, run_record(state).encode(), "match an assignment and attempt")
            events = directory / "events.jsonl"
            reject(events, events.read_bytes().replace(b'"worker_role": "verifier"', b'"worker_role": "builder"'),
                   "dispatch events")
            receipt = directory / "langsmith.json"
            for field in ("trace_id", "claude_session_id", "trace_start_time", "api_url", "project", "profile"):
                with self.subTest(field=field):
                    reject(receipt, json.dumps(publication | {field: "stale"}).encode(),
                           "different dispatch|destination does not match")
            nesting = directory / "codex-nesting.json"
            with (directory / ".codex-nesting.lock").open("a") as held:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.assertEqual(nest(self.root.resolve(), directory, record, publication), 0)
                self.assertFalse(nesting.exists())
            nesting.touch()
            reject(nesting, b'{"status":"submitted","worker_trace_id":"stale"}', "different dispatch")
        cloud.assert_not_called()

    def test_nesting_stops_when_deselected_or_when_the_retry_window_expires(self):
        adapter = runpy.run_path(str(SOURCE / "tracing/langsmith.py"))
        directory, record, publication = self.nesting_capture(adapter)
        nest = adapter["nest_worker_trace"]
        receipt = directory / "codex-nesting.json"
        for selection in ("off", str(self.area / "other-plugin")):
            git(self.root, "config", "--local", "neumannFactory.tracingPlugin", selection)
            with patch.dict(nest.__globals__, {"langsmith_cli": Mock()}) as globals_:
                self.assertEqual(nest(self.root.resolve(), directory, record, publication), 1)
                globals_["langsmith_cli"].assert_not_called()
            self.assertEqual(json.loads(receipt.read_bytes())["status"], "paused")
            receipt.unlink()

        git(self.root, "config", "--local", "neumannFactory.tracingPlugin", "langsmith")
        cloud = Mock(side_effect=OSError("fixture disagrees with hosted visibility"))
        elapsed = 0
        def sleep(delay):
            nonlocal elapsed
            elapsed += delay
        clock = Mock(monotonic=Mock(side_effect=lambda: elapsed), sleep=Mock(side_effect=sleep))
        with patch.dict(nest.__globals__, {"langsmith_cli": cloud, "time": clock}):
            self.assertEqual(nest(self.root.resolve(), directory, record, publication), 1)
            initial_calls = cloud.call_count
            self.assertGreater(initial_calls, 1)
            self.assertEqual(nest(self.root.resolve(), directory, record, publication), 1)
            self.assertEqual(cloud.call_count, initial_calls)
        self.assertEqual(elapsed, 3600)
        self.assertEqual(json.loads(receipt.read_bytes())["status"], "failed")

    def test_unpublished_or_ineligible_captures_do_not_start_nesting(self):
        adapter = runpy.run_path(str(SOURCE / "tracing/langsmith.py"))
        directory, record, publication = self.nesting_capture(adapter)
        with patch("os.fork") as fork:
            for change in ({"langsmith_native_plugin": False}, {"coordinator_trace_id": None},
                           {"coordinator_turn_id": None}, {"interrupted": True}):
                adapter["queue_nesting"](self.root, directory, record | change, publication)
            adapter["queue_nesting"](self.root, directory, record, publication | {"status": "failed"})
            fork.assert_not_called()
        self.assertFalse((directory / "codex-nesting.json").exists())

    def test_worker_publication_validates_and_deduplicates_receipts_under_lock(self):
        adapter = runpy.run_path(str(SOURCE / "tracing/langsmith.py"))
        directory, record, publication = self.nesting_capture(adapter)
        receipt = directory / "langsmith.json"
        destination = {key: publication[key] for key in ("project", "profile")}
        publish = adapter["publish_eu_trace"]
        with patch("subprocess.run") as submit:
            for status in ("submitted", "failed"):
                previous = {**publication, "status": status}
                receipt.write_text(json.dumps(previous))
                before = receipt.read_bytes()
                self.assertEqual(publish(destination, directory, record, {}), (previous, False))
                self.assertEqual(receipt.read_bytes(), before)
            with self.assertRaisesRegex(adapter["Refused"], "destination does not match"):
                publish({**destination, "project": "other"}, directory, record, {})
            with (directory / "events.jsonl").open("rb") as held:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                with self.assertRaisesRegex(adapter["Refused"], "Another publication"):
                    publish(destination, directory, record, {})
            submit.assert_not_called()

    def test_nesting_binds_the_active_full_desktop_turn(self):
        from neumann_factory.tracing import coordinator_context
        session = "00000000-0000-4000-8000-000000000001"
        turn = "00000000-0000-4000-8000-000000000002"
        home = self.area / "codex"
        rollout = home / "sessions" / "2026" / "11" / "24" / ("rollout-test-" + session + ".jsonl")
        rollout.parent.mkdir(parents=True)
        messages = [
            {"type": "session_meta", "payload": {"id": session, "originator": "Codex Desktop"}},
            {"type": "event_msg", "payload": {"type": "task_started", "turn_id": turn}},
            {"type": "response_item", "payload": {"text": "x" * 70000}},
        ]
        message_text = "".join(json.dumps(entry) + "\n" for entry in messages)
        rollout.write_text(message_text + "{")
        privacy = home / "langsmith_state_privacy.json"
        def mode(value):
            privacy.write_text(json.dumps({"threads": {session: {"turns": {turn: value}}}}))
        mode("full")
        git(self.root, "config", "--local", "neumannFactory.langsmithCodexNesting", "true")
        adapter = runpy.run_path(str(SOURCE / "tracing/langsmith.py"))
        def context():
            dispatch = coordinator_context()
            return adapter["nesting_context"](self.root, dispatch, dispatch.get("originator"))
        with patch.dict(os.environ, {"CODEX_THREAD_ID": session, "CODEX_HOME": str(home)}):
            binding = context()
            self.assertEqual(binding["coordinator_turn_id"], turn)
            self.assertEqual(binding["coordinator_chat_id"], session)
            mode("metadata")
            self.assertEqual(context(), {})
            mode("full")
            for originator in ("codex_cli_rs", "codex_work_desktop"):
                with self.subTest(originator=originator):
                    rollout.write_text(message_text.replace("Codex Desktop", originator))
                    self.assertEqual(coordinator_context()["coordinator_turn_id"], turn)
                    self.assertEqual(context(), {})
            ended = {"type": "event_msg", "payload": {"type": "task_complete", "turn_id": turn}}
            rollout.write_text(message_text + json.dumps(ended) + "\n")
            self.assertEqual(context(), {})
            aborted = {"type": "event_msg", "payload": {"type": "turn_aborted", "turn_id": turn}}
            rollout.write_text(message_text + json.dumps(aborted) + "\n")
            self.assertNotIn("coordinator_turn_id", coordinator_context())

    def test_nested_worker_copies_keep_hierarchy_and_exclude_usage(self):
        capture = runpy.run_path(str(SOURCE / "tracing/langsmith.py"))
        chat = "00000000-0000-4000-8000-000000000010"
        coordinator = "00000000-0000-4000-8000-000000000011"
        worker = "00000000-0000-4000-8000-000000000012"
        turn = "00000000-0000-4000-8000-000000000013"
        model = "00000000-0000-4000-8000-000000000014"
        tool = "00000000-0000-4000-8000-000000000015"
        session = "00000000-0000-4000-8000-000000000016"
        project = "00000000-0000-4000-8000-000000000017"
        when = "2026-11-24T21:40:00Z"
        parent = {"id": coordinator, "trace_id": coordinator, "session_id": project, "name": "openai.codex",
                  "dotted_order": "20261124T214000000000Z" + coordinator,
                  "extra": {"metadata": {"thread_id": chat}}}
        metadata = {"project_id": "fixture", "run_id": "run", "assignment_id": 1,
                    "attempt": 2, "coordinator_chat_id": chat}
        record = {**metadata, "coordinator_trace_id": coordinator, "dispatch_id": worker,
                  "claude_session_id": session, "worker_role": "verifier"}
        def span(identity, name, kind, ancestor):
            return {"run_id": identity, "name": name, "run_type": kind, "trace_id": worker,
                    "parent_run_id": ancestor, "custom_metadata": {**metadata, "thread_id": session},
                    "inputs": {"input": "published"}, "outputs": {"output": "redacted"},
                    "token_usage": {"total_tokens": 200}, "start_time": when, "end_time": when}
        original = [span(worker, "Factory Claude dispatch", "chain", None),
                    span(turn, "Claude Code Turn", "chain", worker),
                    span(model, "Claude", "llm", turn), span(tool, "Bash", "tool", turn)]
        url = "https://eu.smith.langchain.com/trace/" + worker
        make = capture["worker_children"]
        copies = make(original, record, parent, project, url)
        self.assertEqual(copies, make(list(reversed(original[:2])) + original[2:], record, parent, project, url))
        root, copied_turn, copied_model, copied_tool = copies
        self.assertEqual(root["name"], "Claude verifier")
        self.assertEqual(root["parent_run_id"], coordinator)
        self.assertEqual(root["outputs"]["worker_trace_url"], url)
        self.assertIsNone(original[0]["parent_run_id"])
        self.assertEqual(original[0]["custom_metadata"]["thread_id"], session)
        for child in (copied_model, copied_tool):
            self.assertEqual(child["parent_run_id"], copied_turn["id"])
            self.assertEqual(child["trace_id"], coordinator)
            self.assertEqual(child["extra"]["metadata"]["thread_id"], chat)
            self.assertNotIn("token_usage", child)
            self.assertEqual(child["outputs"]["output"], "redacted")
        parent["extra"]["metadata"]["ls_tracing_mode"] = "metadata"
        with self.assertRaises(capture["Refused"]):
            make(original, record, parent, project, url)

    def test_factory_trace_exists_before_dispatch_and_links_without_changing_worker_thread(self):
        write_python_command(self.area / "langsmith", dedent("""\
            import json
            import os
            from pathlib import Path
            import sys
            assert os.environ["LANGSMITH_PROFILE"] == "fixture-eu"
            assert os.environ["LANGSMITH_ENDPOINT"] == "https://eu.api.smith.langchain.com"
            assert "LANGSMITH_API_KEY" not in os.environ
            args = sys.argv[1:]
            if args[:3] == ["--format", "json", "runs"]:
                print(json.dumps({"url": "https://eu.smith.langchain.com/trace/" + args[args.index("--trace-id") + 1]}))
            else:
                with Path(__file__).with_name("requests.jsonl").open("a") as log:
                    print(json.dumps({"args": args, "body": json.load(sys.stdin)}), file=log)
            """))
        for key, value in (("langsmithRunTracing", "true"), ("langsmithEuProject", "fixture-project"),
                           ("langsmithProfile", "fixture-eu")):
            git(self.root, "config", "--local", "neumannFactory." + key, value)
        chat = "00000000-0000-4000-8000-000000000031"
        with patch.dict(os.environ, {"CODEX_THREAD_ID": chat, "PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                    "LANGSMITH_API_KEY": "private-fixture-key"}):
            start = self.create_run()
            trace = start["langsmith"]["trace_id"]
            self.assertEqual(start["langsmith"]["status"], "submitted")
            self.assertFalse((self.directory / "artifacts").exists())
            self.call("resume", "--takeover")
            self.call("cancel", "PRIVATE_FIXTURE_REASON")
            state_path = self.directory / "run.json"
            state_bytes = state_path.read_bytes()
            worker_id = "00000000-0000-4000-8000-000000000032"
            worker_session = "00000000-0000-4000-8000-000000000033"
            worker_spans = [{"trace_id": worker_id, "extra": {"metadata": {"thread_id": worker_session}}}]
            launcher = runpy.run_path(str(SOURCE / "tracing/langsmith.py"))
            launcher["link_factory_trace"](
                self.directory / "artifacts" / ("claude-" + worker_session),
                {"profile": "fixture-eu", "project": "fixture-project", "trace_id": worker_id},
                {"project_id": "fixture-one", "run_id": self.run_id, "assignment_id": 1, "attempt": 1,
                 "claude_session_id": worker_session, "started_at": self.state()["created_at"],
                 "finished_at": self.state()["updated_at"], "exit_status": 0},
                worker_spans,
            )
        recorded = (self.area / "requests.jsonl").read_text()
        self.assertNotIn("PRIVATE_FIXTURE", recorded)
        created, blocked, closed = map(json.loads, recorded.splitlines())
        root, = created["body"]["post"]
        self.assertEqual(root["id"], trace)
        self.assertEqual(root["extra"]["metadata"]["coordinator_chat_id"], chat)
        label = self.run_id.replace("-", " ")
        self.assertEqual(root["inputs"], {"input": f"Codex coordinator · {label}"})
        self.assertEqual(root["extra"]["metadata"]["run_id"], self.run_id)
        self.assertEqual(root["outputs"]["output"], "Building")
        self.assertNotIn("end_time", root)
        checkpoint, = blocked["body"]["post"]
        self.assertEqual(checkpoint["parent_run_id"], trace)
        self.assertEqual(checkpoint["outputs"]["blocker_count"], 0)
        self.assertEqual(checkpoint["outputs"]["phase"], "building")
        self.assertEqual(checkpoint["outputs"]["output"], "Building")
        self.assertEqual(closed["args"][1], "runs/" + trace)
        self.assertEqual(closed["body"]["outputs"]["phase"], "cancelled")
        self.assertEqual(closed["body"]["outputs"]["output"], "Cancelled")
        self.assertIn("end_time", closed["body"])
        self.assertEqual(state_path.read_bytes(), state_bytes)
        worker, link = worker_spans
        self.assertEqual(worker["extra"]["metadata"]["thread_id"], worker_session)
        self.assertEqual(worker["extra"]["metadata"]["factory_trace_id"], trace)
        self.assertEqual(link["parent_run_id"], trace)
        self.assertEqual(link["outputs"]["worker_trace_url"], "https://eu.smith.langchain.com/trace/" + worker_id)

    def test_installed_plugin_observes_work_with_langsmith_absent(self):
        # Exercise run updates and launches without the bundled adapter or EU CLI.
        self.framework = shutil.copytree(self.framework, self.area / "standalone")
        shutil.rmtree(self.framework / "tracing")
        self.fixture_executable("claude")
        recorder = self.fixture_executable("record_trace")
        os.symlink(shutil.which("git"), self.area / "git")
        for key, value in (("langsmithRunTracing", "true"), ("langsmithEuProject", "private-project"),
                           ("langsmithProfile", "private-profile"), ("langsmithNativePlugin", "/missing/native"),
                           ("langsmithCodexNesting", "true"), ("tracingPlugin", str(recorder))):
            git(self.root, "config", "--local", "neumannFactory." + key, value)
        home = self.area / "codex"
        chat = "00000000-0000-4000-8000-000000000021"
        turn = "00000000-0000-4000-8000-000000000022"
        root_session = "00000000-0000-4000-8000-000000000023"
        rollout = home / "sessions" / "2026" / "11" / "26" / ("rollout-test-" + chat + ".jsonl")
        rollout.parent.mkdir(parents=True)
        def append(kind, **fields):
            with rollout.open("a") as out:
                print(json.dumps({"type": kind, "payload": fields}), file=out)
        append("session_meta", id=chat, originator="codex_cli_rs")
        append("event_msg", type="task_started", turn_id=turn)
        env = {"PATH": str(self.area), "TRACE_FIXTURE_PROJECT": str(self.root), "CODEX_THREAD_ID": chat,
               "CODEX_SESSION_ID": root_session, "CODEX_HOME": str(home),
               "FACTORY_FIXTURE_EXIT": "17"}
        builder = {"runtime": "claude-code", "model": "requested-alias", "effort": "high"}
        with patch.dict(os.environ, env):
            self.create_run(*self.start_settings({"builder": builder}))
            for model in ("claude-alpha", "claude-beta", ""):
                if not model:
                    append("event_msg", type="task_complete", turn_id=turn)
                with patch.dict(os.environ, {"FACTORY_OBSERVED_MODEL": model,
                                            "FACTORY_RESPONSE_MODEL": "claude-fallback" if model else ""}):
                    result = self.dispatch("--role", "builder", expected=17)
                    summary = json.loads(result.stdout)
                    self.assertEqual(summary["exit_status"], 17)
                    self.assertIn("PRIVATE_FIXTURE_RESULT", (Path(summary["capture_directory"]) / "report.json").read_text())
            append("event_msg", type="task_started", turn_id=turn)
            git(self.root, "config", "--local", "neumannFactory.tracingPlugin", "off")
            local = json.loads(self.dispatch(expected=17).stdout)
            self.assertEqual((local["coordinator_chat_id"], local["coordinator_turn_id"]), (chat, turn))
            self.assertNotIn(local["claude_session_id"], {chat, root_session})
            with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "00000000-0000-4000-8000-000000000024"}):
                ambiguous = json.loads(self.dispatch(expected=17).stdout)
                self.assertNotIn("coordinator_chat_id", ambiguous)
                self.assertNotIn("coordinator_turn_id", ambiguous)
            git(self.root, "config", "--local", "neumannFactory.tracingPlugin", str(recorder))
            self.call("integrate")
            self.call("repair")
            self.call("cancel", "PRIVATE_FIXTURE_REASON")
        raw = (self.area / "observations.jsonl").read_text()
        for private in ("PRIVATE_FIXTURE", self.assignment.read_text().strip(), "requested-alias",
                        "private-profile", str(self.root), "langsmith", "msg_fixture", "call_fixture"):
            self.assertNotIn(private, raw)
        events = list(map(json.loads, raw.splitlines()))
        self.assertEqual([x["event"] for x in events],
                         ["run_started"] + ["worker_dispatched", "run_checkpoint", "worker_outcome"] * 3 + ["run_checkpoint"] * 3)
        self.assertEqual([events[i]["phase"] for i in (0, -3, -2, -1)],
                         ["building", "verifying", "building", "cancelled"])
        self.assertEqual([events[i]["coordinator_chat_id"] for i in (0, -1)], [chat, chat])
        for event in events:
            self.assertEqual([event[k] for k in ("version", "project_id", "run_id", "assignment_id")],
                             [1, "fixture-one", self.run_id, 1])
        self.assertEqual([event["attempt"] for event in events], [1] * 11 + [2, 2])
        for index, model in ((1, "claude-alpha"), (4, "claude-beta"), (7, None)):
            dispatch, outcome = events[index], events[index + 2]
            self.assertEqual(dispatch["dispatch_id"], outcome["dispatch_id"])
            self.assertEqual(dispatch["worker_session_id"], outcome["worker_session_id"])
            self.assertEqual(outcome["exit_status"], 17)
            self.assertEqual(outcome.get("model"), model)
            self.assertEqual([m["model"] for m in outcome["models"]], ["claude-fallback"] if model else [])
            self.assertEqual([(tool["name"], tool["outcome"]) for tool in outcome["tools"]], [("Read", "returned")])
            for event in (dispatch, outcome):
                self.assertEqual([event[k] for k in ("worker_role", "runtime", "coordinator_chat_id")],
                                 ["builder", "claude-code", chat])
                self.assertEqual(event.get("coordinator_turn_id"), turn if model else None)
        self.assertFalse((self.directory / "langsmith-run.json").exists())

    def test_trace_failures_leave_worker_and_completion_outcomes_intact(self):
        recorder = self.fixture_executable("record_trace")
        self.fixture_executable("claude")
        key = "neumannFactory.tracingPlugin"
        git(self.root, "config", "--local", key, str(self.area / "missing-plugin"))
        self.start()
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"], "FACTORY_FIXTURE_EXIT": "17",
               "TRACE_FIXTURE_PROJECT": str(self.root)}
        with patch.dict(os.environ, env):
            missing = self.dispatch(expected=17)
            self.assertIn("missing-plugin", missing.stderr)
            self.assertEqual(json.loads(missing.stdout)["exit_status"], 17)
            git(self.root, "config", "--local", key, str(recorder))
            call = tracing.tracing_call
            with patch.dict(os.environ, {"TRACE_FIXTURE_TIMEOUT": "worker_outcome"}), patch.object(
                    tracing, "tracing_call", lambda *args, **options: call(*args[:3], 1, **options)):
                timeout = self.dispatch(expected=17)
            self.assertIn("timed out", timeout.stderr)
            self.assertEqual(json.loads(timeout.stdout)["exit_status"], 17)
            with patch.dict(os.environ, {"TRACE_FIXTURE_FAIL": "worker_dispatched"}):
                failure = self.dispatch(expected=17)
            self.assertIn("exit status 23", failure.stderr)
            with patch.dict(os.environ, {"TRACE_FIXTURE_FAIL": "run_checkpoint"}):
                self.report()
            self.assertEqual(self.state()["invocations"][-1]["role"], "verifier")

            self.assertTrue(self.state()["checks"][-1]["eligible"])
            with patch.dict(os.environ, {"TRACE_FIXTURE_FAIL": "run_completed"}):
                self.assertEqual(self.call("complete")["phase"], "complete")
        child = int((self.area / "callback-child").read_text())
        deadline = time.monotonic() + 5
        while subprocess.run(["ps", "-p", str(child)], capture_output=True).returncode == 0:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.02)

    def test_off_suppresses_old_receipt_hooks(self):
        self.start()
        # This deliberately unreadable receipt belongs to the earlier selection.
        receipt = self.directory / "langsmith-run.json"
        receipt.write_text("old receipt")
        self.fixture_executable("claude")
        write_python_command(self.area / "langsmith", "from pathlib import Path\nPath(__file__).with_name('sent').touch()\n")
        for key, value in (("langsmithRunTracing", "true"), ("langsmithEuProject", "saved"),
                           ("langsmithProfile", "saved"), ("langsmithNativePlugin", "/missing/native"),
                           ("langsmithCodexNesting", "true"), ("tracingPlugin", "off")):
            git(self.root, "config", "--local", "neumannFactory." + key, value)
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "CLAUDE_CODE_SAFE_MODE": "1", "FACTORY_EXPECTED_SAFE_MODE": "1",
                                     "FACTORY_FIXTURE_EXIT": "17"}):
            self.call("resume", "--takeover")
            result = self.dispatch(expected=17)
            self.assertIn("verifier Claude Code with model claude-opus-5-5 and effort high", result.stderr)
            self.assertNotIn("Tracing", result.stderr)
            self.assertFalse(self.call("resume")["mismatches"])
            self.assertTrue(self.state()["checks"][-1]["eligible"])
            self.report()
            self.assertEqual(self.call("complete")["phase"], "complete")
        self.assertEqual(receipt.read_text(), "old receipt")
        self.assertFalse((self.area / "sent").exists())

    def test_missing_native_plugin_falls_back_to_ordinary_dispatch(self):
        self.start()
        self.fixture_executable("claude")
        for key, value in (("langsmithEuProject", "fixture"), ("langsmithProfile", "eu"),
                           ("langsmithNativePlugin", str(self.area / "missing-native"))):
            git(self.root, "config", "--local", "neumannFactory." + key, value)
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "CLAUDE_CODE_SAFE_MODE": "1", "FACTORY_EXPECTED_SAFE_MODE": "1",
                                     "FACTORY_FIXTURE_EXIT": "17"}):
            result = self.dispatch(expected=17)
        self.assertIn("LangSmith tracing", result.stderr)
        self.assertEqual(json.loads(result.stdout)["exit_status"], 17)

    def test_malformed_native_preparation_keeps_original_worker_arguments(self):
        self.start()
        self.fixture_executable("claude")
        plugin = self.area / "langsmith.py"
        git(self.root, "config", "--local", "neumannFactory.tracingPlugin", "langsmith")
        settings = {"argv": [], "remove_env": [], "worker_env": {}, "plugin_env": {}, "capture": {}, "identity": {}}
        malformed = [
            {"argv": None},  # Incomplete response.
            *({**settings, "argv": argv} for argv in (None, "--bare", [1], ["bad\x00argument"])),
            {**settings, "worker_env": {"bad=name": "value"}},
        ]
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "CLAUDE_CODE_SAFE_MODE": "1", "FACTORY_EXPECTED_SAFE_MODE": "1",
                                     "FACTORY_FIXTURE_EXIT": "17"}), patch.object(tracing, "LANGSMITH_PLUGIN", plugin):
            for reply in malformed:
                with self.subTest(reply=reply):
                    plugin.write_text(f"print({json.dumps(reply)!r})\n")
                    result = self.dispatch(expected=17)
                    self.assertIn("LangSmith tracing unavailable", result.stderr)
                    self.assertEqual(json.loads(result.stdout)["exit_status"], 17)

    def test_native_dispatch_uses_existing_checkout_opt_in(self):
        self.create_run()
        self.fixture_executable("claude")
        native = self.root / "native/.claude-plugin/plugin.json"
        native.parent.mkdir(parents=True)
        native.write_text('{"name":"langsmith-tracing"}')
        commit(self.root)
        self.call("integrate")
        plugin = str(native.parents[1].resolve())
        for key, value in (("langsmithEuProject", "fixture"), ("langsmithProfile", "eu"),
                           ("langsmithNativePlugin", "native")):
            git(self.root, "config", "--local", "neumannFactory." + key, value)
        write_python_command(self.area / "langsmith", "import sys\nsys.stdin.read()\n")
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "FACTORY_NATIVE_PLUGIN": plugin, "FACTORY_FIXTURE_EXIT": "17",
                                     "CLAUDE_CODE_SAFE_MODE": "1", "LANGSMITH_API_KEY": "unused"}):
            nested = self.root / "src"
            nested.mkdir()
            result = self.dispatch(expected=17, cwd=nested)
        summary = json.loads(result.stdout)
        self.assertTrue(summary["langsmith_native_plugin"])
        self.assertEqual(summary["langsmith"]["status"], "submitted")

    def test_native_dispatch_starts_nesting_asynchronously_after_successful_publication(self):
        self.fixture_executable("claude")
        os.symlink(shutil.which("git"), self.area / "git")
        chat, turn = (str(uuid.uuid4()) for _ in range(2))
        home = self.area / "codex"
        rollout = home / "sessions/2026/12/19" / f"rollout-test-{chat}.jsonl"
        rollout.parent.mkdir(parents=True)
        rollout.write_text("".join(json.dumps(event) + "\n" for event in (
            {"type": "session_meta", "payload": {"id": chat, "originator": "Codex Desktop"}},
            {"type": "event_msg", "payload": {"type": "task_started", "turn_id": turn}},
        )))
        (home / "langsmith_state_privacy.json").write_text(
            json.dumps({"threads": {chat: {"turns": {turn: "full"}}}}))
        native = self.root / "native/.claude-plugin/plugin.json"
        native.parent.mkdir(parents=True)
        native.write_text('{"name":"langsmith-tracing"}')
        commit(self.root)
        self.start()
        for key, value in (("langsmithEuProject", "fixture"), ("langsmithProfile", "eu"),
                           ("langsmithNativePlugin", "native"), ("langsmithCodexNesting", "true")):
            git(self.root, "config", "--local", "neumannFactory." + key, value)
        write_python_command(self.area / "langsmith", dedent("""\
            import os
            from pathlib import Path
            import sys
            import time

            area = Path(__file__).parent
            if sys.argv[1:3] == ["--profile", "eu"]:
                sys.stdin.read()
                sys.exit(int(os.environ.get("FIXTURE_PUBLISH_EXIT", "0")))
            assert sys.argv[-1] == "GET"
            (area / "waiting").touch()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline and not (area / "release").exists():
                time.sleep(0.01)
            if not (area / "release").exists():
                (area / "lookup-timeout").touch()
            sys.exit(23)
            """))
        env = {"PATH": str(self.area), "FACTORY_FIXTURE_EXIT": "17", "CODEX_HOME": str(home),
               "CODEX_THREAD_ID": chat, "FACTORY_NATIVE_PLUGIN": str(native.parents[1].resolve()),
               "CLAUDE_CODE_SAFE_MODE": "1"}
        state = self.state()
        with patch.dict(os.environ, env):
            with patch.dict(os.environ, {"FIXTURE_PUBLISH_EXIT": "23"}):
                failure = self.dispatch(expected=17, cwd=self.root)  # The bundled plugin writes to the real stderr.
            failed = json.loads(failure.stdout)
            self.assertIn("EU LangSmith submission failed", failure.stderr)
            self.assertEqual(failed["langsmith"]["status"], "failed")
            self.assertFalse((self.area / "waiting").exists())
            failed_directory = Path(failed["capture_directory"])
            self.assertFalse((failed_directory / "codex-nesting.json").exists())
            try:
                summary = json.loads(self.dispatch(expected=17).stdout)
                self.assertEqual(summary["langsmith"]["status"], "submitted")
                directory = Path(summary["capture_directory"])
                receipt = directory / "codex-nesting.json"
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline and not (self.area / "waiting").exists():
                    time.sleep(0.01)
                self.assertTrue((self.area / "waiting").exists())
                self.assertFalse((self.area / "lookup-timeout").exists())
                self.assertEqual(json.loads(receipt.read_bytes())["status"], "pending")
            finally:
                git(self.root, "config", "--local", "neumannFactory.tracingPlugin", "off")
                (self.area / "release").touch()
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and json.loads(receipt.read_bytes())["status"] == "pending":
                time.sleep(0.01)
            self.assertEqual(json.loads(receipt.read_bytes())["status"], "paused")
        self.assertEqual(self.state()["checks"], state["checks"])
        self.assertEqual(self.state()["reports"], state["reports"])
        failures = self.state()["invocations"][len(state["invocations"]):]
        self.assertEqual(len(failures), 2)
        self.assertTrue(all("exit status 17" in item["settlement"]["return_problem"] for item in failures))
