"""An Observer suggestion delivered, landed and recorded end to end."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

from factory_case import SOURCE, VERSION_POLICY_KEY, commit, FactoryCase, git


class FeedbackLandingTests(FactoryCase):
    def test_observer_feedback_separate_verified_landing(self):
        from neumann_factory import feedback as fb, feedback_hosts as hosts
        from test_feedback import FINDING

        self.start()
        origin, origin_run = self.root, self.directory
        original_pin = self.config_path.read_bytes()
        original_evidence = {path.relative_to(origin_run): path.read_bytes()
                             for path in origin_run.rglob("*") if path.is_file()}
        old = git(self.framework, "rev-parse", "HEAD")
        target = self.area / "factory-target"
        shutil.copytree(self.framework, target)
        self.framework = target
        git(target, "config", "--local", VERSION_POLICY_KEY, "latest")
        (target / ".agent").mkdir()
        (target / ".agent/project.json").write_text(json.dumps(self.config | {"framework_ref": old}))
        (target / "requirements.md").write_text("R1: Link the verified Explorer entry point.\n")
        (target / ".gitignore").write_text("/.agent/runs/\n")
        commit(target)
        fb.enable(origin, True)
        inbox = fb.Inbox(origin)
        inbox.record("example", kind="landing", due=True)
        inbox.return_review(inbox.batch(), {"gap": "", "finding": FINDING | {"evidence": ["example"]}}, {})
        with patch.object(hosts, "FACTORY_ROOT", target):
            self.assertEqual(inbox.offer(lambda notice: "verified Explorer" in notice, hosts.factory_review), "OBS-1")
            proposal = inbox.decide("Go OBS-1. Should the CSV include hidden columns?", hosts.factory_review)
            token = proposal["handoff"]
            self.assertEqual(inbox.decide("go OBS-1", hosts.factory_review)["handoff"], token)
            launches = []
            hosts.decide_handoff(origin, inbox, proposal, {"notices": True}, lambda _: True,
                                 lambda *args: launches.append(args))
            self.assertEqual(launches, [(origin, "deliver", "OBS-1")])
            _, receipt = hosts.prepare_handoff(inbox, inbox.inspect("OBS-1")["proposal"])
            brief = fb.opening(target, receipt)
            self.assertIn(FINDING["scope"], brief)
            self.assertNotIn(str(origin), brief)
        coordinator = "00000000-0000-4000-8000-000000000001"
        with patch.dict(os.environ, {"CODEX_THREAD_ID": coordinator}):
            self.call("feedback", "claim", token, root=target)
            feature = self.area / "factory-feature"
            git(target, "worktree", "add", "-b", "codex/feedback-fixture", feature)
            self.root = feature
            self.runs = feature / ".agent/runs"
            proposal_path = feature / "openspec/changes/example/proposal.md"
            proposal_path.parent.mkdir(parents=True)
            proposal_path.write_text("Accepted example: link the verified Explorer entry point.\n")
            commit(feature)
            self.assignment.write_text("Deliver openspec/changes/example/proposal.md.")
            self.create_run()
            instructions = feature / "roles/explorer.md"
            instructions.write_text(instructions.read_text() + "\nLink the verified entry point.\n")
            commit(feature)
            self.call("integrate")
            self.report()
            completed = self.call("complete")
            self.assertEqual(completed["phase"], "complete")
            early = self.call("feedback", "outcome", "landing", "--run", self.run_id, "--handoff", token)
            self.assertEqual((early["commit"], early["on_main"]), (completed["candidate_commit"], False))
            with patch.object(hosts, "FACTORY_ROOT", target):
                hosts.reconcile(origin, inbox)
            self.assertEqual(inbox.inspect("OBS-1")["proposal"]["delivery"], "landing")
            self.assertNotIn("factory_landing", [event["kind"] for event in inbox.read()["events"].values()])
            (target / "unrelated.md").write_text("Concurrent project note.\n")
            commit(target)
            expected_tip = git(target, "rev-parse", "HEAD")
            # The supervisor executes real Git archival, checks, fast-forward and cleanup.
            # Stub the OpenSpec CLI's file operations so Python tests need no Node install.
            pnpm = self.area / "pnpm"
            pnpm.write_text("""#!/bin/sh
