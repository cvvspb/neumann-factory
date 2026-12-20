"""Temporary Git and hook fixtures. Live terminal checks are recorded separately."""
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import uuid

from neumann_factory import feedback as fb, feedback_hosts as hosts
from neumann_factory.common import Refused, digest
from neumann_factory.run import select_active_run
import test_factory as fixtures

FINDING = {"key": "entry-point", "reason": "The user asked twice where to start.",
           "scope": "Link one verified Explorer entry point.", "preserve": "Create files on request.",
           "example": "Link the import handler.", "expected": "The link opens the entry point.",
           "uncertainty": "The two walks covered different modules."}


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory(prefix="observer-feedback-")
        self.addCleanup(area.cleanup)
        self.area = Path(area.name).resolve()
        self.root = self.area / "project"
        fixtures.make_repo(self.root)
        (self.root / "README.md").write_text("Fixture project\n")
        fixtures.commit(self.root)
        self.inbox = fb.Inbox(self.root)
        self.pin = fixtures.git(self.root, "rev-parse", "HEAD")

    def finding(self, **changes):
        ref = uuid.uuid4().hex
        self.inbox.record(ref, kind="landing", due=True)
        returned = {"finding": FINDING | {"evidence": [ref]} | changes, "gap": ""}
        self.inbox.return_review(self.inbox.batch(), returned, {})

    def turn(self, index, session="explorer", *, end=False):
        ref = {"turn": str(index), "runtime": "codex", "path": None, "offset": 0, "prompt_sha": ""}
        self.inbox.received_turn(f"turn-{index}", session, "explorer", self.pin, ref)
        self.inbox.finish_turn(session, str(index), ended=end)

    def marker(self, runtime="codex"):
        return {"project": str(fb.storage(self.root)), "launch": uuid.uuid4().hex, "runtime": runtime,
                "role": "explorer", "revision": self.pin, "notices": True}

    def test_isolation_and_opt_in_without_attachment(self):
        linked = self.area / "linked"
        fixtures.git(self.root, "worktree", "add", "--detach", linked, "HEAD")
        clone = self.area / "clone"
        fixtures.git(self.root, "clone", "--quiet", self.root, clone)
        for root in (self.root, clone):
            fixtures.git(root, "config", "--local", "test.projectId", "same")
        event = {"cwd": str(linked), "hook_event_name": "SessionStart", "session_id": "chat"}
        marker = self.marker()
        hosts.invoke_hook(event, marker)
        self.assertFalse(fb.storage(self.root).exists())
        fb.enable(self.root, True)
        hosts.invoke_hook(event, None)
        self.assertFalse(fb.storage(self.root).exists())
        hosts.invoke_hook(event, marker)
        self.assertEqual(fb.storage(self.root), fb.storage(linked))
        self.assertNotEqual(fb.storage(self.root), fb.storage(clone))
        self.assertFalse((self.root / ".agent").exists())
        self.assertFalse(fb.storage(clone).exists())
        (self.root / ".agent/runs/broken").mkdir(parents=True)
        with self.assertRaisesRegex(Refused, "Missing or invalid run record"):
            select_active_run(self.root)
        fb.enable(linked, False)
        self.assertFalse(fb.enabled(self.root))

    def test_threshold_and_arrivals_during_review(self):
        for index in range(9):
            self.turn(index, "explorer" if index % 2 else "architect")
        self.assertFalse(self.inbox.batch())
        self.turn(9)
        claimed = self.inbox.batch()
        self.assertEqual(len(claimed), 10)
        self.assertEqual(self.inbox.batch(), claimed)
        for _ in range(2):
            self.inbox.record("run:one:stall", kind="stall", due=True)
        self.inbox.return_review(claimed, {"finding": None, "gap": "Evidence expired."}, {})
        self.assertEqual(list(self.inbox.batch()), ["run:one:stall"])
        self.inbox.return_review(self.inbox.batch(), {"finding": None, "gap": ""}, {})
        self.inbox.record("run:one:stall", kind="stall", due=True)
        self.turn(9)
        self.assertEqual(self.inbox.inspect()["unreviewed"], 0)
        self.turn(10, end=True)
        self.assertEqual(list(self.inbox.batch()), ["turn-10"])

    def test_codex_submissions_close_prior_turns_without_stop(self):
        fb.enable(self.root, True)
        marker = self.marker()
        context = {"cwd": str(self.root), "session_id": "chat"}
        launches = []

        def send(event, **extra):
            hosts.invoke_hook(context | {"hook_event_name": event} | extra, marker,
                              launch=lambda *args: launches.append(args))

        send("SessionStart")
        for index in range(fb.THRESHOLD - 1):
            send("UserPromptSubmit", turn_id=str(index), prompt=f"Prompt {index}")
        self.assertEqual(launches, [])
        send("UserPromptSubmit", turn_id="0", prompt="Prompt 0")
        self.assertEqual(launches, [])
        self.assertEqual(sum(event["ready"] for event in self.inbox.read()["events"].values()), fb.THRESHOLD - 2)

        latest = str(fb.THRESHOLD - 1)
        send("UserPromptSubmit", turn_id=latest, prompt="Latest prompt")
        batch = self.inbox.batch()
        self.assertEqual(launches, [(self.root, "review")])
        self.assertEqual([event["reference"]["turn"] for event in batch.values()],
                         [str(index) for index in range(fb.THRESHOLD - 1)])
        send("UserPromptSubmit", turn_id=latest, prompt="Latest prompt")
        self.assertEqual(len(launches), 1)
        self.inbox.return_review(batch, {"finding": None, "gap": ""}, {})
        remaining, = self.inbox.read()["events"].values()
        self.assertEqual(remaining["reference"]["turn"], latest)
        self.assertFalse(remaining["ready"])

    def test_interactive_chat_passes_only_role_settings_and_hooks(self):
        fb.enable(self.root, True)
        args = Namespace(role="explorer", overrides=None, inspect_only=False)
        store = fb.storage(self.root)
        hooks = hosts.hooks()
        cases = (
            ("codex", ["codex", "--model", "fixture-model", "-c", 'model_reasoning_effort="high"',
                       "-c", "hooks=" + hosts.toml(hooks), "-c", 'developer_instructions="Explorer instructions"']),
            ("claude-code", ["claude", "--model", "fixture-model", "--effort", "high",
                             "--settings", json.dumps({"hooks": hooks}),
                             "--append-system-prompt", "Explorer instructions"]),
        )
        for runtime, expected in cases:
            with self.subTest(runtime=runtime), patch.object(hosts.sys.stdin, "isatty", return_value=True), \
                    patch.object(hosts.sys.stdout, "isatty", return_value=True), \
                    patch.object(hosts, "instruction", return_value="Explorer instructions"), \
                    patch.object(hosts.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run, \
                    patch.object(fb, "enabled", return_value=True), patch.object(fb, "storage", return_value=store), \
                    patch.dict(hosts.os.environ, {"CODEX_THREAD_ID": "old-thread",
                                                  "FACTORY_FIXTURE_RUNTIME_SETTING": "keep"}):
                selection = {"runtime": runtime, "model": "fixture-model", "effort": "high"}
                with patch.object(hosts, "settings", return_value=(self.pin, selection)):
                    self.assertEqual(hosts.chat(self.root, args), {"exit_code": 0})
                self.assertEqual(run.call_args.args, (expected,))
                env = run.call_args.kwargs["env"]
                self.assertNotIn("CODEX_THREAD_ID", env)
                self.assertEqual(env["FACTORY_FIXTURE_RUNTIME_SETTING"], "keep")
                marker = json.loads(env[hosts.CHAT])
                self.assertRegex(marker.pop("launch"), fb.TOKEN)
                self.assertEqual(marker, {"project": str(store), "runtime": runtime, "role": "explorer",
                                          "revision": self.pin, "notices": True})

    def test_fresh_review_keeps_runtime_permission_defaults(self):
        report = {"finding": None, "gap": "", "follow_up": {}}
        cases = (
            ("codex", ["codex", "exec", "--json", "--ephemeral", "--skip-git-repo-check",
                       "--model", "fixture-model", "-c", 'model_reasoning_effort="high"', "-"],
             {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(report)}}),
            ("claude-code", ["claude", "--model", "fixture-model", "--effort", "high",
                             "-p", "--output-format", "json", "--no-session-persistence"],
             {"result": json.dumps(report)}),
        )
        for runtime, expected, output in cases:
            with self.subTest(runtime=runtime), patch.object(hosts.subprocess, "run",
                    return_value=subprocess.CompletedProcess(expected, 0, json.dumps(output))) as run, \
                    patch.dict(hosts.os.environ, {"CODEX_THREAD_ID": "old-thread", hosts.CHAT: "old-chat",
                                                  "FACTORY_FIXTURE_RUNTIME_SETTING": "keep"}):
                selection = {"runtime": runtime, "model": "fixture-model", "effort": "high"}
                self.assertEqual(hosts.observe(selection, "Bounded Observer brief"), report)
                self.assertEqual(run.call_args.args, (expected,))
                self.assertEqual(run.call_args.kwargs["input"], "Bounded Observer brief")
                cwd = Path(run.call_args.kwargs["cwd"])
                self.assertTrue(cwd.name.startswith("neumann-observer-"))
                self.assertNotEqual(cwd, self.root)
                self.assertFalse(cwd.exists())
                env = run.call_args.kwargs["env"]
                self.assertNotIn("CODEX_THREAD_ID", env)
                self.assertNotIn(hosts.CHAT, env)
                self.assertEqual(env["FACTORY_FIXTURE_RUNTIME_SETTING"], "keep")

    def test_next_notice_atomic_and_known_failure_retryable(self):
        self.finding()
        self.assertIsNone(self.inbox.offer(lambda _: False))
        with ThreadPoolExecutor(max_workers=2) as workers:
            attempts = list(workers.map(lambda _: self.inbox.offer(lambda _: True), range(2)))
        self.assertCountEqual(attempts, ["OBS-1", None])
        self.assertEqual(self.inbox.inspect("OBS-1")["proposal"]["status"], "offered")
        self.assertIsNone(self.inbox.offer(lambda _: True))

    def test_scoped_decisions(self):
        self.finding()
        for text in ("go", "go OBS-1", '"go OBS-1"', "Example: go OBS-1", "go OBS-9"):
            self.assertIsNone(self.inbox.decide(text))
        self.inbox.offer(lambda _: True)
        self.assertIsNone(self.inbox.decide("go OBS-1 but remove other behavior"))
        self.assertEqual(self.inbox.decide("defer OBS-1")["status"], "deferred")
        self.assertIsNone(self.inbox.offer(lambda _: True))
        self.finding(scope="Link one verified Architect entry point.")
        self.assertIsNone(self.inbox.decide("go OBS-1"))
        self.assertEqual(self.inbox.offer(lambda _: True), "OBS-2")
        self.assertEqual(self.inbox.decide("dismiss OBS-2")["status"], "dismissed")
        self.finding(scope="Link one verified Designer entry point.")
        self.assertIsNone(self.inbox.offer(lambda _: True))

    def test_codex_turn_only(self):
        path = self.area / "rollout.jsonl"
        rows = [{"type": "event_msg", "payload": {"type": "item_completed", "turn_id": turn,
                 "item": {"type": actor, "content": [{"type": "text", "text": text}]}}}
                for turn, actor, text in [
                    ("older", "UserMessage", "unrelated"), ("new", "UserMessage", "Where do I start?"),
                    ("new", "AgentMessage", "Start in the entry point."),
                    ("later", "UserMessage", "unrelated")]]
        path.write_text("\n".join(map(json.dumps, rows)))
        selected = hosts.selected_exchange({"path": str(path), "runtime": "codex", "offset": 0,
                                            "turn": "new", "prompt_sha": digest(b"Where do I start?")})
        self.assertEqual(selected, {"user": "Where do I start?", "assistant": ["Start in the entry point."]})

    def test_codex_offers_at_submit(self):
        self.finding()
        fb.enable(self.root, True)
        marker = self.marker()
        context = {"cwd": str(self.root), "session_id": "chat"}
        rendered = []

        def notice(message):
            rendered.append(message)
            return True

        hosts.invoke_hook(context | {"hook_event_name": "SessionStart"}, marker, notice=notice)
        hosts.invoke_hook(context | {"hook_event_name": "UserPromptSubmit", "turn_id": "human",
                                     "prompt": "Where should I start?"}, marker, notice=notice)
        message, = rendered
        self.assertIn("OBS-1", message)
        self.assertEqual(self.inbox.inspect("OBS-1")["proposal"]["status"], "offered")

    def test_claude_offers_only_at_the_exact_human_stop(self):
        self.finding()
        self.finding(key="other-improvement", scope="Mention the relevant test file.")
        fb.enable(self.root, True)
        transcript = self.area / "claude.jsonl"
        marker = self.marker("claude-code")
        context = {"cwd": str(self.root), "session_id": "chat", "transcript_path": str(transcript)}
        actions = []

        def notice(message):
            actions.append(message)
            return True

        def send(event, **extra):
            hosts.invoke_hook(context | {"hook_event_name": event} | extra, marker,
                              notice=notice, launch=lambda *call: actions.append(call))

        send("SessionStart")
        prompt = "Go OBS-1"
        for prompt_id, origin in (("bot", {"kind": "automation"}), ("unknown", None)):
            send("UserPromptSubmit", prompt_id=prompt_id, prompt=prompt)
            with transcript.open("a") as output:
                output.write(json.dumps({"type": "user", "promptId": prompt_id, "origin": origin,
                                         "entrypoint": "cli", "promptSource": "typed",
                                         "message": {"content": prompt}}) + "\n")
            send("Stop", prompt_id=prompt_id)
            self.assertEqual(actions, [])
            self.assertEqual(self.inbox.inspect("OBS-1")["proposal"]["status"], "ready")

        self.inbox.record("run:fixture:stall", kind="stall", due=True)
        send("UserPromptSubmit", prompt_id="human", prompt=prompt)
        with transcript.open("a") as output:
            output.write(json.dumps({"type": "user", "promptId": "human", "origin": {"kind": "human"},
                                     "entrypoint": "cli", "promptSource": "typed",
                                     "message": {"content": prompt}}) + "\n")
        send("Stop", prompt_id="other")
        send("Stop")
        self.assertEqual(actions, [])
        send("Stop", prompt_id="human")
        send("Stop", prompt_id="human")
        shown, review = actions
        self.assertIn("OBS-1", shown)
        self.assertEqual(review, (self.root, "review"))
        self.assertEqual(self.inbox.inspect("OBS-1")["proposal"]["status"], "offered")
        self.assertEqual(self.inbox.inspect("OBS-2")["proposal"]["status"], "ready")

    def test_claude_decision_requires_typed_human_origin(self):
        self.finding()
        self.inbox.offer(lambda _: True)
        fb.enable(self.root, True)
        transcript = self.area / "claude.jsonl"
        marker = self.marker("claude-code")
        context = {"cwd": str(self.root), "session_id": "chat", "transcript_path": str(transcript)}
        launches = []

        def send(event, **extra):
            hosts.invoke_hook(context | {"hook_event_name": event} | extra, marker,
                              notice=lambda _: True, launch=lambda *args: launches.append(args))

        send("SessionStart")
        message = "Go OBS-1. Should the CSV include hidden columns?"
        for prompt_id, origin in (("bot", "automation"), ("user", "human")):
            send("UserPromptSubmit", prompt_id=prompt_id, prompt=message)
            self.assertFalse(launches)
            with transcript.open("a") as output:
                row = {"type": "user", "promptId": prompt_id, "origin": {"kind": origin}, "entrypoint": "cli",
                       "promptSource": "typed", "message": {"content": message}}
                output.write(json.dumps(row) + "\n")
            send("Stop", prompt_id=prompt_id)
        self.assertEqual(launches, [(self.root, "deliver", "OBS-1")])
        send("Stop", prompt_id="user")
        self.assertEqual(len(launches), 1)

    def test_claude_end_can_confirm_a_go_without_showing_a_notice(self):
        self.finding()
        self.finding(key="other-improvement", scope="Mention the relevant test file.")
        self.inbox.offer(lambda _: True)
        fb.enable(self.root, True)
        transcript = self.area / "claude.jsonl"
        marker = self.marker("claude-code")
        context = {"cwd": str(self.root), "session_id": "chat", "transcript_path": str(transcript)}
        calls = []

        def send(event, **extra):
            hosts.invoke_hook(context | {"hook_event_name": event} | extra, marker,
                              notice=lambda message: self.fail(message), launch=lambda *call: calls.append(call))

        send("SessionStart")
        send("UserPromptSubmit", prompt_id="human", prompt="go OBS-1")
        transcript.write_text(json.dumps({"type": "user", "promptId": "human", "origin": {"kind": "human"},
                                          "entrypoint": "cli", "promptSource": "typed",
                                          "message": {"content": "go OBS-1"}}) + "\n")
        send("SessionEnd")
        self.assertEqual(calls, [(self.root, "deliver", "OBS-1"), (self.root, "review")])
        self.assertEqual(self.inbox.inspect("OBS-1")["proposal"]["status"], "approved")
        self.assertEqual(self.inbox.inspect("OBS-2")["proposal"]["status"], "ready")

    def test_failed_return_preserves_positions(self):
        fb.enable(self.root, True)
        self.turn(1, end=True)
        with patch.object(hosts, "settings", return_value=(self.pin, {})), \
                patch.object(hosts, "review_brief", return_value=("brief", set(), {}, set())), \
                patch.object(hosts, "observe", side_effect=[Refused("interrupted"),
                    {"finding": None, "gap": "Missing original.", "follow_up": {}}]):
            self.assertEqual(hosts.review(self.root)["review"], "retry_due")
            self.assertEqual(self.inbox.inspect()["unreviewed"], 1)
            self.assertEqual(hosts.review(self.root)["reviewed"], 1)
        self.assertEqual(self.inbox.inspect()["unreviewed"], 0)

    def test_landing_review_uses_primary_after_feature_cleanup(self):
        linked = self.area / "linked"
        fixtures.git(self.root, "worktree", "add", "--detach", linked, self.pin)
        linked_run = linked / ".agent/runs/fixture"
        fb.enable(self.root, True)
        state = {"run_id": "fixture", "phase": "complete", "framework_revision": "verified-factory-revision",
                 "candidate": {"commit": "verified-feature"}}
        evidence = {"integrated": self.pin, "verified": "verified-feature"}
        args = Namespace(run="fixture", kind="landing", handoff=None)
        with patch("neumann_factory.run.load_run", return_value=(linked_run, state)), \
                patch("neumann_factory.session.require_current_coordinator"), \
                patch("neumann_factory.evidence.Evidence.validate_for_completion"), \
                patch.object(hosts, "checked_landing", return_value=evidence), \
                patch.object(hosts, "subprocess") as process:
            self.assertEqual(hosts.outcome(linked, args)["commit"], self.pin)
        fixtures.git(self.root, "worktree", "remove", linked)
        process.Popen.assert_called_once()
        self.assertEqual(process.Popen.call_args.args[0][-4:], ["--project", str(self.root), "feedback", "review"])
        self.assertEqual(process.Popen.call_args.kwargs["cwd"], self.root)
        recorded, = self.inbox.batch().values()
        self.assertEqual(recorded["commit"], self.pin)
        self.assertEqual(recorded["revision"], state["framework_revision"])
