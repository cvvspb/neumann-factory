"""The agents module, exercised through its interface with stand-in CLIs on PATH."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

from commands import write_python_command
from neumann_factory import agents
from stand_in_agents import FIXTURE_TOKEN, INHERITED, OTHER_ACCOUNTS, SIGNED_IN, TOKEN_ENV, StandInAgents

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

    def assert_isolated(self, selection, token=None):
        env = self.cli.call()["env"]
        self.assertFalse(INHERITED.keys() & env.keys())
        self.assertEqual(env["UNRELATED"], "kept")
        if selection is CLAUDE:
            self.assertFalse(OTHER_ACCOUNTS.keys() & env.keys())
            self.assertEqual(env.get(TOKEN_ENV), token)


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
                turn.sign_in()
                captured = self.root / "captured"
                with captured.open("wb") as stdout:
                    self.assertEqual(turn.run(b"Do the work", stdout), 3)
                call = self.cli.call()
                self.assertEqual((call["argv"], call["prompt"]), (argv(turn), "Do the work"))
                self.assertEqual(call["cwd"], str(self.project))
                self.assertEqual(captured.read_text(), "output\n")
                self.assert_isolated(selection)
        self.assertEqual(self.cli.auth_checks(), ["normal", "normal"])

    def test_the_caller_adds_to_the_environment_and_a_langsmith_plugin_stays_off(self):
        for selection, upload in ((CODEX, "true"), (CLAUDE, "false")):
            with self.subTest(runtime=selection["runtime"]), patch.dict(os.environ, TRACE_TO_LANGSMITH="true"):
                turn = agents.Turn(selection, self.project)
                turn.env["ADDED"] = "on"
                turn.sign_in()
                turn.run(b"")
                env = self.cli.call()["env"]
                self.assertEqual((env["ADDED"], env["TRACE_TO_LANGSMITH"]), ("on", upload))

    def test_a_turn_that_cannot_start_says_so(self):
        for account in (None, [], {"loggedIn": False}, SIGNED_IN | {"authMethod": "api_key"},
                        SIGNED_IN | {"apiProvider": "bedrock"}):
            with self.subTest(account=account):
                self.cli.sign_in(account)
                with self.assertRaisesRegex(agents.NotStarted, "not signed in to a Claude subscription"):
                    agents.Turn(CLAUDE, self.project).sign_in()
        with self.assertRaisesRegex(agents.NotStarted, "was not signed in"):
            agents.Turn(CLAUDE, self.project).run(b"")
        with patch.dict(os.environ, PATH=str(self.root)):
            for selection in (CODEX, CLAUDE):
                with self.subTest(missing=selection["runtime"]), self.assertRaises(agents.NotStarted):
                    turn = agents.Turn(selection, self.project)
                    turn.sign_in()
                    turn.run(b"")
        self.assertIsNone(self.cli.call())


class ReadTurnTests(unittest.TestCase):
    def read(self, selection, events, *, resumed=False, status=0):
        stdout = events if isinstance(events, bytes) else lines(*events).encode()
        return agents.read_turn(selection, SESSION if resumed or selection is CLAUDE else None, status, stdout)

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
                    session_id=SESSION, observed=dict(selection), continuable=True, runtime_success=True))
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

    def test_only_status_events_of_the_session_may_follow_a_claude_result(self):
        opening = {"type": "system", "subtype": "init", "session_id": SESSION}
        result = {"type": "result", "subtype": "success", "is_error": False, "session_id": SESSION}
        status = {"type": "system", "subtype": "task_summary", "detail": None, "session_id": SESSION}
        unknown = {"type": "system", "subtype": "not_yet_known", "session_id": SESSION}
        for late in ([status], [status, unknown]):
            with self.subTest(accepted=late):
                ended = self.read(CLAUDE, [opening, result, *late])
                self.assertEqual((ended.session_id, ended.continuable, ended.runtime_success), (SESSION, True, True))
                failed = self.read(CLAUDE, [opening, result | {"is_error": True}, *late])
                self.assertEqual((failed.continuable, failed.runtime_success), (True, False))
        self.assertFalse(self.read(CLAUDE, [opening, status]).continuable)
        message = {"type": "assistant", "session_id": SESSION, "message": {"content": []}}
        for late in (result, opening, message, message | {"type": "user"}, status | {"session_id": OTHER},
                     {"type": "system", "subtype": "task_summary"}):
            for events in ([late], [status, late], [late, status]):
                with self.subTest(refused=events):
                    refused = self.read(CLAUDE, [opening, result, *events])
                    self.assertFalse(refused.continuable or refused.runtime_success)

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
                    self.assertFalse(result.continuable or result.runtime_success)

    def test_an_error_event_of_any_shape_is_an_ordinary_failure(self):
        for selection in (CODEX, CLAUDE):
            for event in ({"type": "error", "message": {"reason": "unavailable"}}, {"type": {}}, {"type": ["error"]},
                          {"type": "result", "subtype": "error_during_execution", "is_error": True, "session_id": SESSION}):
                for resumed in (False, True):
                    with self.subTest(runtime=selection["runtime"], event=event, resumed=resumed):
                        result = self.read(selection, [event], resumed=resumed, status=1)
                        self.assertFalse(result.continuable or result.runtime_success)


def at(second):
    return datetime(2026, 12, 22, 0, 0, second, tzinfo=timezone.utc)


def response(key, model, tokens, first, last):
    return {"key": "response " + key, "kind": "response", "model": model, "tokens": tokens,
            "started_at": at(first).isoformat(), "finished_at": at(last).isoformat()}


def tool(key, name, outcome, first, last=None):
    return {"key": "tool " + key, "kind": "tool", "name": name, "outcome": outcome,
            "started_at": at(first).isoformat(), "finished_at": last and at(last).isoformat()}


class ActivityTests(unittest.TestCase):
    """Read the steps of a turn that ran from second 10 to second 50."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        installed = patch.dict(os.environ, CODEX_HOME=str(self.home))
        installed.start()
        self.addCleanup(installed.stop)

    def read(self, runtime, stdout="", session=SESSION, finished=at(50), resumed=False):
        return agents.read_activity(runtime, session, resumed, stdout.encode(), at(10), finished)

    def save_log(self, text, session=SESSION, day="22"):
        log = self.home / "sessions/2026/12" / day / f"rollout-2026-12-{day}T00-00-00-{session}.jsonl"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_bytes(text if isinstance(text, bytes) else text.encode())
        return log

    @staticmethod
    def entry(second, kind, **payload):
        return {"timestamp": f"2026-12-22T00:00:{second:02}.000Z", "type": kind, "payload": payload}

    def item(self, second, kind, **payload):
        return self.entry(second, "response_item", type=kind, **payload)

    def test_the_steps_of_a_claude_turn_leave_out_its_content(self):
        def event(second, kind, *content, **fields):
            message = {"content": list(content), **fields.pop("message", {})}
            return {"type": kind, "session_id": SESSION, "timestamp": f"2026-12-22T00:00:{second:02}Z",
                    "message": message, **fields}

        def call(name, tool_name):
            return {"type": "tool_use", "id": name, "name": tool_name, "input": {"file_path": "private"}}

        def returned(name, **fields):
            return {"type": "tool_result", "tool_use_id": name, "content": "private", **fields}

        first = {"id": "message-1", "model": "claude-opus-5-5",
                 "usage": {"input_tokens": 3, "output_tokens": 1, "cache_read_input_tokens": -1}}
        output = lines(
            {"type": "system", "subtype": "init", "session_id": SESSION}, "not an event",
            event(5, "assistant", message={"id": "earlier"}),
            event(11, "assistant", {"type": "text", "text": "private"}, message=first),
            event(12, "assistant", call("call-1", "Read"), call("call-2", "private words"), message=first),
            event(14, "user", returned("call-1"), returned("call-2", is_error=True), returned("unknown")),
            event(15, "assistant", call("call-3", "Bash"), message={"id": "message-2", "model": "private words"}),
            event(16, "assistant", message={"id": "foreign"}) | {"session_id": OTHER},
            event(17, "assistant", message={"content": "private"}),
            {"type": "result", "session_id": SESSION, "result": "private",
             "usage": {"input_tokens": 7, "output_tokens": 9, "service_tier": "private"}})
        activity = self.read("claude-code", output)
        self.assertEqual(activity.steps, (
            response("message-1", "claude-opus-5-5", {"input_tokens": 3}, 11, 12),
            tool("call-1", "Read", "returned", 12, 14),
            tool("call-2", "Tool call", "error", 12, 14),
            response("message-2", "unknown", {}, 15, 15),
            tool("call-3", "Bash", "unobserved", 15)))
        self.assertEqual((activity.model, activity.tokens, activity.problem),
                         ("claude-opus-5-5", {"input_tokens": 7, "output_tokens": 9}, None))
        self.assertEqual(self.read("claude-code", output), activity)

    def count(self, second, total, **latest):
        """What Codex logs after a response, with the total of the whole conversation."""
        return self.entry(second, "event_msg", type="token_count", rate_limits={"plan": "private"},
                          info={"total_token_usage": total, "last_token_usage": latest})

    def usage(self, second, model, turn, response, so_far):
        return self.entry(second, "token_usage_record", model=model, turn_id=turn, usage={"input_tokens": response},
                          turn_token_usage={"input_tokens": so_far}, thread_token_usage={"input_tokens": 999})

    def test_the_steps_of_a_codex_turn_come_from_its_session_log(self):
        counts = {"input_tokens": 100, "cached_input_tokens": 60, "output_tokens": 9, "reasoning_output_tokens": 4}

        self.save_log(lines(
            self.entry(1, "session_meta", id=SESSION, instructions="private"),
            self.item(5, "message", role="assistant", content="private, from an earlier turn"),
            self.entry(10, "turn_context", model="gpt-6-luna", cwd="/private"),
            self.item(10, "message", role="user", content="private"),
            self.item(12, "reasoning", summary="private"),
            self.item(13, "function_call", name="shell", call_id="call-1", arguments="private"),
            self.item(13, "custom_tool_call", name="apply_patch", call_id="call-2", input="private"),
            self.count(14, {"input_tokens": 999}, **counts), self.count(15, {"input_tokens": 999}, input_tokens=1),
            self.item(16, "function_call_output", call_id="call-1", output="private"),
            self.item(17, "custom_tool_call_output", call_id="call-2",
                      output=json.dumps({"output": "private", "metadata": {"exit_code": 1}})),
            self.item(18, "web_search_call", action={"query": "private"}),
            self.item(20, "message", role="assistant", content="private"),
            self.entry(21, "token_usage_record", usage={"output_tokens": 5}, turn_token_usage={"output_tokens": 14}),
            self.item(55, "message", role="assistant", content="private, from a later turn")))
        activity = self.read("codex", lines({"type": "thread.started", "thread_id": SESSION}), session=None)
        self.assertEqual(activity.steps, (
            response("line 5", "gpt-6-luna", counts, 12, 13),
            tool("call-1", "shell", "returned", 13, 16),
            tool("call-2", "apply_patch", "error", 13, 17),
            response("line 12", "gpt-6-luna", {"output_tokens": 5}, 18, 20),
            tool("line 12", "web_search", "unobserved", 18)))
        self.assertEqual((activity.model, activity.tokens, activity.problem), ("gpt-6-luna", {"output_tokens": 14}, None))
        self.assertEqual(self.read("codex", resumed=True), activity)    # A resumed session is known without output.

    def test_a_codex_turn_names_only_its_own_model(self):
        def context(second, model):
            return self.entry(second, "turn_context", model=model)

        earlier, later = context(5, "gpt-earlier"), context(55, "gpt-later")
        reply = self.item(20, "message", role="assistant", content="private")
        for entries, model, responses in (
                ([context(11, "gpt-own"), reply], "gpt-own", ["gpt-own"]),
                ([context(11, "gpt-own"), reply, self.usage(21, "gpt-own", "one", 5, 5)], "gpt-own", ["gpt-own"]),
                ([reply], "unknown", ["unknown"]),
                ([reply, self.usage(21, "gpt-own", "one", 5, 5)], "gpt-own", ["gpt-own"]),
                ([context(11, "gpt-own"), reply, context(30, "gpt-other"), self.item(31, "function_call_output"),
                  self.item(32, "reasoning")], "unknown", ["gpt-own", "gpt-other"]),
                ([context(11, "private words"), reply], "unknown", ["unknown"])):
            with self.subTest(entries=entries):
                self.save_log(lines(earlier, *entries, later))
                activity = self.read("codex", resumed=True)
                self.assertEqual(activity.model, model)
                self.assertEqual([step["model"] for step in activity.steps], responses)

    def test_a_codex_turn_counts_only_its_own_tokens(self):
        printed = lines({"type": "thread.started", "thread_id": SESSION},
                        {"type": "turn.completed", "usage": {"input_tokens": 117, "output_tokens": 23}})
        whole = {"input_tokens": 117, "output_tokens": 23}
        # Without a log, only the output of a new conversation counts this turn alone.
        self.assertEqual(self.read("codex", printed).tokens, whole)
        self.assertEqual(self.read("codex", printed, resumed=True).tokens, {})
        before = self.count(5, {"input_tokens": 100, "output_tokens": 20}, input_tokens=100)
        own = [self.count(12, {"input_tokens": 110, "output_tokens": 21}, input_tokens=10),
               self.count(13, whole, input_tokens=7)]
        records = [self.usage(12, "gpt-own", "one", 10, 10), self.usage(13, "gpt-own", "one", 7, 18)]
        for entries, resumed, tokens in (
                ([before, *own], True, {"input_tokens": 17, "output_tokens": 3}),
                (own, True, {}),                        # Nothing shows what the conversation had used before.
                (own, False, whole),
                ([before, *own, *records, self.usage(55, "gpt-own", "two", 9, 9)], True, {"input_tokens": 18}),
                ([self.usage(5, "gpt-own", "one", 9, 9)], True, {}),
                ([self.usage(5, "gpt-own", "one", 9, 9)], False, whole)):
            with self.subTest(entries=entries, resumed=resumed):
                self.save_log(lines(*entries))
                self.assertEqual(self.read("codex", printed, resumed=resumed).tokens, tokens)

    def test_a_status_is_an_outcome_only_for_a_codex_call_without_an_output(self):
        self.save_log(lines(
            self.item(11, "function_call", name="shell", call_id="call-1", status="completed"),
            self.item(12, "custom_tool_call", name="apply_patch", call_id="call-2", status="completed"),
            self.item(13, "custom_tool_call_output", call_id="call-2", output={"success": False}),
            self.item(14, "web_search_call", status="completed", action={"query": "private"}),
            self.item(15, "web_search_call", status="failed"),
            self.item(16, "web_search_call", status="in_progress")))
        self.assertEqual([step for step in self.read("codex").steps if step["kind"] == "tool"], [
            tool("call-1", "shell", "unobserved", 11),
            tool("call-2", "apply_patch", "error", 12, 13),
            tool("line 4", "web_search", "returned", 14, 14),
            tool("line 5", "web_search", "error", 15, 15),
            tool("line 6", "web_search", "unobserved", 16)])

    def test_strange_lines_in_a_codex_log_do_not_hide_the_others(self):
        good = lines(self.item(12, "function_call", name="shell", call_id="call-1")).encode()
        strange = lines(
            [], None, {"timestamp": 5}, self.entry(11, "response_item") | {"payload": "text"},
            self.entry(11, ["type"], type={}), self.item(11, "function_call", name={}, call_id=[]) | {"timestamp": "soon"},
            self.item(11, "reasoning") | {"timestamp": "2026-12-22T00:00:11"},
            self.item(13, "function_call_output", call_id="unknown", output=[1]),
            self.entry(13, "turn_context", model=["other"]),
            self.entry(13, "event_msg", type="token_count", info="none"),
            self.entry(13, "event_msg", type="token_count", info={"last_token_usage": {"input_tokens": "many"}}))
        self.save_log(strange.encode() + b"\xff\xfe\n" + b"[" * 100000 + b"\n" + good + b'{"cut off')
        activity = self.read("codex")
        self.assertEqual([(step["kind"], step.get("name")) for step in activity.steps],
                         [("response", None), ("tool", "shell")])
        self.assertIsNone(activity.problem)

    def test_a_turn_without_steps_says_why(self):
        def problem(**options):
            activity = self.read("codex", **options)
            self.assertEqual(activity.steps, ())
            return activity.problem

        self.assertIn("is unknown", problem(session=None))
        self.assertIn("is unknown", problem(session="../*"))
        self.assertIn(f"{SESSION} is not on this computer", problem())
        log = self.save_log("not JSON\n")
        self.assertIn("no step with a time in this turn", problem())
        self.save_log("", day="23")
        self.assertIn("has 2 logs", problem())
        log.unlink()
        (self.home / "sessions/2026/12/23" / log.name.replace("-22T", "-23T")).unlink()
        log.mkdir()
        self.assertIn("cannot be read: Is a directory", problem())
        self.assertIn("The worker's output has no step", self.read("claude-code", "not JSON\n").problem)

    def test_a_turn_without_a_known_end_keeps_the_steps_after_its_start(self):
        self.save_log(lines(self.item(5, "reasoning"), self.item(55, "reasoning")))
        self.assertEqual([step["started_at"] for step in self.read("codex", finished=None).steps], [at(55).isoformat()])
        self.save_log(lines(
            self.entry(11, "turn_context", model="gpt-own", turn_id="one"), self.item(12, "reasoning"),
            self.usage(13, "gpt-own", "one", 5, 5),
            self.entry(55, "turn_context", model="gpt-later", turn_id="two"), self.item(56, "reasoning"),
            self.usage(57, "gpt-later", "two", 9, 9)))
        activity = self.read("codex", finished=None)
        self.assertEqual((activity.model, activity.tokens, len(activity.steps)), ("gpt-own", {"input_tokens": 5}, 1))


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
        self.assertEqual(self.cli.auth_checks(), ["normal"])

    def test_a_question_without_an_answer_fails(self):
        for selection, output, status in ((CODEX, "", 0), (CODEX, "", 1), (CLAUDE, '{"is_error": true}', 0)):
            with self.subTest(runtime=selection["runtime"], status=status), self.assertRaises(agents.Refused):
                self.cli.answer(output, status)
                agents.ask(selection, "", timeout=30)
        self.cli.answer(delay=5)
        with self.assertRaises(subprocess.TimeoutExpired):
            agents.ask(CODEX, "", timeout=0.5)

    def test_a_question_goes_only_to_a_claude_subscription(self):
        self.cli.answer('{"result": "final"}')
        self.cli.sign_in(SIGNED_IN | {"authMethod": "api_key"})
        with self.assertRaisesRegex(agents.Refused, "not signed in to a Claude subscription"):
            agents.ask(CLAUDE, "private", timeout=30)
        self.assertIsNone(self.cli.call())


