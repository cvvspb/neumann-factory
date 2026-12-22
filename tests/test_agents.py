"""The agents module, exercised through its interface with stand-in CLIs on PATH."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import UUID

from neumann_factory import agents
from stand_in_agents import INHERITED, OTHER_ACCOUNTS, SIGNED_IN, StandInAgents

SESSION, OTHER = str(UUID(int=1)), str(UUID(int=2))
CODEX = {"runtime": "codex", "model": "gpt-6-luna", "effort": "high"}
CLAUDE = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "xhigh"}
CODEX_SETTINGS = ["--model", "gpt-6-luna", "-c", 'model_reasoning_effort="high"']
CLAUDE_SETTINGS = ["--model", "claude-opus-5-5", "--effort", "xhigh"]
def lines(*events):
    return "".join(json.dumps(event) + "\n" for event in events)


class AgentCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.project = self.root / "project"
        self.project.mkdir()
        self.cli = StandInAgents(self.root / "bin")
        installed = self.cli.installed()
        installed.start()
        self.addCleanup(installed.stop)

    def assert_isolated(self, selection):
        env = self.cli.call()["env"]
        self.assertFalse(INHERITED.keys() & env.keys())
        self.assertEqual(env["UNRELATED"], "kept")
        if selection is CLAUDE:
            self.assertFalse(OTHER_ACCOUNTS.keys() & env.keys())


class TurnTests(AgentCase):
    def test_a_turn_opens_or_resumes_a_session_with_the_saved_settings(self):
        claude = ["claude", "-p", "--verbose", "--output-format", "stream-json"]
        cases = (
            (CODEX, None, lambda turn: ["codex", "exec", "--json", *CODEX_SETTINGS, "-"]),
            (CODEX, SESSION, lambda turn: ["codex", "exec", "resume", SESSION, "--json", *CODEX_SETTINGS, "-"]),
            (CLAUDE, None, lambda turn: [*claude, "--session-id", turn.session_id, "--permission-prompts", "none",
                                         *CLAUDE_SETTINGS]),
            (CLAUDE, SESSION, lambda turn: [*claude, "--resume", SESSION, "--permission-prompts", "none",
                                            *CLAUDE_SETTINGS]),
        )
        for selection, resume, argv in cases:
            with self.subTest(runtime=selection["runtime"], resume=resume):
                self.cli.answer("output\n", status=3)
                turn = agents.Turn(selection, self.project, resume)
                captured = self.root / "captured"
                with captured.open("wb") as stdout:
                    self.assertEqual(turn.run(b"Do the work", stdout), 3)
                call = self.cli.call()
                self.assertEqual((call["argv"], call["prompt"]), (argv(turn), "Do the work"))
                self.assertEqual(call["cwd"], str(self.project))
                self.assertEqual(captured.read_text(), "output\n")
                self.assert_isolated(selection)

    def test_tracing_options_and_environment_reach_the_agent(self):
        for selection in (CODEX, CLAUDE):
            with self.subTest(runtime=selection["runtime"]):
                turn = agents.Turn(selection, self.project)
                turn.options.extend(["--extra", "value"])
                turn.env["TRACE"] = "on"
                turn.run(b"")
                self.assertIn("--extra", self.cli.call()["argv"])
                self.assertEqual(self.cli.call()["env"]["TRACE"], "on")

    def test_the_session_is_reported_once_while_the_turn_is_still_running(self):
        openings = ((CODEX, {"type": "thread.started", "thread_id": SESSION}),
                    (CLAUDE, {"type": "system", "subtype": "init", "session_id": SESSION}))
        for selection, opening in openings:
            with self.subTest(runtime=selection["runtime"]):
                self.cli.answer("not JSON\n" + lines({"type": "other"}, opening, opening), delay=0.5)
                reported = []
                status = agents.Turn(selection, self.project).run(
                    b"Take over", on_session=lambda session: reported.append((session, time.monotonic())))
                self.assertEqual((status, [session for session, _ in reported]), (0, [SESSION]))
                self.assertGreater(time.monotonic() - reported[0][1], 0.3)

    def test_a_turn_that_cannot_start_says_so(self):
        started = []

        @contextmanager
        def refuse():
            started.append(True)
            raise agents.Refused("The checkout changed.")
            yield

        with self.assertRaisesRegex(agents.NotStarted, "The checkout changed"):
            agents.Turn(CODEX, self.project).run(b"", starting=refuse)
        for account in (None, [], {"loggedIn": False}, SIGNED_IN | {"authMethod": "api_key"},
                        SIGNED_IN | {"apiProvider": "bedrock"}):
            with self.subTest(account=account):
                self.cli.sign_in(account)
                with self.assertRaisesRegex(agents.NotStarted, "not signed in to a Claude subscription"):
                    agents.Turn(CLAUDE, self.project).run(b"", starting=refuse)
        self.assertEqual(len(started), 1)
        with patch.dict(os.environ, PATH=str(self.root)):
            for selection in (CODEX, CLAUDE):
                with self.subTest(missing=selection["runtime"]), self.assertRaises(agents.NotStarted):
                    agents.Turn(selection, self.project).run(b"")
        self.assertIsNone(self.cli.call())


class ReadTurnTests(unittest.TestCase):
    def read(self, selection, events, *, resumed=False, status=0, stderr=b""):
        stdout = events if isinstance(events, bytes) else lines(*events).encode()
        return agents.read_turn(selection, SESSION, resumed, status, stdout, stderr)

    def test_a_complete_turn_reports_its_session_and_settings(self):
        turns = (
            (CODEX, [{"type": "thread.started", "thread_id": SESSION, "model": "gpt-6-luna"},
                     {"type": "turn.completed", "reasoning_effort": "high"}]),
            (CLAUDE, [{"type": "system", "subtype": "init", "session_id": SESSION, "model": "claude-opus-5-5"},
                      {"type": "assistant", "session_id": SESSION, "message": {"effort": "xhigh"}},
                      {"type": "result", "subtype": "success", "session_id": SESSION}]),
        )
        for selection, events in turns:
            with self.subTest(runtime=selection["runtime"]):
                self.assertEqual(self.read(selection, events), agents.TurnResult(
                    session_id=SESSION, session_initialised=True, observed=dict(selection),
                    resume_unavailable=False, continuable=True, runtime_success=True))
                self.assertFalse(self.read(selection, events[:-1]).continuable)
                self.assertFalse(self.read(selection, events + events[-1:]).runtime_success)

    def test_a_setting_that_differs_from_the_request_is_never_hidden(self):
        events = [{"type": "thread.started", "thread_id": SESSION, "model": "gpt-6-luna"},
                  {"type": "turn.completed", "model": "other"}]
        self.assertEqual(self.read(CODEX, events).observed,
                         {"runtime": "codex", "model": "other", "effort": "unknown"})
        events = [{"type": "system", "subtype": "init", "session_id": SESSION, "model": "claude-opus-5-5"},
                  {"type": "assistant", "session_id": SESSION, "message": {"model": "other", "reasoning_effort": "low"}}]
        self.assertEqual(self.read(CLAUDE, events).observed,
                         {"runtime": "claude-code", "model": "other", "effort": "low"})

    def test_a_failed_turn_can_continue_but_is_no_success(self):
        failed = self.read(CODEX, [{"type": "thread.started", "thread_id": SESSION}, {"type": "turn.failed"}])
        self.assertEqual((failed.continuable, failed.runtime_success), (True, False))
        opening = {"type": "system", "subtype": "init", "session_id": SESSION}
        for ending in ({"is_error": True}, {"subtype": "error_max_turns"}):
            failed = self.read(CLAUDE, [opening, {"type": "result", "session_id": SESSION, **ending}])
            self.assertEqual((failed.continuable, failed.runtime_success), (True, False))

    def test_damaged_or_foreign_output_proves_nothing(self):
        claude = lines({"type": "system", "subtype": "init", "session_id": SESSION},
                       {"type": "result", "session_id": SESSION}).encode()
        codex = lines({"type": "thread.started", "thread_id": SESSION}, {"type": "turn.completed"}).encode()
        for selection, output in ((CLAUDE, claude), (CODEX, codex)):
            self.assertTrue(self.read(selection, output, resumed=True).runtime_success)
            damaged = (output + b"not JSON\n", output + b"[]\n", output.replace(b'{"type"', b'{"type": "x", "type"', 1),
                       output.replace(SESSION.encode(), OTHER.encode()), b"")
            for data in damaged:
                with self.subTest(runtime=selection["runtime"], data=data):
                    result = self.read(selection, data, resumed=True)
                    self.assertFalse(result.session_initialised or result.continuable or result.runtime_success)
                    self.assertFalse(result.resume_unavailable)

    def test_only_the_exact_refusal_means_the_conversation_is_gone(self):
        codex = f"Error: thread/resume: thread/resume failed: no rollout found for thread id {SESSION} (code -32600)"
        claude = f"No conversation found with session ID: {SESSION}"
        refusal = {"type": "result", "subtype": "error_during_execution", "is_error": True, "num_turns": 0,
                   "startup_failure_reason": "resume_target_not_found", "errors": [claude], "session_id": SESSION}
        accepted = ((CODEX, [], codex), (CODEX, [], f"no rollout found for conversation id {SESSION}"),
                    (CODEX, [{"type": "error", "message": codex}], ""), (CLAUDE, [], claude), (CLAUDE, [refusal], claude))
        for selection, events, stderr in accepted:
            with self.subTest(runtime=selection["runtime"], events=events):
                def unavailable(**changed):
                    options = {"resumed": True, "status": 1, "stderr": stderr.encode(), **changed}
                    return self.read(selection, events, **options).resume_unavailable
                self.assertTrue(unavailable())
                self.assertFalse(unavailable(resumed=False))
                self.assertFalse(unavailable(status=2))
                for near in (b"network unavailable", b"\xff" + stderr.encode(), b"Warning.\n" + stderr.encode()):
                    self.assertFalse(unavailable(stderr=near))
        self.assertFalse(self.read(CLAUDE, [refusal], resumed=True, status=1,
                                   stderr=b"\xc2\xa0" + claude.encode()).resume_unavailable)

    def test_an_unexpected_error_shape_is_an_ordinary_failure(self):
        for selection in (CODEX, CLAUDE):
            for event in ({"type": "error", "message": {"reason": "unavailable"}}, {"type": {}}, {"type": ["error"]}):
                for resumed in (False, True):
                    with self.subTest(runtime=selection["runtime"], event=event, resumed=resumed):
                        result = self.read(selection, [event], resumed=resumed, status=1)
                        self.assertFalse(result.resume_unavailable or result.continuable or result.runtime_success)

    def test_the_steps_of_a_claude_session_leave_out_its_content(self):
        def event(kind, **fields):
            return {"type": kind, "session_id": SESSION, "timestamp": "2026-12-22T00:00:00Z", **fields}

        output = lines(
            event("system", subtype="init", model="claude-opus-5-5", claude_code_version="2.1.0"), "not an event",
            event("assistant", message={"id": "message-1", "model": "claude-opus-5-5",
                                        "usage": {"input_tokens": 3, "output_tokens": 9, "cache_read_input_tokens": -1},
                                        "content": [{"type": "text", "text": "private"},
                                                    {"type": "tool_use", "id": "call-1", "name": "Read",
                                                     "input": {"file_path": "private"}}]}),
            event("user", message={"content": [{"type": "tool_result", "tool_use_id": "call-1", "content": "private"}]},
                  tool_use_result={"file": {"numLines": 4, "content": "private"}}),
            event("assistant", message={"content": "private"}) | {"session_id": OTHER},
            event("result", is_error=True, num_turns=1, usage={"output_tokens": 9}, result="private"))
        steps = list(agents.read_activity(output.encode().splitlines(), SESSION))
        self.assertEqual([number for number, _, _ in steps], [1, 3, 4, 6])
        self.assertEqual({timestamp for _, timestamp, _ in steps}, {"2026-12-22T00:00:00Z"})
        self.assertEqual([step for _, _, step in steps], [
            {"kind": "opened", "model": "claude-opus-5-5", "claude_code_version": "2.1.0"},
            {"kind": "response", "id": "message-1", "model": "claude-opus-5-5", "input_usage": {"input_tokens": 3},
             "blocks": ["text", "tool_use"], "tool_calls": [("call-1", "Read")]},
            {"kind": "tool_results", "results": [("call-1", False, {"numLines": 4})]},
            {"kind": "finished", "is_error": True, "usage": {"output_tokens": 9}, "timing": {"num_turns": 1}}])


class AskTests(AgentCase):
    def test_a_question_runs_outside_the_project_and_returns_the_last_answer(self):
        said = [{"type": "item.completed", "item": {"type": kind, "text": text}}
                for kind, text in (("agent_message", "draft"), ("agent_message", "final"), ("reasoning", "aside"))]
        cases = (
            (CODEX, lines(*said),
             ["codex", "exec", "--json", "--ephemeral", "--skip-git-repo-check", *CODEX_SETTINGS, "-"]),
            (CLAUDE, json.dumps({"result": "final"}),
             ["claude", *CLAUDE_SETTINGS, "-p", "--output-format", "json", "--no-session-persistence"]),
        )
        for selection, output, argv in cases:
            with self.subTest(runtime=selection["runtime"]):
                self.cli.answer(output)
                self.assertEqual(agents.ask(selection, "What happened?", timeout=30), "final")
                call = self.cli.call()
                self.assertEqual((call["argv"], call["prompt"]), (argv, "What happened?"))
                self.assertEqual(call["files"], [])
                self.assertFalse(Path(call["cwd"]).exists())
                self.assert_isolated(selection)

    def test_a_question_without_an_answer_fails(self):
        for selection, output, status in ((CODEX, "", 0), (CODEX, "", 1), (CLAUDE, '{"is_error": true}', 0)):
            with self.subTest(runtime=selection["runtime"], status=status), self.assertRaises(agents.Refused):
                self.cli.answer(output, status)
                agents.ask(selection, "", timeout=30)
        self.cli.answer(delay=5)
        with self.assertRaises(subprocess.TimeoutExpired):
            agents.ask(CODEX, "", timeout=0.5)


class ChatTests(AgentCase):
    def test_a_chat_opens_with_its_role_instructions_and_hooks(self):
        hooks = {"Stop": [{"hooks": [{"type": "command", "command": "factory hook", "timeout": 3}]}]}
        toml = 'hooks={Stop = [{hooks = [{type = "command", command = "factory hook", timeout = 3}]}]}'
        cases = (
            (CODEX, ["codex", *CODEX_SETTINGS], ["-c", toml], ["-c", 'developer_instructions="Be \\"kind\\""']),
            (CLAUDE, ["claude", *CLAUDE_SETTINGS], ["--settings", json.dumps({"hooks": hooks})],
             ["--append-system-prompt", 'Be "kind"']),
        )
        for selection, argv, with_hooks, instructions in cases:
            with self.subTest(runtime=selection["runtime"]):
                self.cli.answer(status=4)
                self.assertEqual(agents.open_chat(selection, self.project, 'Be "kind"', hooks=hooks,
                                                  env={"MARKER": "chat"}), 4)
                call = self.cli.call()
                self.assertEqual((call["argv"], call["cwd"]), (argv + with_hooks + instructions, str(self.project)))
                self.assertEqual(call["env"]["MARKER"], "chat")
                self.assert_isolated(selection)
                agents.open_chat(selection, self.project, 'Be "kind"')
                self.assertEqual(self.cli.call()["argv"], argv + instructions)

    def test_the_current_chat_is_known_only_when_one_cli_claims_it(self):
        cases = (
            ({}, (None, None, None)),
            ({"CODEX_SESSION_ID": SESSION, "CODEX_THREAD_ID": OTHER}, ("codex", SESSION, OTHER)),
            ({"CODEX_THREAD_ID": OTHER}, ("codex", None, OTHER)),
            ({"CLAUDE_CODE_SESSION_ID": SESSION.upper()}, ("claude-code", SESSION, None)),
            ({"CLAUDE_CODE_SESSION_ID": SESSION, "CODEX_THREAD_ID": OTHER}, (None, None, None)),
            ({"CLAUDE_CODE_SESSION_ID": "not a session"}, (None, None, None)),
        )
        for identity, expected in cases:
            with self.subTest(identity=identity), patch.dict(os.environ, identity):
                for key in INHERITED.keys() - identity.keys():
                    os.environ.pop(key, None)
                self.assertEqual(agents.current_chat(), agents.Chat(*expected))
                self.assertFalse(INHERITED.keys() & agents.detached_environment().keys())


if __name__ == "__main__":
    unittest.main()
