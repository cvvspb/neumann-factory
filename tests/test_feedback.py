"""Temporary Git and hook fixtures. Live terminal checks are recorded separately."""
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
import uuid

from neumann_factory import feedback as fb, feedback_hosts as hosts
from neumann_factory.common import Refused, digest
from neumann_factory.run import Run
import factory_case as fixtures
from stand_in_agents import INHERITED, OTHER_ACCOUNTS, StandInAgents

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
        self.factory = self.area / "factory"
        fixtures.make_repo(self.factory)
        (self.factory / "README.md").write_text("Fixture Factory\n")
        fixtures.commit(self.factory)
        framework = patch.object(hosts, "FACTORY_ROOT", self.factory)
        framework.start()
        self.addCleanup(framework.stop)
        home = fixtures.FactoryCase.isolated_home(self.area / "home")
        home.start()
        self.addCleanup(home.stop)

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

    def configure_verifier(self, root, runtime):
        config = root / ".agent/project.json"
        config.parent.mkdir(exist_ok=True)
        config.write_text(json.dumps({
            "project_id": root.name, "framework_ref": fixtures.git(self.factory, "rev-parse", "HEAD"),
            "documents": ["README.md"], "checks": [{"id": "fixture", "argv": ["git", "status"]}],
            "roles": {"verifier": {"runtime": runtime, "model": "fixture-model", "effort": "high"}},
        }))

    def approve(self, message):
        return self.inbox.decide(message, hosts.factory_review)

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
            Run.open(self.root)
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

    def test_interactive_chat_marks_its_launch_only_when_feedback_is_enabled(self):
        args = Namespace(role="explorer", overrides=None, inspect_only=False)
        selection = {"runtime": "codex", "model": "fixture-model", "effort": "high"}
        with patch.object(hosts.sys.stdin, "isatty", return_value=True), \
                patch.object(hosts.sys.stdout, "isatty", return_value=True), \
                patch.object(hosts, "instruction", return_value="Explorer instructions"), \
                patch.object(hosts, "settings", return_value=(self.pin, selection)), \
                patch.object(hosts, "open_chat", return_value=0) as opened:
            self.assertEqual(hosts.chat(self.root, args), {"exit_code": 0})
            opened.assert_called_once_with(selection, self.root, "Explorer instructions")
            fb.enable(self.root, True)
            hosts.chat(self.root, args)
        self.assertEqual(opened.call_args.args, (selection, self.root, "Explorer instructions"))
        self.assertEqual(opened.call_args.kwargs["hooks"], hosts.hooks())
        marker = json.loads(opened.call_args.kwargs["env"][hosts.CHAT])
        self.assertRegex(marker.pop("launch"), fb.TOKEN)
        self.assertEqual(marker, {"project": str(fb.storage(self.root)), "runtime": "codex", "role": "explorer",
                                  "revision": self.pin, "notices": True})

    def start_handoff(self, runtime, **answer):
        """Approve a new suggestion and deliver it to a stand-in Coordinator."""
        identifier = f"OBS-{len(self.inbox.read()['proposals']) + 1}"
        self.finding(key=f"handoff-{identifier.lower()}", scope=f"Document step {identifier}.")
        self.inbox.offer(lambda _: True, hosts.factory_review)
        token = self.approve(f"Go {identifier}")["handoff"]
        self.inbox.update_delivery(identifier, {"queued"}, delivery="dispatching")
        self.cli.answer(**answer)
        selection = {"runtime": runtime, "model": "fixture-model", "effort": "high"}
        changes = []
        update = self.inbox.update_delivery

        def record(inbox, *args, **fields):
            changes.append(fields["delivery"])
            return update(*args, **fields)

        settings = hosts.settings
        with self.cli.installed(), patch.object(fb.Inbox, "update_delivery", record), patch.object(
                hosts, "settings", lambda root, role: (self.revision, selection) if role == "coordinator"
                else settings(root, role)):
            result = hosts.deliver(self.root, identifier)
        return result, changes, self.inbox.inspect(identifier)["proposal"], fb.read(fb.handoff_file(self.factory, token))

    def test_an_approved_handoff_opens_a_factory_coordinator(self):
        fb.enable(self.root, True)
        self.cli = StandInAgents(self.area / "bin")
        self.revision = fixtures.git(self.factory, "rev-parse", "HEAD")
        session = str(uuid.uuid4())
        for runtime, opening in (("codex", {"type": "thread.started", "thread_id": session}),
                                 ("claude-code", {"type": "system", "subtype": "init", "session_id": session})):
            with self.subTest(runtime=runtime):
                result, changes, proposal, receipt = self.start_handoff(
                    runtime, stdout=json.dumps(opening) + "\n", status=3)
                self.assertEqual(result, {"handoff": "uncertain"})
                self.assertEqual(changes, ["starting", "launched", "uncertain"])
                self.assertEqual((proposal["launch_exit"], receipt["native_session"]), (3, session))
                call = self.cli.call()
                self.assertEqual((call["cwd"], call["prompt"]), (str(self.factory), fb.opening(self.factory, receipt)))
                self.assertFalse({*INHERITED, *(OTHER_ACCOUNTS if runtime == "claude-code" else ())} & call["env"].keys())

    def test_a_handoff_that_cannot_start_is_offered_for_manual_opening(self):
        fb.enable(self.root, True)
        self.cli = StandInAgents(self.area / "bin")
        self.revision = fixtures.git(self.factory, "rev-parse", "HEAD")
        for account in ({"loggedIn": False}, None, []):
            with self.subTest(account=account):
                self.cli.sign_in(account)
                result, changes, _, receipt = self.start_handoff("claude-code")
                self.assertEqual((result, changes), ({"handoff": "manual"}, ["starting", "manual"]))
                self.assertEqual(receipt["status"], "prepared")
                self.assertIsNone(self.cli.call())

    def test_a_handoff_that_reports_no_session_stays_uncertain(self):
        fb.enable(self.root, True)
        self.cli = StandInAgents(self.area / "bin")
        self.revision = fixtures.git(self.factory, "rev-parse", "HEAD")
        result, changes, _, receipt = self.start_handoff("codex", status=1)
        self.assertEqual((result, changes), ({"handoff": "uncertain"}, ["starting", "uncertain"]))
        self.assertNotIn("native_session", receipt)

    def test_a_handoff_whose_exchange_breaks_is_not_offered_again(self):
        fb.enable(self.root, True)
        self.cli = StandInAgents(self.area / "bin")
        self.revision = fixtures.git(self.factory, "rev-parse", "HEAD")
        with patch.object(hosts.Turn, "run", side_effect=OSError("read failed")):
            result, changes, _, _ = self.start_handoff("codex")
        self.assertEqual((result, changes), ({"handoff": "uncertain"}, ["starting", "uncertain"]))

    def test_next_notice_atomic_and_known_failure_retryable(self):
        self.finding()
        self.assertIsNone(self.inbox.offer(lambda _: False, hosts.factory_review))
        with ThreadPoolExecutor(max_workers=2) as workers:
            attempts = list(workers.map(lambda _: self.inbox.offer(lambda _: True, hosts.factory_review), range(2)))
        self.assertCountEqual(attempts, ["OBS-1", None])
        self.assertEqual(self.inbox.inspect("OBS-1")["proposal"]["status"], "offered")
        self.assertIsNone(self.inbox.offer(lambda _: True, hosts.factory_review))

    def test_scoped_decisions(self):
        self.finding()
        for text in ("go", "go OBS-1", '"go OBS-1"', "Example: go OBS-1", "go OBS-9"):
            self.assertIsNone(self.approve(text))
        self.inbox.offer(lambda _: True, hosts.factory_review)
        self.assertIsNone(self.approve("go OBS-1 but remove other behavior"))
        self.assertEqual(self.approve("defer OBS-1")["status"], "deferred")
        self.assertIsNone(self.inbox.offer(lambda _: True, hosts.factory_review))
        self.finding(scope="Link one verified Architect entry point.")
        self.assertIsNone(self.approve("go OBS-1"))
        self.assertEqual(self.inbox.offer(lambda _: True, hosts.factory_review), "OBS-2")
        self.assertEqual(self.approve("dismiss OBS-2")["status"], "dismissed")
        self.finding(scope="Link one verified Designer entry point.")
        self.assertIsNone(self.inbox.offer(lambda _: True, hosts.factory_review))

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
        self.assertIn("Anthropic via Claude Code for review and necessary rechecks", message)
        self.assertEqual(self.inbox.inspect("OBS-1")["proposal"]["status"], "offered")

    def test_explicit_show_uses_factory_verifier_and_bounds_mixed_reply(self):
        self.finding()
        self.configure_verifier(self.root, "codex")
        fb.enable(self.root, True)
        show = Namespace(feedback_command="show", id="OBS-1")
        rendered = hosts.execute(self.root, show)["notice"]
        self.assertIn("specs, relevant source, diff and check evidence", rendered)
        self.assertIn("Anthropic via Claude Code for review and necessary rechecks", rendered)
        message = "Go OBS-1. Which customers were in the export?"
        proposal = self.approve(message)
        target, receipt = hosts.prepare_handoff(self.inbox, proposal)
        opening = fb.opening(target, receipt)
        self.assertEqual(receipt["approval"]["decision"], "Go OBS-1")
        self.assertEqual(receipt["approval"]["review"]["destination"], "Anthropic")
        self.assertIn(FINDING["scope"], opening)
        self.assertIn("Go OBS-1", opening)
        self.assertIn("compare", opening.lower())
        for private in (str(self.root), message, "Which customers", FINDING["reason"], *proposal["sources"]):
            self.assertNotIn(private, json.dumps(receipt))
            self.assertNotIn(private, opening)

    def test_late_go_requires_fresh_display_and_reply(self):
        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                self.finding(key=f"entry-point-{legacy}", scope=f"Link one verified entry point ({legacy}).")
                identifier = "OBS-3" if legacy else "OBS-1"
                self.configure_verifier(self.factory, "codex")
                fb.enable(self.root, True)
                show = Namespace(feedback_command="show", id=identifier)
                self.assertNotIn("Anthropic", hosts.execute(self.root, show)["notice"])
                if legacy:
                    with self.inbox.change() as data:
                        data["proposals"][identifier].pop("offered_review")
                self.configure_verifier(self.factory, "claude-code")
                message = f"Go {identifier}"
                self.assertIsNone(self.approve(message))
                old = self.inbox.inspect(identifier)["proposal"]
                self.assertEqual(old["status"], "superseded")
                revised = old["superseded_by"]
                self.assertIn("Anthropic", hosts.execute(self.root, Namespace(
                    feedback_command="show", id=revised))["notice"])
                self.assertIsNone(self.approve(message))
                self.assertEqual(self.approve(f"Go {revised}")["status"], "approved")

    def test_go_at_claude_stop_cannot_borrow_a_new_offer_after_submit(self):
        self.finding()
        self.configure_verifier(self.factory, "codex")
        fb.enable(self.root, True)
        show = Namespace(feedback_command="show", id="OBS-1")
        hosts.execute(self.root, show)
        transcript = self.area / "claude.jsonl"
        marker = self.marker("claude-code")
        context = {"cwd": str(self.root), "session_id": "chat", "transcript_path": str(transcript)}
        launches = []

        def send(event, **extra):
            hosts.invoke_hook(context | {"hook_event_name": event} | extra, marker,
                              notice=lambda _: True, launch=lambda *call: launches.append(call))

        send("SessionStart")
        message = "Go OBS-1"
        send("UserPromptSubmit", prompt_id="first", prompt=message)
        self.configure_verifier(self.factory, "claude-code")
        revised = hosts.execute(self.root, show)["notice"]
        self.assertIn("Anthropic", revised)
        self.assertIn("Go OBS-2", revised)
        self.assertIsNone(self.approve(message))
        for prompt_id in ("first", "second"):
            if prompt_id == "second":
                message = "Go OBS-2"
                send("UserPromptSubmit", prompt_id=prompt_id, prompt=message)
            row = {"type": "user", "promptId": prompt_id, "origin": {"kind": "human"}, "entrypoint": "cli",
                   "promptSource": "typed", "message": {"content": message}}
            with transcript.open("a") as output:
                output.write(json.dumps(row) + "\n")
            send("Stop", prompt_id=prompt_id)
            if prompt_id == "first":
                self.assertFalse(launches)
                self.assertEqual(self.inbox.inspect("OBS-1")["proposal"]["status"], "superseded")
        self.assertEqual(launches, [(self.root, "deliver", "OBS-2")])

    def test_review_change_between_approval_and_delivery(self):
        self.finding()
        fb.enable(self.root, True)
        self.configure_verifier(self.factory, "codex")
        self.inbox.offer(lambda _: True, hosts.factory_review)
        proposal = self.approve("Go OBS-1")
        self.inbox.update_delivery("OBS-1", {"queued"}, delivery="dispatching")
        self.configure_verifier(self.factory, "claude-code")
        with patch.object(hosts, "Turn") as launch:
            self.assertEqual(hosts.deliver(self.root, "OBS-1"), {"handoff": "review_changed"})
        launch.assert_not_called()
        self.assertEqual(self.inbox.inspect("OBS-1")["proposal"]["status"], "superseded")
        self.assertEqual(self.inbox.inspect("OBS-2")["proposal"]["status"], "ready")
        self.assertFalse(fb.handoff_file(self.factory, proposal["handoff"]).exists())

    def test_review_approval_is_bound_to_recipient_and_material_within_runtime(self):
        cases = {"destination": "Different recipient", "material": "Private export and review material"}
        fb.enable(self.root, True)
        for index, (field, value) in enumerate(cases.items(), start=1):
            with self.subTest(field=field):
                self.finding(key=f"disclosure-{index}", scope=f"Document the workflow for step {index}.")
                identifier = f"OBS-{2 * index - 1}"
                self.assertEqual(self.inbox.offer(lambda _: True, hosts.factory_review), identifier)
                changed = hosts.factory_review() | {field: value}
                with patch.object(hosts, "factory_review", return_value=changed):
                    self.assertIsNone(self.approve(f"Go {identifier}"))
                    revised = self.inbox.inspect(identifier)["proposal"]["superseded_by"]
                    notice = hosts.execute(self.root, Namespace(feedback_command="show", id=revised))["notice"]
                    self.assertIn(value, notice)
                    self.assertEqual(self.approve(f"Go {revised}")["approval"]["review"], changed)

    def test_manual_handoff_refreshes_changed_review_and_withdraws_old_opening(self):
        self.finding()
        fb.enable(self.root, True)
        self.configure_verifier(self.factory, "codex")
        self.inbox.offer(lambda _: True, hosts.factory_review)
        old = self.approve("Go OBS-1")["handoff"]
        self.inbox.update_delivery("OBS-1", {"queued"}, delivery="manual")
        args = Namespace(feedback_command="handoff", id="OBS-1")
        self.assertNotIn("Anthropic", hosts.execute(self.root, args)["opening"])
        self.configure_verifier(self.factory, "claude-code")
        revised = hosts.execute(self.root, args)
        self.assertNotIn("opening", revised)
        self.assertIn("Anthropic", revised["notice"])
        with patch.dict(os.environ, {"CODEX_THREAD_ID": "00000000-0000-4000-8000-000000000001"}):
            with self.assertRaisesRegex(Refused, "review changed"):
                hosts.claim(self.factory, old)
        self.assertIsNone(self.approve("Go OBS-1"))
        self.assertNotEqual(self.approve("Go OBS-2")["handoff"], old)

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
        self.inbox.offer(lambda _: True, hosts.factory_review)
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
        self.inbox.offer(lambda _: True, hosts.factory_review)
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
                patch.object(hosts, "ask", side_effect=[Refused("interrupted"),
                    json.dumps({"finding": None, "gap": "Missing original.", "follow_up": {}})]):
            self.assertEqual(hosts.review(self.root)["review"], "retry_due")
            self.assertEqual(self.inbox.inspect()["unreviewed"], 1)
            self.assertEqual(hosts.review(self.root)["reviewed"], 1)
        self.assertEqual(self.inbox.inspect()["unreviewed"], 0)

    def test_landing_review_uses_primary_after_feature_cleanup(self):
        linked = self.area / "linked"
        fixtures.git(self.root, "worktree", "add", "--detach", linked, self.pin)
        fb.enable(self.root, True)
        run = Mock(updated_at="recorded")
        run.facts.run_id, run.facts.framework_revision = "fixture", "verified-factory-revision"
        run.progress.phase, run.progress.candidate = "complete", {"commit": "verified-feature"}
        (linked / "feature.txt").write_text("Not on main yet.\n")
        feature = fixtures.commit(linked) or fixtures.git(linked, "rev-parse", "HEAD")
        args = Namespace(run="fixture", kind="landing", handoff=None, commit=self.pin)
        with patch("neumann_factory.run.Run.read", return_value=run), \
                patch.object(hosts, "subprocess") as process:
            early = Namespace(run="fixture", kind="landing", handoff=None, commit=feature)
            self.assertFalse(hosts.outcome(linked, early)["on_main"])
            process.reset_mock()
            self.assertEqual(hosts.outcome(linked, args),
                             {"outcome": "landing", "commit": self.pin, "on_main": True})
        fixtures.git(self.root, "worktree", "remove", linked)
        process.Popen.assert_called_once()
        self.assertEqual(process.Popen.call_args.args[0][-4:], ["--project", str(self.root), "feedback", "review"])
        self.assertEqual(process.Popen.call_args.kwargs["cwd"], self.root)
        early, recorded = self.inbox.batch().values()
        self.assertEqual((early["commit"], early["on_main"]), (feature, False))
        self.assertEqual((recorded["commit"], recorded["on_main"]), (self.pin, True))
        self.assertEqual(recorded["revision"], "verified-factory-revision")