class ClaudeSubscriptionTests(AgentCase):
    def worker_turn(self):
        turn = agents.Turn(CLAUDE, self.project)
        turn.sign_in()
        self.assertEqual(turn.run(b"Do the work"), 0)

    def question(self):
        self.assertEqual(agents.ask(CLAUDE, "What happened?", timeout=30), "final")

    @contextmanager
    def timed_out(self, slow):
        """Let the sign-in checks with these numbers time out at once. Yield the command and options of every check."""
        checks, run = [], subprocess.run

        def run_or_time_out(command, **options):
            if command[1:3] == ["auth", "status"]:
                checks.append((command, {key: value for key, value in options.items() if key != "timeout"}))
                if len(checks) in slow:
                    raise subprocess.TimeoutExpired(command, options["timeout"])
            return run(command, **options)

        with patch.object(subprocess, "run", run_or_time_out):
            yield checks

    def test_a_token_is_used_when_the_normal_sign_in_is_missing(self):
        self.cli.answer('{"result": "final"}')
        self.cli.sign_in({"loggedIn": False}, token_account=SIGNED_IN | {"authMethod": "oauth_token"})
        for launch in (self.worker_turn, self.question):
            with self.subTest(launch=launch.__name__):
                before = len(self.cli.auth_checks())
                launch()
                self.assertEqual(self.cli.auth_checks()[before:], ["normal", "token"])
                self.assert_isolated(CLAUDE, FIXTURE_TOKEN)

    def test_a_missing_or_unaccepted_token_does_not_start_a_session(self):
        allowed = SIGNED_IN | {"authMethod": "oauth_token"}
        cases = (
            ("", allowed, ["normal"]),
            (FIXTURE_TOKEN, allowed | {"loggedIn": False}, ["normal", "token"]),
            (FIXTURE_TOKEN, allowed | {"apiProvider": "vertex"}, ["normal", "token"]),
            (FIXTURE_TOKEN, allowed | {"authMethod": "api_key"}, ["normal", "token"]),
            (FIXTURE_TOKEN, SIGNED_IN, ["normal", "token"]),
        )
        for launch, refusal in ((self.worker_turn, agents.NotStarted), (self.question, agents.Refused)):
            for token, account, checks in cases:
                with self.subTest(launch=launch.__name__, token_set=bool(token), account=account):
                    before = len(self.cli.auth_checks())
                    self.cli.sign_in({"loggedIn": False}, token_account=account)
                    with patch.dict(os.environ, {TOKEN_ENV: token}):
                        with self.assertRaisesRegex(refusal, "not signed in to a Claude subscription"):
                            launch()
                    self.assertEqual(self.cli.auth_checks()[before:], checks)
                    self.assertIsNone(self.cli.call())

    def test_a_check_that_times_out_is_repeated_once(self):
        self.cli.answer('{"result": "final"}')
        signed_out, token_account = {"loggedIn": False}, SIGNED_IN | {"authMethod": "oauth_token"}
        cases = (
            (SIGNED_IN, {1}, ["normal"], None),
            (signed_out, {1, 3}, ["normal", "token"], FIXTURE_TOKEN),
        )
        for launch in (self.worker_turn, self.question):
            for account, slow, answered, token in cases:
                with self.subTest(launch=launch.__name__, answered=answered):
                    before = len(self.cli.auth_checks())
                    self.cli.sign_in(account, token_account=token_account)
                    with self.timed_out(slow) as checks:
                        launch()
                    self.assertEqual(self.cli.auth_checks()[before:], answered)
                    self.assertEqual(len(checks), 2 * len(answered))
                    self.assertEqual(checks[::2], checks[1::2])
                    self.assert_isolated(CLAUDE, token)

    def test_two_checks_that_time_out_do_not_start_a_session(self):
        for launch, refusal in ((self.worker_turn, agents.NotStarted), (self.question, agents.Refused)):
            with self.subTest(launch=launch.__name__), self.timed_out({1, 2}) as checks:
                with self.assertRaisesRegex(refusal, "did not answer the sign-in check in time"):
                    launch()
                self.assertEqual(len(checks), 2)
                self.assertIsNone(self.cli.call())

    def test_each_check_has_its_own_limit_within_that_of_a_question(self):
        def slow(command, **options):
            limits.append(options["timeout"])
            clock[0] += options["timeout"]
            raise subprocess.TimeoutExpired(command, options["timeout"])

        for timeout, expected in ((300, [15, 15]), (20, [15, 5]), (10, [10])):
            limits, clock = [], [0]
            with self.subTest(timeout=timeout), patch.object(agents.time, "monotonic", lambda: clock[0]), \
                    patch.object(subprocess, "run", slow), self.assertRaises(agents.Refused):
                agents.ask(CLAUDE, "", timeout)
            self.assertEqual(limits, expected)

    def test_any_other_result_of_a_check_is_not_repeated(self):
        other = self.root / "other"
        other.mkdir()
        cases = (
            ("signed out", json.dumps({"loggedIn": False}), 1),
            ("another account", json.dumps(SIGNED_IN | {"authMethod": "api_key"}), 0),
            ("failed", "", 2),
            ("unreadable", "not JSON", 0),
            ("missing", None, None),
        )
        for launch, problems in ((self.worker_turn, agents.NotStarted),
                                 (self.question, (agents.Refused, ValueError, FileNotFoundError))):
            for result, output, status in cases:
                path = str(self.project)
                if output is not None:
                    write_python_command(other / "claude", f"print({output!r})\nraise SystemExit({status})")
                    path = f"{other}:{os.environ['PATH']}"
                with self.subTest(launch=launch.__name__, result=result), \
                        patch.dict(os.environ, {"PATH": path, TOKEN_ENV: ""}), \
                        patch.object(subprocess, "run", wraps=subprocess.run) as run:
                    with self.assertRaises(problems):
                        launch()
                    self.assertEqual(run.call_count, 1)


class ChatTests(unittest.TestCase):
    def test_the_current_chat_is_known_only_when_one_cli_claims_it(self):
        cases = (
            ({}, (None, None, None)),
            ({"CODEX_SESSION_ID": SESSION, "CODEX_THREAD_ID": OTHER}, ("codex", SESSION, OTHER)),
            ({"CODEX_THREAD_ID": OTHER}, ("codex", None, OTHER)),
            ({"CODEX_SESSION_ID": SESSION, "CODEX_THREAD_ID": "../not-id"}, ("codex", SESSION, None)),
            ({"CLAUDE_CODE_SESSION_ID": SESSION.upper()}, ("claude-code", SESSION, None)),
            ({"CLAUDE_CODE_SESSION_ID": SESSION, "CODEX_THREAD_ID": OTHER}, (None, None, None)),
            ({"CLAUDE_CODE_SESSION_ID": "not a session"}, (None, None, None)),
        )
        for identity, expected in cases:
            with self.subTest(identity=identity), patch.dict(os.environ, identity):
                for key in INHERITED.keys() - identity.keys():
                    os.environ.pop(key, None)
                self.assertEqual(agents.current_chat(), agents.Chat(*expected))


if __name__ == "__main__":
    unittest.main()