set -eu
test "$*" = 'spec archive example --yes'
mkdir -p openspec/changes/archive
mv openspec/changes/example openspec/changes/archive/2026-12-19-example
""")
            pnpm.chmod(0o755)
            environment = {**os.environ, "TMPDIR": str(self.area),
                           "PATH": str(self.area) + os.pathsep + os.environ["PATH"]}
            tool = [sys.executable, str(SOURCE / "tools/land.py")]

            def supervise(*args):
                result = subprocess.run([*tool, *args], cwd=target, env=environment,
                                        capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result.stdout

            prepared = supervise("prepare", "--project", str(feature), "--feature-branch",
                                  "codex/feedback-fixture", "--run", self.run_id)
            attempt = Path(next(line.removeprefix("Attempt: ") for line in prepared.splitlines()
                                if line.startswith("Attempt: ")))
            candidate = json.loads(attempt.read_bytes())["candidate"]["head"]
            self.assertNotEqual(candidate, completed["candidate_commit"])
            self.assertEqual(git(target, "rev-parse", "HEAD"), expected_tip)
            supervise("land", str(attempt), "--candidate", candidate, "--feedback-handoff", token)

        self.assertFalse(feature.exists())
        self.assertEqual(git(target, "rev-parse", "HEAD"), candidate)
        self.assertEqual(git(target, "rev-list", "--merges", f"{expected_tip}..{candidate}"), "")
        self.assertTrue((target / "openspec/changes/archive/2026-12-19-example/proposal.md").is_file())
        archived = Path.home() / ".local/share/neumann-factory/archive/fixture-one/.agent/runs" / self.run_id
        diagnostics = archived / "artifacts" / attempt.parent.name
        feedback = json.loads((diagnostics / "feedback-outcome.json").read_bytes())
        self.assertEqual(feedback["status"], "recorded", feedback)
        self.assertEqual(feedback["landing"], candidate)
        recorded = json.loads(feedback["stdout"])
        self.assertEqual(recorded["commit"], candidate)
        self.assertTrue(recorded["on_main"])
        with patch.object(hosts, "FACTORY_ROOT", target):
            hosts.reconcile(origin, inbox)
            outcome = inbox.inspect("OBS-1")["proposal"]
            self.assertEqual(outcome["delivery"], "landed")
            self.assertEqual(outcome["landed_revision"], recorded["commit"])
            event, = (item for item in inbox.read()["events"].values() if item["kind"] == "factory_landing")
            self.assertEqual(event["commit"], candidate)
            batch = {"old": {"kind": "turn", "at": fb.now(), "revision": old},
                     "updated": {"kind": "turn", "at": fb.now(), "revision": recorded["commit"]}}
            eligible, _ = hosts.follow_up_brief({"OBS-1": outcome}, batch, set(batch))
            self.assertEqual(eligible, {"OBS-1": ["updated"]})
            # A later report can name another commit, even after a review has used the first event.
            with inbox.change() as data:
                for identifier in data["events"]:
                    fb.save(inbox.accounted(identifier), {"at": fb.now()})
                data["events"].clear()
            file = fb.handoff_file(target, token)
            fb.save(file, {**fb.read(file), "commit": expected_tip})
            hosts.reconcile(origin, inbox)
            self.assertEqual(inbox.inspect("OBS-1")["proposal"]["landed_revision"], expected_tip)
            event, = inbox.read()["events"].values()
            self.assertEqual((event["kind"], event["commit"]), ("factory_landing", expected_tip))
        self.assertEqual(self.config_path.read_bytes(), original_pin)
        self.assertEqual({path.relative_to(origin_run): path.read_bytes()
                          for path in origin_run.rglob("*") if path.is_file()}, original_evidence)
