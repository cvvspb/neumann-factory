"""Risk tests against real temporary Git checkouts and subprocesses; no model mocks."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import signal
import subprocess
import sys
import tempfile
from textwrap import dedent
import time
import unittest
import uuid
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parents[1]
VERSION_POLICY_KEY = "neumannFactory.versionPolicy"
STANDALONE_ROLES = ("explorer", "architect")
RUNTIME_IDENTITY_ENV = ("CODEX_SESSION_ID", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID")


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True).stdout.decode().strip()


def make_repo(root):
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.name", "Fixture")
    git(root, "config", "user.email", "fixture@example.invalid")
    git(root, "config", "commit.gpgsign", "false")


def commit(root):
    git(root, "add", ".")
    git(root, "commit", "-qm", "fixture candidate")


class FeatureCleanupTests(unittest.TestCase):
    """Exercise the operating guide's cleanup commands in disposable repositories."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="feature-cleanup-")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.primary = self.home / "primary"
        self.project = self.home / "feature checkout"
        make_repo(self.primary)
        (self.primary / ".gitignore").write_text("/.agent/runs/\n")
        commit(self.primary)
        git(self.primary, "worktree", "add", "-b", "codex/example", self.project)
        (self.project / "feature").write_text("verified")
        commit(self.project)
        self.tip = git(self.project, "rev-parse", "HEAD")
        git(self.primary, "branch", "unrelated", self.tip)
        run = self.project / ".agent/runs/example"
        (run / "artifacts").mkdir(parents=True)
        self.record = run / "run.json"
        self.record.write_text(json.dumps({"phase": "complete", "candidate": {"commit": self.tip}}))
        self.archive = self.home / ".local/share/neumann-factory/archive/project/.agent/runs/example"

    def cleanup_feature(self, **overrides):
        guide = (SOURCE / "docs/OPERATING_GUIDE.md").read_text()
        blocks = (part.partition("```")[0] for part in guide.split("```sh\n")[1:])
        recipe, = (block for block in blocks if 'git worktree remove "$PROJECT"' in block)
        landed = git(self.primary, "rev-parse", "main")
        env = dict(os.environ, HOME=str(self.home), PRIMARY=str(self.primary), PROJECT=str(self.project),
                   PROJECT_ID="project", RUN="example", TARGET_REF="refs/heads/main",
                   FEATURE_BRANCH="codex/example", FEATURE_COMMIT=self.tip,
                   CANDIDATE=landed, INTEGRATED_COMMIT=landed)
        env.update(overrides)
        result = subprocess.run(["sh", "-c", dedent(recipe)], cwd=self.primary,
                                env=env, capture_output=True, text=True)
        self.assertEqual(git(self.primary, "rev-parse", "main"), landed)
        self.assertEqual(git(self.primary, "rev-parse", "unrelated"), self.tip)
        return result

    def test_delivery_removes_only_the_landed_branch_and_worktree(self):
        git(self.primary, "merge", "--ff-only", self.tip)
        result = self.cleanup_feature()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.archive / "run.json").is_file())
        self.assertFalse(self.project.exists())
        self.assertFalse(git(self.primary, "branch", "--list", "codex/example"))

    def test_replayed_source_can_be_recovered_from_archive(self):
        (self.primary / "other").touch()
        commit(self.primary)
        git(self.primary, "cherry-pick", self.tip)
        result = self.cleanup_feature()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(git(self.primary, "branch", "--list", "codex/example"))
        restored = self.home / "restored"
        git(self.home, "clone", "--no-local", "--single-branch", self.primary, restored)
        self.assertNotIn(self.tip, git(restored, "rev-list", "--all"))
        git(restored, "fetch", self.archive / "artifacts/feature.bundle", "refs/heads/codex/example")
        self.assertEqual(git(restored, "rev-parse", "FETCH_HEAD"), self.tip)

    def test_failed_prerequisites_preserve_worktree_and_branch(self):
        self.assertNotEqual(self.cleanup_feature(INTEGRATED_COMMIT=self.tip, CANDIDATE=self.tip).returncode, 0)
        git(self.primary, "merge", "--ff-only", self.tip)
        self.assertNotEqual(self.cleanup_feature(FEATURE_BRANCH="main").returncode, 0)
        git(self.primary, "worktree", "lock", self.project)
        self.assertNotEqual(self.cleanup_feature().returncode, 0)
        git(self.primary, "worktree", "unlock", self.project)
        (self.archive / "run.json").write_text("different")
        self.assertNotEqual(self.cleanup_feature().returncode, 0)
        self.assertEqual(git(self.project, "symbolic-ref", "HEAD"), "refs/heads/codex/example")

    def test_incomplete_or_stale_run_cannot_authorize_cleanup(self):
        git(self.primary, "merge", "--ff-only", self.tip)
        for phase, commit_id in [("verifying", self.tip), ("complete", git(self.primary, "rev-parse", "HEAD^"))]:
            self.record.write_text(json.dumps({"phase": phase, "candidate": {"commit": commit_id}}))
            self.assertNotEqual(self.cleanup_feature().returncode, 0)
            self.assertEqual(git(self.project, "rev-parse", "HEAD"), self.tip)

    def test_new_work_on_the_branch_survives(self):
        git(self.primary, "merge", "--ff-only", self.tip)
        (self.project / "new").touch()
        self.assertNotEqual(self.cleanup_feature().returncode, 0)
        commit(self.project)
        self.assertNotEqual(self.cleanup_feature().returncode, 0)
        self.assertTrue((self.project / "new").exists())
        self.assertNotEqual(git(self.primary, "rev-parse", "codex/example"), self.tip)

    def test_another_checkout_keeps_the_branch(self):
        git(self.primary, "merge", "--ff-only", self.tip)
        other = self.home / "second"
        git(self.primary, "worktree", "add", "--force", other, "codex/example")
        self.assertNotEqual(self.cleanup_feature().returncode, 0)
        self.assertEqual(git(other, "rev-parse", "HEAD"), self.tip)


class FactoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.framework_temp = tempfile.TemporaryDirectory(prefix="factory-definitions-")
        cls.framework = Path(cls.framework_temp.name) / "framework"
        make_repo(cls.framework)
        for name in ("neumann-factory", "AGENTS.md"):
            shutil.copyfile(SOURCE / name, cls.framework / name)
        for folder in ("roles", "workflows", "tracing", "neumann_factory"):
            shutil.copytree(SOURCE / folder, cls.framework / folder, ignore=shutil.ignore_patterns("__pycache__"))
        commit(cls.framework)

    @classmethod
    def tearDownClass(cls):
        cls.framework_temp.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="factory-risk-")
        self.addCleanup(self.temp.cleanup)
        self.area = Path(self.temp.name)
        home = self.area / "home"
        home.mkdir()
        env = {key: value for key, value in os.environ.items() if key not in RUNTIME_IDENTITY_ENV}
        env.pop("CLAUDE_CODE_SAFE_MODE", None)
        isolated = patch.dict(os.environ, {**env, "HOME": str(home)}, clear=True)
        isolated.start()
        self.addCleanup(isolated.stop)
        self.user_defaults = home / ".config/neumann-factory/role-defaults.json"
        self.root = self.area / "project"
        make_repo(self.root)
        (self.root / "requirements.md").write_text("R1: a bounded verified change.\n")
        (self.root / "AGENTS.md").write_text("Preserve unrelated work.\n")
        (self.root / ".gitignore").write_text("keep-this-entry\n__pycache__/\n")
        (self.root / "code.py").write_text("print('candidate')\n")
        self.assignment = self.area / "assignment.md"
        self.assignment.write_text("Implement R1 in code.py; no external actions. Next: builder.\n")
        self.config_path = self.root / ".agent/project.json"
        self.config_path.parent.mkdir()
        self.config = {"project_id": "fixture-one",
                       "framework_ref": git(self.framework, "rev-parse", "HEAD"),
                       "documents": ["requirements.md"],
                       "checks": [{"id": "unit", "argv": [sys.executable, "-B", "-c", "print('captured')"]}]}
        self.config_path.write_text(json.dumps(self.config))
        self.call("init")
        commit(self.root)
        self.runs = self.root / ".agent/runs"

    def call(self, *args, expected=0, root=None):
        return self.invoke("--project", str(root or self.root), *args, expected=expected)

    def invoke(self, *args, cwd=None, expected=0):
        process = subprocess.run([sys.executable, str(self.framework / "neumann-factory"), *args],
                                 cwd=cwd, capture_output=True, text=True)
        self.assertEqual(process.returncode, expected, process.stdout + process.stderr)
        return json.loads(process.stdout) if expected == 0 else process

    def state(self):
        return json.loads((self.directory / "run.json").read_text())

    @property
    def directory(self):
        return self.runs / self.run_id

    def start_args(self, change="requirements.md", *additional):
        return ("start", "--change", change, *additional, "--assignment", str(self.assignment))

    def create_run(self, *extra, changes=()):
        result = self.call(*self.start_args(*changes), *extra)
        self.run_id = result["run_id"]
        return result

    def start(self, *extra, changes=()):
        self.create_run(*extra, changes=changes)
        self.call("integrate")

    def cp(self, *extra, expected=0):
        return self.call("checkpoint", *extra, expected=expected)

    def assert_next_action(self, expected, *, checkpoint=None):
        record = self.directory / "run.json"
        before = record.read_bytes()
        saved = json.loads(before)["next_action"]
        self.assertIn(expected, saved)
        if checkpoint is not None:
            self.assertEqual(checkpoint["next_action"], saved)
        handoff = self.directory / "handoff.md"
        self.assertIn("\n" + saved + "\n", handoff.read_text())
        resumed = self.call("resume", "--run", self.run_id)
        self.assertEqual(resumed["next_action"], saved)
        self.assertIn("\n" + saved + "\n", handoff.read_text())
        self.assertEqual(record.read_bytes(), before)
        return saved

    def check(self, expected=0, identity="unit"):
        return self.call("check", "--id", identity, expected=expected)

    def report(self, *, expected=0, session_args=(), **overrides):
        state = self.state()
        latest = {c["check_id"]: c for c in state["checks"]}
        report = {"verdict": "pass", "candidate_commit": state["candidate"]["commit"],
                  "accepted_input_fingerprint": state["accepted_input_fingerprint"],
                  "required_check_ids": state["required_check_ids"],
                  "evidence_ids": [latest[k]["id"] for k in state["required_check_ids"] if k in latest],
                  "requirement_references": ["requirements.md#R1"], "omissions": []}
        report.update(overrides)
        path = self.area / "report.json"
        path.write_text(json.dumps(report))
        return self.cp("--report-kind", "verifier", "--report", str(path), *session_args, expected=expected)

    def role_file(self, roles, name="role-overrides.json"):
        path = self.area / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"roles": roles}))
        return str(path)

    def start_settings(self, overrides):
        selection = self.call("role-settings", "--role", "coordinator", "--overrides", self.role_file(overrides))
        path = self.area / "role-selection.json"
        path.write_text(json.dumps(selection))
        return "--role-settings", str(path)

    def project_roles(self, roles):
        path = self.root / ".agent/project.json"
        config = json.loads(path.read_text())
        config["roles"] = roles
        path.write_text(json.dumps(config))
        commit(self.root)

    def legacy_run(self):
        path = self.directory / "run.json"
        state = self.state()
        del state["role_settings"]
        path.write_text(json.dumps(state))

    def change_command(self, script, timeout=3):
        path = self.root / ".agent/project.json"
        config = json.loads(path.read_text())
        config["checks"][0].update(argv=[sys.executable, "-B", "-c", script], timeout_seconds=timeout)
        path.write_text(json.dumps(config))
        commit(self.root)

    def add_second_check(self):
        config = json.loads(self.config_path.read_text())
        config["checks"].append(dict(config["checks"][0], id="second"))
        self.config_path.write_text(json.dumps(config))
        commit(self.root)

    def test_role_settings_layer_independently_and_supply_native_arguments(self):
        source = self.call("role-settings", "--role", "designer")
        self.assertEqual(source["argv"], ["--model", "gpt-6.2-sol", "-c", 'model_reasoning_effort="high"'])
        shipped = source["role_settings"]
        for role in ("designer", "coordinator", "builder", "observer"):
            self.assertEqual(shipped[role], {
                "runtime": "codex", "model": "gpt-6.2-sol", "effort": "high",
                "sources": dict.fromkeys(("runtime", "model", "effort"), "shipped"),
            })
        verifier = self.call("role-settings", "--role", "verifier")
        self.assertEqual(verifier["argv"], ["--model", "claude-opus-5-5", "--effort", "high"])
        self.assertEqual(shipped["verifier"]["runtime"], "claude-code")
        self.role_file({
            "builder": {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "xhigh"},
            "coordinator": {"runtime": "codex", "effort": "medium"},
        }, self.user_defaults)
        self.assertEqual(self.call("role-settings")["role_settings"]["builder"]["effort"], "xhigh")
        self.project_roles({
            "builder": {"runtime": "codex", "model": "gpt-6-luna"},
            "verifier": {"runtime": "claude-code", "model": "claude-sonnet-5"},
        })
        role = self.call("role-settings")["role_settings"]["builder"]
        self.assertEqual(role, {"runtime": "codex", "model": "gpt-6-luna", "effort": "high",
                                "sources": {"runtime": "project", "model": "project", "effort": "shipped"}})
        self.start(*self.start_settings({"builder": {"model": "gpt-6.2-astra"}}))
        saved = self.state()["role_settings"]
        selection = json.loads((self.area / "role-selection.json").read_bytes())
        self.assertEqual(saved, selection["role_settings"])
        self.assertEqual(saved["builder"], role | {
            "model": "gpt-6.2-astra", "sources": role["sources"] | {"model": "caller"},
        })
        self.assertEqual(saved["verifier"]["model"], "claude-sonnet-5")
        self.assertEqual(saved["verifier"]["sources"]["model"], "project")
        self.assertEqual(saved["coordinator"]["effort"], "medium")
        self.assertEqual(saved["coordinator"]["sources"]["effort"], "user")
        self.assertEqual(saved["designer"], shipped["designer"])
        self.user_defaults.unlink()
        effort = self.role_file({"builder": {"effort": "medium"}, "verifier": {
            "runtime": "codex", "model": "gpt-6.2-sol", "effort": "high",
        }})
        resolved = self.call("role-settings", "--role", "verifier", "--overrides", effort)
        self.assertEqual(resolved["argv"], ["--model", "gpt-6.2-sol", "-c", 'model_reasoning_effort="high"'])
        self.assertEqual(resolved["role_settings"]["builder"]["model"], "gpt-6-luna")
        self.assertEqual(resolved["role_settings"]["builder"]["effort"], "medium")
        self.assertEqual(resolved["role_settings"]["coordinator"], shipped["coordinator"])
        self.assertEqual(self.call("role-settings")["role_settings"]["verifier"]["runtime"], "claude-code")

    def test_role_settings_refuse_incomplete_switch_and_bad_defaults_before_launch(self):
        switch = {"runtime": "claude-code"}
        for entry, message in (
            (switch, "requires a concrete model ID"),
            (switch | {"model": "claude-opus-5-5"}, "supply an explicit effort"),
            ({"model": "opus"}, "concrete model ID"),
        ):
            with self.subTest(entry=entry):
                override = self.role_file({"builder": entry})
                result = self.call("role-settings", "--overrides", override, expected=2)
                self.assertIn("builder", result.stderr)
                self.assertIn(message, result.stderr)
        self.project_roles({"builder": {"model": "gpt-6-luna"}})
        self.assertIn(".builder.runtime is required", self.call("role-settings", expected=2).stderr)
        self.assertEqual(list(self.runs.glob("*/")), [])

    def test_user_defaults_follow_the_user_across_clones_and_freeze_at_start(self):
        clone = self.area / "another-factory"
        git(self.area, "clone", "--quiet", "--no-local", self.framework, clone)
        git(clone, "config", "--local", "neumannFactory.roleDefaultsFile", "obsolete.json")
        shipped = self.call("role-settings")
        self.assertFalse(self.user_defaults.parent.exists())
        self.role_file({"builder": {"runtime": "codex", "effort": "medium"}}, self.user_defaults)
        first = self.call("role-settings")
        self.assertEqual(first["role_settings"]["builder"], {
            "runtime": "codex", "model": "gpt-6.2-sol", "effort": "medium",
            "sources": {"runtime": "user", "model": "shipped", "effort": "user"},
        })
        self.framework = clone
        self.assertEqual(self.call("role-settings"), first)
        self.start()
        self.assertEqual(self.state()["role_settings"], first["role_settings"])

        self.role_file({"builder": {"runtime": "codex", "effort": "low"}}, self.user_defaults)
        updated = self.call("role-settings")
        self.assertEqual(updated["role_settings"]["builder"]["effort"], "low")
        self.assertEqual(self.call("role-settings", "--run", self.run_id), first)
        self.call("cancel")
        self.create_run()
        self.user_defaults.unlink()
        self.assertEqual(self.call("role-settings"), shipped)
        self.assertEqual(self.call("role-settings", "--run", self.run_id), updated)
        self.user_defaults.write_text("{")
        self.assertEqual(self.call("role-settings", "--run", self.run_id), updated)
        self.assertFalse(self.call("resume", "--run", self.run_id)["mismatches"])

    def test_invalid_user_defaults_identify_the_file_before_lookup_or_start(self):
        def refused(message):
            for command in (("role-settings",), self.start_args()):
                result = self.call(*command, expected=2)
                self.assertIn(str(self.user_defaults), result.stderr)
                self.assertIn(message, result.stderr)
            self.assertEqual(list(self.runs.glob("*/")), [])

        self.user_defaults.mkdir(parents=True)
        refused("Cannot load")
        self.user_defaults.rmdir()
        self.user_defaults.symlink_to(self.area / "missing")
        refused("Cannot load")
        self.user_defaults.unlink()
        self.user_defaults.write_text("{")
        refused("Cannot load")
        self.role_file({"builder": {"effort": "low"}}, self.user_defaults)
        refused(".builder.runtime is required")
        self.role_file({"builder": {"runtime": "claude-code"}}, self.user_defaults)
        refused("supply an explicit model")
        self.role_file({"builder": {"runtime": "claude-code", "model": "claude-opus-5-5"}}, self.user_defaults)
        refused("supply an explicit effort")
        self.start(*self.start_settings({"builder": {"effort": "high"}}))
        self.assertEqual(self.state()["role_settings"]["builder"]["sources"],
                         {"runtime": "user", "model": "user", "effort": "caller"})

    def test_standalone_roles_use_the_selected_revision_without_attaching_or_bypassing_a_pin(self):
        target = self.area / "unattached"
        make_repo(target)
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        for role in STANDALONE_ROLES:
            (self.framework / f"roles/{role}.md").write_text("Later instructions.\n")
        commit(self.framework)
        head = git(self.framework, "rev-parse", "HEAD")
        for role in STANDALONE_ROLES:
            with self.subTest(role=role):
                lookup = ("role-settings", "--role", role)
                direct = self.call(*lookup, root=target)
                self.assertEqual(direct["framework_revision"], head)
                self.assertEqual(direct["role"], role)
                self.assertEqual(direct["role_settings"], {role: {
                    "runtime": "codex", "model": "gpt-6.2-sol", "effort": "high",
                    "sources": dict.fromkeys(("runtime", "model", "effort"), "shipped"),
                }})
                self.assertEqual(direct["argv"], ["--model", "gpt-6.2-sol", "-c", 'model_reasoning_effort="high"'])
                self.assertEqual(self.call(*lookup)["framework_revision"], self.config["framework_ref"])
        self.assertFalse((target / ".agent").exists())
        self.assertEqual(git(target, "status", "--porcelain"), "")
        with (self.framework / "neumann-factory").open("a") as helper:
            helper.write("\n# New helper\n")
        commit(self.framework)
        for role in STANDALONE_ROLES:
            self.assertIn(f"Helper differs from selected Factory revision {self.config['framework_ref']}",
                          self.call("role-settings", "--role", role, expected=2).stderr)

    def test_project_defaults_to_current_worktree_and_explicit_root_wins(self):
        linked = self.area / "feature"
        git(self.root, "worktree", "add", "--detach", linked, "HEAD")
        nested = linked / "src"
        nested.mkdir()
        (nested / "task.md").write_text("Build R1 from this worktree.")
        start_linked = ("start", "--change", "requirements.md", "--assignment", "task.md")
        earlier = self.invoke(*start_linked, cwd=nested)["run_id"]
        self.invoke("cancel", "--reason", "Replacing earlier run", cwd=nested)
        linked_run = self.invoke(*start_linked, cwd=nested)
        state = json.loads((linked / ".agent/runs" / linked_run["run_id"] / "run.json").read_bytes())
        self.assertEqual(state["checkout_root"], str(linked.resolve()))
        self.assertEqual(state["framework_revision"], self.config["framework_ref"])
        self.assertEqual(state["change"], "requirements.md")
        self.assertNotIn("change_id", state)
        self.assertEqual(list(self.runs.glob("*/")), [])

        self.create_run()
        self.call("cancel")
        self.start()
        self.invoke("checkpoint", "--blocker", "Waiting in linked worktree", cwd=nested)
        resumed = self.invoke("resume", cwd=linked)
        self.assertEqual(resumed["run_id"], linked_run["run_id"])
        self.assertEqual(resumed["phase"], "building")
        self.assertTrue(resumed["blocked"])
        self.assertEqual(self.invoke("resume", "--run", earlier, cwd=linked)["phase"], "cancelled")
        self.assertEqual(self.invoke("--project", str(self.root), "resume", cwd=nested)["run_id"], self.run_id)
        self.assertEqual(self.state()["phase"], "verifying")

    def test_active_commands_reject_removed_run_flags(self):
        self.create_run()
        for command, args in (("dispatch", ()), ("checkpoint", ("--reason", "fixture")),
                              ("integrate", ()), ("repair", ()), ("cancel", ()),
                              ("check", ("--id", "unit")), ("complete", ())):
            with self.subTest(command=command):
                refused = self.call(command, *args, "--run", self.run_id, expected=2)
                self.assertIn("unrecognized arguments: --run", refused.stderr)
        for flag in ("--r", "--ru", "--run"):
            with self.subTest(flag=flag):
                refused = self.call("checkpoint", "--reason", "fixture", flag, self.run_id, expected=2)
                self.assertIn("unrecognized arguments: " + flag, refused.stderr)

    def test_active_commands_refuse_zero_or_multiple_runs(self):
        commands = (("resume",), ("check", "--id", "unit"), ("dispatch",),
                    ("checkpoint", "--reason", "fixture"), ("integrate",), ("repair",),
                    ("cancel",), ("complete",))
        for args in commands:
            self.assertIn("No active run", self.call(*args, expected=2).stderr)
        self.start()
        self.check()
        self.report()
        self.call("complete")
        completed = self.run_id
        self.create_run()
        self.call("cancel")
        cancelled = self.run_id
        for args in commands:
            self.assertIn("No active run", self.call(*args, expected=2).stderr)
        for run_id, phase in ((completed, "complete"), (cancelled, "cancelled")):
            self.assertEqual(self.call("resume", "--run", run_id)["phase"], phase)
            self.assertEqual(self.call("role-settings", "--run", run_id)["role_settings"], self.state()["role_settings"])
        self.start()
        other = self.runs / "other"
        other.mkdir()
        (other / "run.json").write_text(json.dumps(self.state() | {"run_id": other.name, "blockers": ["Waiting"]}))
        for args in commands:
            before = (self.directory / "run.json").read_bytes()
            self.assertIn("Multiple active runs", self.call(*args, expected=2).stderr)
            self.assertEqual((self.directory / "run.json").read_bytes(), before)
        self.assertEqual(self.call("resume", "--run", self.run_id)["phase"], "verifying")

    def test_active_selection_refuses_unsafe_or_incomplete_records(self):
        self.start()
        active = self.directory / "run.json"
        before = active.read_bytes()
        sibling = self.runs / "sibling"
        sibling.symlink_to(self.directory, target_is_directory=True)
        self.assertIn("Symlink", self.dispatch(expected=2).stderr)
        sibling.unlink()
        sibling.mkdir()
        record = sibling / "run.json"
        self.assertIn("run record", self.call("resume", expected=2).stderr)
        record.symlink_to(active)
        self.assertIn("Symlink", self.call("resume", expected=2).stderr)
        record.unlink()
        record.write_text("{")
        self.assertIn("Invalid run record", self.check(expected=2).stderr)
        previous = self.state() | {"run_id": sibling.name, "phase": "complete"}
        for field, value in (("run_id", self.run_id), ("checkout_root", str(self.area)),
                             ("phase", "unknown"), ("assignments", []), ("checks", [None]), ("sessions", [None])):
            with self.subTest(field=field):
                record.write_text(json.dumps(previous | {field: value}))
                self.assertIn(str(record), self.cp("--blocker", "Waiting", expected=2).stderr)
        self.assertEqual((self.directory / "run.json").read_bytes(), before)
        self.assertFalse((self.directory / "artifacts").exists())
        self.assertEqual(self.call("resume", "--run", self.run_id)["run_id"], self.run_id)
        git(self.root, "add", "--force", str(record))
        for args in (("resume", "--run", self.run_id), ("role-settings", "--run", self.run_id),
                     ("dispatch",)):
            self.assertIn("Execution files are already tracked", self.call(*args, expected=2).stderr)

    def test_lifecycle_commands_refuse_incomplete_records_before_writing(self):
        self.create_run()
        building = self.state()
        self.call("integrate")
        verifying = self.state()
        record = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        original_handoff = handoff.read_bytes()
        for command, phase in (("integrate", "building"), ("repair", "verifying"), ("cancel", "building")):
            for field, missing in (("starting_commit", None), ("candidate", None), ("candidate", "commit"),
                                   ("assignments", "path"), ("assignments", "attempt"),
                                   ("required_check_ids", None), ("history", None), ("reports", None)):
                with self.subTest(command=command, field=field, missing=missing):
                    state = json.loads(json.dumps(building if phase == "building" else verifying))
                    if field == "candidate" and missing == "commit":
                        state["candidate"] = dict(verifying["candidate"])
                    if missing is None:
                        del state[field]
                    elif field == "assignments":
                        del state[field][-1][missing]
                    else:
                        del state[field][missing]
                    before = json.dumps(state).encode()
                    record.write_bytes(before)
                    refusal = self.call(command, expected=2)
                    self.assertIn(f"Incomplete or invalid run record: {record.resolve()} ({field})", refusal.stderr)
                    self.assertEqual(record.read_bytes(), before)
                    self.assertEqual(handoff.read_bytes(), original_handoff)

    def test_project_refuses_missing_checkout_and_explicit_subdirectory(self):
        self.invoke("init", cwd=self.area, expected=2)
        self.assertFalse((self.area / ".agent").exists())
        nested = self.root / "src"
        nested.mkdir()
        result = self.invoke("--project", str(nested), "init", cwd=self.root, expected=2)
        self.assertIn("Git checkout root", result.stderr)
        self.assertFalse((nested / ".agent").exists())

    def test_cli_rejects_removed_options(self):
        start = self.start_args()
        for args in (("--version", "role-settings"), ("--framework=" + str(self.framework), "role-settings"),
                     ("init", "--config", str(self.config_path)), ("init", "--ref", "HEAD"),
                     (*start, "--change-id", "extra")):
            with self.subTest(args=args):
                result = self.invoke(*args, cwd=self.root, expected=2)
                self.assertIn("unrecognized arguments", result.stderr)
        self.assertEqual(git(self.root, "status", "--porcelain"), "")
        self.assertFalse((self.root / ".agent/runs").exists())

    def test_start_rejects_obsolete_options_before_creating_run(self):
        for obsolete in (("--run", "codex"), ("--next", "Dispatch the Builder"),
                         ("--binding-file", "AGENTS.md"), ("--binding-file=AGENTS.md",),
                         ("--required", "unit"), ("--reason", "Start this run"),
                         ("--required=unit",), ("--reason=Start this run",),
                         ("--run=codex",), ("--next=Dispatch the Builder",)):
            with self.subTest(obsolete=obsolete):
                result = self.call(*self.start_args(), *obsolete, expected=2)
                self.assertIn("unrecognized arguments", result.stderr)
                self.assertIn(obsolete[0], result.stderr)
                self.assertFalse(self.runs.exists())

    def test_start_requires_exactly_one_change_list(self):
        for selection in ((), ("--change",), ("--change", "requirements.md", "--change", "AGENTS.md")):
            with self.subTest(selection=selection):
                refused = self.call("start", *selection, "--accepted-revision", "HEAD",
                                    "--assignment", str(self.assignment), expected=2)
                self.assertIn("--change", refused.stderr)
                self.assertFalse(self.runs.exists())

    def test_start_rejects_duplicate_change_paths(self):
        for paths in (("requirements.md", "requirements.md"), ("requirements.md", "AGENTS.md", "./AGENTS.md")):
            with self.subTest(paths=paths):
                refused = self.call(*self.start_args(*paths), "--accepted-revision", "HEAD", expected=2)
                self.assertIn("unique", refused.stderr)
                self.assertEqual(list(self.runs.glob("*/")), [])

    def test_checkpoint_rejects_removed_flags_and_invalid_blockers_without_mutation(self):
        self.start()
        self.check()
        self.report()

        def saved_files():
            return {path: path.read_bytes() for path in self.runs.rglob("*") if path.is_file()}

        before = saved_files()
        for flag, options in (
                ("--required", ("--required", "unit")),
                ("--required", ("--ack-stopped", "--required=unit")),
                ("--reconcile", ("--reconcile", "--accepted-revision", "HEAD")),
                ("--next", ("--next", "Dispatch an extra Builder")),
                ("--phase", ("--phase", "verifying")),
                ("--phase", ("--phase=cancelled",)),
                ("--phase", ("--phase", "blocked")),
                ("--repair", ("--clear-blockers", "--repair"))):
            with self.subTest(options=options):
                refused = self.cp(*options, expected=2)
                self.assertIn("unrecognized arguments: " + flag, refused.stderr)
                self.assertEqual(saved_files(), before)
        for options, error in (
                (("--blocker", "Waiting", "--clear-blockers"), "not allowed with argument"),
                (("--clear-blockers", "--blocker", "Waiting"), "not allowed with argument"),
                (("--blocker", "Waiting", "--blocker", " \t"), "must be nonempty")):
            with self.subTest(options=options):
                self.assertIn(error, self.cp(*options, expected=2).stderr)
                self.assertEqual(saved_files(), before)

    def test_blockers_pause_and_resume_both_phases_without_changing_evidence(self):
        self.create_run()
        self.check()
        for phase in ("building", "verifying"):
            with self.subTest(phase=phase):
                if phase == "verifying":
                    self.call("integrate")
                    self.report()
                before = self.state()
                blocked = self.cp("--blocker", "Awaiting scope decision", "--blocker", "Waiting for review",
                                  "--reason", "Review both questions together.")
                self.assertEqual(blocked["phase"], phase)
                self.assertTrue(blocked["blocked"])
                resumed = self.call("resume")
                self.assertEqual(resumed["phase"], phase)
                self.assertTrue(resumed["blocked"])
                self.assertEqual(resumed["blockers"], ["Awaiting scope decision", "Waiting for review"])
                self.assertIn("Review both questions together.", self.state()["history"][-1]["reason"])
                self.assert_next_action("Inspect the blockers", checkpoint=blocked)
                replaced = self.cp("--blocker", "Waiting for review")
                self.assertTrue(replaced["blocked"])
                self.assertEqual(self.state()["blockers"], ["Waiting for review"])
                paused = self.state()
                self.assertIn("blockers are outstanding", self.check(expected=2).stderr)
                self.assertIn("--role while the run is blocked", self.dispatch(expected=2).stderr)
                if phase == "verifying":
                    self.assert_completion_refused("Completion requires resolving and clearing outstanding blockers.")
                self.assertEqual(self.state(), paused)
                cleared = self.cp("--clear-blockers")
                self.assertEqual(cleared["phase"], phase)
                self.assertFalse(cleared["blocked"])
                self.assertFalse(self.call("resume")["blocked"])
                self.assertEqual(self.state()["blockers"], [])
                for field in ("assignments", "run_repairs", "checks", "reports", "active_verifier"):
                    self.assertEqual(self.state()[field], before[field], field)
                self.assert_next_action("Dispatch the Builder" if phase == "building" else "Run `complete`",
                                        checkpoint=cleared)
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_start_requires_a_nonempty_assignment(self):
        missing = self.call("start", "--change", "requirements.md", expected=2)
        self.assertIn("--assignment", missing.stderr)
        self.assertFalse(self.runs.exists())
        for brief in ("", " \t\n"):
            with self.subTest(brief=brief):
                self.assignment.write_text(brief)
                refused = self.call(*self.start_args(), expected=2)
                self.assertIn("Assignment must state", refused.stderr)
                self.assertEqual(list(self.runs.glob("*/")), [])

    def test_start_rejects_manual_observation_flags_without_creating_a_run(self):
        for flag, value in (("--session-id", "coordinator"), ("--runtime", "codex"),
                            ("--model", "gpt-6-luna"), ("--effort", "high")):
            with self.subTest(flag=flag):
                refused = self.call(*self.start_args(), flag, value, expected=2)
                self.assertIn("unrecognized arguments: " + flag, refused.stderr)
                self.assertFalse(self.runs.exists())

    def test_start_can_resume_before_builder_dispatch(self):
        with patch.dict(os.environ, {"CODEX_SESSION_ID": "00000000-0000-4000-8000-000000000001"}):
            started = self.create_run()
        assignment = self.assignment.read_bytes()
        self.assignment.unlink()
        state_file = self.directory / "run.json"
        before = state_file.read_bytes()
        initial = Path(started["handoff"]).read_bytes()
        self.assertIn(b"Dispatch the Builder directly", initial)
        self.assertIn(b"Use the Codex host or CLI", initial)
        self.assertIn(b"run `resume`", initial)
        self.assertNotIn(b"integrate", initial)
        resumed = self.call("resume")
        self.assertEqual(resumed["run_id"], started["run_id"])
        self.assertEqual(resumed["phase"], "building")
        self.assertEqual(resumed["handoff"], started["handoff"])
        self.assertFalse(resumed["mismatches"])
        handoff = Path(resumed["handoff"]).read_bytes()
        self.assertEqual(handoff, initial)
        self.assertIn(self.run_id.encode(), handoff)
        self.assertIn(assignment, handoff)
        self.assertEqual(state_file.read_bytes(), before)
        state = self.state()
        self.assertEqual(state["change"], "requirements.md")
        self.assertNotIn("accepted_revision", state)
        self.assertNotIn("binding_files", state)
        saved, = state["assignments"]
        self.assertEqual((saved["id"], saved["attempt"], saved["repairs"], state["run_repairs"]), (1, 1, 0, 0))
        self.assertEqual((self.directory / saved["path"]).read_bytes(), assignment)
        self.assertEqual([entry["event"] for entry in state["history"]], ["start"])
        self.assertEqual(state["next_action"], resumed["next_action"])
        coordinator, = state["sessions"]
        self.assertEqual(coordinator["role"], "coordinator")
        self.assertEqual(coordinator["observed"]["runtime"], "codex")
        self.assertFalse((self.directory / "artifacts").exists())
        selected = self.call("role-settings", "--run", self.run_id, "--role", "builder")
        self.assertEqual(selected["role_settings"], state["role_settings"])
        updated = self.cp()
        self.assertEqual(updated["phase"], "building")
        self.assertEqual(updated["next_action"], resumed["next_action"])
        self.assertTrue(self.check()["eligible"])
        self.assertIn("Completion requires the verifying phase.",
                      self.call("complete", expected=2).stderr)

    def test_start_again_uses_a_distinct_run_id_for_the_same_change(self):
        self.create_run()
        first_id = self.run_id
        self.call("cancel")
        self.create_run()
        self.assertNotEqual(self.run_id, first_id)
        self.assertEqual({path.name for path in self.runs.glob("*/")}, {first_id, self.run_id})
        for run_id, phase in ((first_id, "cancelled"), (self.run_id, "building")):
            with self.subTest(run_id=run_id):
                resumed = self.call("resume", "--run", run_id)
                self.assertEqual(resumed["run_id"], run_id)
                self.assertEqual(resumed["phase"], phase)
                self.assertEqual(json.loads((self.runs / run_id / "run.json").read_bytes())["change"],
                                 "requirements.md")

    def test_factory_exposes_dispatch_under_isolated_python(self):
        for args in ((), ("--project", str(self.root), "dispatch")):
            with self.subTest(args=args):
                result = subprocess.run([sys.executable, "-I", str(SOURCE / "neumann-factory"), *args, "--help"],
                                        cwd=self.root, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage: neumann-factory", result.stdout)
                self.assertIn("dispatch", result.stdout)

    def test_pinned_role_comes_from_source_even_with_same_size_stale_bytecode(self):
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        module = self.framework / "neumann_factory" / "role.py"
        original = module.read_bytes()
        timestamp = module.stat().st_mtime_ns
        # Prime a valid timestamp-based cache for different settings, then restore the pin.
        module.write_bytes(original.replace(b"gpt-6.2-sol", b"gpt-6.2-alt"))
        os.utime(module, ns=(timestamp, timestamp))
        subprocess.run([sys.executable, "-I", "-c",
                        "import py_compile, sys; py_compile.compile(sys.argv[1], doraise=True, "
                        "invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)", str(module)], check=True)
        module.write_bytes(original)
        os.utime(module, ns=(timestamp, timestamp))
        selected = self.call("role-settings", "--role", "coordinator")
        self.assertEqual(selected["role_settings"]["coordinator"]["model"], "gpt-6.2-sol")

    def test_combined_checkpoint_records_dirty_building_progress_atomically(self):
        self.create_run()
        self.check()
        self.cp("--blocker", "Waiting for the Builder")
        before = self.state()
        state = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        previous = state.read_bytes(), handoff.read_bytes()
        (self.root / "code.py").write_text("print('updated')\n")
        commit(self.root)
        (self.root / "AGENTS.md").write_text("Use the updated guide.\n")
        report = self.area / "builder.md"
        report.write_bytes(b"")
        changes = ("--clear-blockers", "--report-kind", "builder",
                   "--report", str(report), "--session-role", "builder", "--session-id", "build-1")
        self.assertIn("Empty report.", self.cp(*changes, expected=2).stderr)
        self.assertEqual((state.read_bytes(), handoff.read_bytes()), previous)

        report.write_text("Updated code.py.")
        self.cp(*changes)
        updated = self.state()
        self.assertEqual(len(updated["history"]), len(before["history"]) + 1)
        self.assertEqual(updated["phase"], "building")
        self.assertIsNone(updated["candidate"])
        self.assertEqual(updated["starting_commit"], before["starting_commit"])
        self.assertEqual(updated["checks"], before["checks"])
        self.assertEqual(updated["inputs"], before["inputs"])
        producer = updated["reports"][-1]["session_index"]
        self.assertEqual(updated["sessions"][producer]["session_id"], "build-1")
        history = updated["history"][-1]["reason"]
        for detail in ("Cleared the outstanding blocker list", "Recorded the builder session build-1",
                       "Recorded the builder report"):
            self.assertIn(detail, history)
        self.assert_next_action("`integrate`")
        observed = self.call("resume")
        self.assertFalse(observed["mismatches"])
        self.assertIsNone(observed["candidate"])
        self.assertEqual(observed["checkout"]["commit"], git(self.root, "rev-parse", "HEAD"))
        self.assertTrue(observed["checkout"]["status"])
        self.assertFalse(self.check()["eligible"])

        commit(self.root)
        integrated = self.call("integrate")
        integrated_state = self.state()
        self.assertEqual(integrated["phase"], "verifying")
        self.assertEqual(integrated_state["phase"], "verifying")
        self.assertEqual(integrated_state["candidate"]["commit"], git(self.root, "rev-parse", "HEAD"))
        self.assertEqual(integrated_state["reports"], updated["reports"])
        self.assertEqual(integrated_state["sessions"], updated["sessions"])
        self.assert_next_action("`check --id unit`", checkpoint=integrated)

    def test_integrate_committed_guides_and_builder_return_in_one_update(self):
        self.create_run()
        self.check()
        before = self.state()
        guide = self.root / "AGENTS.md"
        guide.write_text("Preserve unrelated work and use the new command.\n")
        builder = self.area / "builder.md"
        builder.write_text("Updated the operating instructions.")
        args = ("integrate", "--report", str(builder), "--session-id", "build-1",
                "--runtime", "codex", "--reason", "Reviewed the guide")
        self.assertIn("clean committed candidate", self.call(*args, expected=2).stderr)
        self.assertEqual(self.state(), before)
        commit(self.root)
        head = git(self.root, "rev-parse", "HEAD")
        self.assertIn("Dispatch the Builder directly", self.call("resume")["next_action"])
        paths = sorted(self.directory.rglob("*"))
        self.assertIn("--report-session-id requires --report",
                      self.call("integrate", "--report-session-id", "build-1", expected=2).stderr)
        self.assertEqual(self.state(), before)
        for options, error in (
                (("--report-session-id", "other-build"), "differs from the imported session"),
                (("--report", str(self.area / "missing")), "No such file"),
        ):
            with self.subTest(options=options):
                self.assertIn(error, self.call(*args, *options, expected=2).stderr)
                self.assertEqual(self.state(), before)
                self.assertEqual(sorted(self.directory.rglob("*")), paths)
        integrated = self.call(*args)
        state = self.state()
        self.assertEqual(integrated["phase"], "verifying")
        self.assertEqual(state["candidate"]["commit"], head)
        self.assertEqual(git(self.root, "rev-parse", "HEAD"), head)
        self.assertNotEqual(state["accepted_input_fingerprint"], before["accepted_input_fingerprint"])
        self.assertEqual(state["required_check_ids"], before["required_check_ids"])
        self.assertEqual(len(state["checks"]), 1)
        self.assertFalse(state["checks"][0]["eligible"])
        self.assertIsNone(state["active_verifier"])
        old_guide, = [item for item in before["inputs"] if item["source"] == "AGENTS.md" and item["role"] == "document"]
        new_guide, = [item for item in state["inputs"] if item["source"] == "AGENTS.md" and item["role"] == "document"]
        self.assertEqual((self.directory / old_guide["path"]).read_text(), "Preserve unrelated work.\n")
        self.assertEqual((self.directory / new_guide["path"]).read_bytes(), guide.read_bytes())
        report, = state["reports"]
        self.assertEqual(report["classification"], "agent report; not a tool-captured check")
        self.assertEqual((report["kind"], report["assignment_id"], report["attempt"]), ("builder", 1, 1))
        self.assertEqual(state["sessions"][report["session_index"]]["session_id"], "build-1")
        history = state["history"][-1]
        self.assertEqual(history["event"], "integrate")
        self.assertIn("Reviewed the guide", history["reason"])
        self.assertEqual(len(state["history"]), len(before["history"]) + 1)
        self.assert_next_action("`check --id unit`", checkpoint=integrated)

    def test_integrate_refuses_changed_agreement_configuration_and_evidence(self):
        self.create_run()
        output = self.check()["outputs"][0]
        before = self.state()
        requirements = self.root / "requirements.md"
        original = requirements.read_bytes()
        requirements.write_text("Different acceptance criteria.\n")
        commit(self.root)
        self.assertIn("Accepted agreement", self.call("integrate", expected=2).stderr)
        requirements.write_bytes(original)
        original_config = self.config_path.read_bytes()
        self.config_path.write_bytes(original_config + b"\n")
        commit(self.root)
        self.assertIn("configuration", self.call("integrate", expected=2).stderr)
        self.assertIn("configuration", self.cp("--accepted-revision", "HEAD", expected=2).stderr)
        self.assertEqual(self.state(), before)
        self.config_path.write_bytes(original_config)
        commit(self.root)
        (self.directory / output["path"]).write_text("Altered earlier evidence.\n")
        self.assertIn("Check output altered or missing", self.call("integrate", expected=2).stderr)
        self.assertEqual(self.state(), before)
        (self.directory / output["path"]).write_text("captured\n")
        fresh = self.check()["outputs"][0]
        current = self.directory / fresh["path"]
        data = current.read_bytes()
        current.write_text("Altered evidence.\n")
        before = self.state()
        self.assertIn("Check output altered or missing", self.call("integrate", expected=2).stderr)
        self.assertEqual(self.state(), before)
        current.write_bytes(data)
        self.call("integrate")
        self.assertTrue(self.state()["checks"][-1]["eligible"])

    def test_integrate_requires_guide_changes_in_the_candidate_commit(self):
        guide = self.root / "local-guide.md"
        guide.write_text("Initial guide.\n")
        with (self.root / ".gitignore").open("a") as ignored:
            ignored.write("/local-guide.md\n")
        config = self.config | {"documents": [*self.config["documents"], guide.name]}
        self.config_path.write_text(json.dumps(config))
        commit(self.root)
        self.create_run()
        before = self.state()
        guide.write_text("Updated guide.\n")
        self.assertEqual(git(self.root, "status", "--porcelain"), "")
        refused = self.call("integrate", expected=2)
        self.assertIn("Project document change must be committed", refused.stderr)
        self.assertIn(guide.name, refused.stderr)
        self.assertEqual(self.state(), before)
        git(self.root, "add", "--force", guide.name)
        commit(self.root)
        self.call("integrate")
        self.assertNotEqual(self.state()["accepted_input_fingerprint"], before["accepted_input_fingerprint"])

    def test_integrate_checks_candidate_blobs_even_with_clean_accepted_working_files(self):
        selected = ("requirements.md", "first.md", "last binding.md")
        for name in selected[1:]:
            (self.root / name).write_text(f"Accepted {name}.\n")
        commit(self.root)
        self.create_run("--accepted-revision", "HEAD", changes=selected)
        report = self.area / "builder.md"
        report.write_text("Builder return for review.")
        args = ("integrate", "--report", str(report), "--session-id", "build-1", "--runtime", "codex")
        paths = sorted(self.directory.rglob("*"))
        record = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        saved = record.read_bytes(), handoff.read_bytes()

        def refused(name):
            self.assertEqual(git(self.root, "status", "--porcelain"), "")
            result = self.call(*args, expected=2)
            self.assertIn("Candidate differs from accepted agreement: " + name, result.stderr)
            self.assertEqual((record.read_bytes(), handoff.read_bytes()), saved)
            self.assertEqual(sorted(self.directory.rglob("*")), paths)

        for name in selected:
            path = self.root / name
            original = path.read_bytes()
            with self.subTest(name=name, candidate="missing blob"):
                with (self.root / ".git/info/exclude").open("a") as exclude:
                    exclude.write(f"/{name}\n")
                git(self.root, "rm", "--cached", "--", name)
                commit(self.root)
                refused(name)
                git(self.root, "add", "--force", "--", name)
                commit(self.root)
            with self.subTest(name=name, candidate="different blob"):
                path.write_text("Different committed agreement.\n")
                commit(self.root)
                git(self.root, "update-index", "--assume-unchanged", "--", name)
                path.write_bytes(original)
                refused(name)
                git(self.root, "update-index", "--no-assume-unchanged", "--", name)
                commit(self.root)

        (self.root / "AGENTS.md").write_text("Updated guide for the accepted change.\n")
        commit(self.root)
        self.assertEqual(self.call(*args)["phase"], "verifying")

    def test_integrate_does_not_adopt_candidate_for_failed_or_mismatched_builder(self):
        self.create_run()
        candidate = self.state()["candidate"]
        builder = self.area / "builder.md"
        builder.write_text("Builder claim.")
        (self.root / "code.py").write_text("# new implementation\n")
        commit(self.root)
        args = ("integrate", "--report", str(builder))
        for session_id, options, message in (
                ("failed", ("--launch-failure", "launch denied"), "launch denied"),
                ("mismatch", ("--effort", "low"), "reported a settings mismatch"),
        ):
            with self.subTest(session_id=session_id):
                refused = self.call(*args, "--session-id", session_id, *options, expected=2)
                self.assertIn(message, json.loads(refused.stdout)["session_problem"])
                state = self.state()
                self.assertEqual(state["phase"], "building")
                self.assertEqual(state["candidate"], candidate)
                self.assertEqual(state["reports"], [])
                self.assertEqual(state["sessions"][-1]["session_id"], session_id)
                self.assertIn(message, state["history"][-1]["reason"])
        before = self.state()
        self.assertIn("concrete --session-id", self.call(*args, "--runtime", "codex", expected=2).stderr)
        self.assertEqual(self.state(), before)
        self.call(*args, "--session-id", "retry", "--runtime", "codex")
        state = self.state()
        report, = state["reports"]
        self.assertEqual(state["sessions"][report["session_index"]]["session_id"], "retry")

    def test_native_builder_session_cannot_be_reimported_for_another_attempt_or_assignment(self):
        self.create_run()
        builder = self.area / "builder.md"
        builder.write_text("Builder claim from the original attempt.")
        args = ("integrate", "--report", str(builder))
        native = ("--session-role", "builder")
        original, retry, revised = (f"abcdef00-0000-4000-8000-00000000000{index}" for index in range(3))
        self.cp(*native, "--session-id", original)
        self.call(*args, "--report-session-id", original.upper())
        self.call("repair")
        for prior, fresh in ((original, retry), (retry, revised)):
            before = self.state()
            handoff = (self.directory / "handoff.md").read_bytes()
            self.assertIn("no recorded builder session in this assignment attempt",
                          self.call(*args, "--report-session-id", prior.upper(), expected=2).stderr)
            for command in (args, ("checkpoint", *native)):
                refusal = self.call(*command, "--session-id", prior.upper(), expected=2)
                self.assertIn("outside the current assignment attempt", refusal.stderr)
                self.assertEqual(self.state(), before)
                self.assertEqual((self.directory / "handoff.md").read_bytes(), handoff)
            self.cp(*native)
            builder.write_text(f"Builder claim from {fresh}.")
            self.call(*args, "--session-id", fresh.upper(), "--report-session-id", fresh)
            state = self.state()
            self.assertEqual(state["sessions"][state["reports"][-1]["session_index"]]["session_id"], fresh.upper())
            if prior == original:
                self.assignment.write_text("Materially revised assignment for R1.")
                self.cp("--new-assignment", str(self.assignment))

    def test_builder_uuid_aliases_keep_known_session_problems(self):
        self.create_run()
        builder = self.area / "builder.md"
        builder.write_text("Builder claim.")
        session = "abcdef00-0000-4000-8000-000000000001"
        self.cp("--session-role", "builder", "--session-id", session, "--effort", "low", expected=2)
        options = ("--report", str(builder))
        for command in (("checkpoint", "--report-kind", "builder"), ("integrate",)):
            refused = self.call(*command, *options, "--report-session-id", session.upper(), expected=2)
            self.assertIn("reported a settings mismatch", json.loads(refused.stdout)["session_problem"])
        refused = self.call("integrate", *options, "--session-id", uuid.UUID(session).hex, expected=2)
        self.assertIn("reported a settings mismatch", json.loads(refused.stdout)["session_problem"])
        self.assertEqual(self.state()["sessions"][-1]["session_id"], uuid.UUID(session).hex)
        self.assertEqual(self.state()["phase"], "building")
        self.assertEqual(self.state()["reports"], [])
        self.call("integrate", *options, "--session-id", "abcdef00-0000-4000-8000-000000000002")
        self.assertEqual(self.state()["phase"], "verifying")
        self.assertEqual(len(self.state()["reports"]), 1)

    def test_integrate_validates_finished_builder_capture_and_attempt(self):
        settings = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
        self.create_run(*self.start_settings({"builder": settings}))
        state = self.state()
        assignment, = state["assignments"]
        capture = self.directory / "artifacts/claude-build-1/invocation.json"
        capture.parent.mkdir(parents=True)
        record = {"claude_session_id": "build-1", "finished_at": state["created_at"],
                  "project_id": state["project_id"], "project_root": state["checkout_root"], "run_id": self.run_id,
                  "assignment_id": assignment["id"], "assignment_sha256": assignment["sha256"],
                  "attempt": assignment["attempt"], "worker_role": "builder",
                  "requested": settings, "observed": settings, "exit_status": 0}
        builder = self.area / "builder.md"
        builder.write_text("Builder claim.")
        args = ("integrate", "--report", str(builder), "--session-capture", str(capture.resolve()))
        for override, error in (
                ({"attempt": 0}, "current run, assignment and attempt"),
                ({"finished_at": None}, "must be finished"),
                ({"worker_role": "verifier"}, "requires a builder session"),
        ):
            with self.subTest(override=override):
                capture.write_text(json.dumps(record | override))
                self.assertIn(error, self.call(*args, expected=2).stderr)
                self.assertEqual(self.state(), state)
        capture.write_text(json.dumps(record))
        self.call(*args)
        state = self.state()
        report, = state["reports"]
        provenance = state["sessions"][report["session_index"]]
        self.assertEqual(provenance["capture"]["path"], str(capture.relative_to(self.directory)))
        self.assertEqual(provenance["observed"], settings)

    def test_module_drift_is_visible_before_launch_and_during_a_pinned_run(self):
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        self.start()
        original = self.state()
        modules = {item["source"] for item in original["inputs"]
                   if item["role"] == "framework" and item["source"].startswith("neumann_factory/")}
        self.assertEqual(modules, {str(p.relative_to(SOURCE)) for p in (SOURCE / "neumann_factory").glob("*.py")})

        path = self.framework / "neumann_factory/role.py"
        pinned = path.read_bytes()
        path.write_bytes(pinned + b"\n# local change\n")
        self.assertIn("neumann_factory/role.py", self.call("role-settings", expected=2).stderr)
        self.assertIn("neumann_factory/role.py", self.call("resume", "--run", self.run_id)["mismatches"][0])
        self.assertIn("neumann_factory/role.py", self.cp(expected=2).stderr)
        self.assertIn("neumann_factory/role.py", self.check(expected=2).stderr)
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"]}):
            self.fixture_executable("claude")
            dispatch = self.dispatch(expected=2)
        self.assertIn("neumann_factory/role.py", dispatch.stderr)
        self.assertFalse((self.directory / "artifacts").exists())
        self.assertEqual(self.state(), original)

        path.write_bytes(pinned)
        self.assertFalse(self.call("resume", "--run", self.run_id)["mismatches"])
        self.assertTrue(self.check()["eligible"])

    def test_pinned_factory_inputs_use_exact_blob_bytes_and_require_every_source(self):
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        path = "roles/builder.md"
        definition = self.framework / path
        data = b"Role instructions\r\n01234567 blob 10\nno final newline"
        definition.write_bytes(data)
        commit(self.framework)
        git(self.framework, "config", "--local", VERSION_POLICY_KEY, "latest")
        self.create_run()
        item, = (item for item in self.state()["inputs"] if item["role"] == "framework" and item["source"] == path)
        self.assertEqual((self.directory / item["path"]).read_bytes(), data)
        self.call("cancel")
        definition.unlink()
        commit(self.framework)
        refused = self.call(*self.start_args(), expected=2)
        self.assertIn(path, refused.stderr)
        self.assertEqual(list(self.runs.glob("*/run.json")), [self.directory / "run.json"])

    def test_latest_fresh_selection_and_snapshot_read_committed_main(self):
        target = self.area / "unattached"
        make_repo(target)
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        role = "roles/builder.md"
        main_role = "Builder instructions on local main.\n"
        (self.framework / role).write_text(main_role)
        commit(self.framework)
        main = git(self.framework, "rev-parse", "refs/heads/main")
        git(self.framework, "switch", "-c", "other", self.config["framework_ref"])
        (self.framework / role).write_text("Builder instructions on another branch.\n")
        commit(self.framework)
        head = git(self.framework, "rev-parse", "HEAD")
        (self.framework / role).write_text("Uncommitted instructions.\n")
        path = self.root / ".agent/project.json"
        original = path.read_bytes()
        git(self.framework, "config", "--local", VERSION_POLICY_KEY, "latest")
        for name in (*STANDALONE_ROLES, "designer", "coordinator"):
            with self.subTest(role=name):
                self.assertEqual(self.call("role-settings", "--role", name)["framework_revision"], main)
        for name in STANDALONE_ROLES:
            self.assertEqual(self.call("role-settings", "--role", name, root=target)["framework_revision"], main)
        self.assertFalse((target / ".agent").exists())
        selection = self.call("role-settings", "--role", "coordinator")
        receipt = self.area / "selection.json"
        receipt.write_text(json.dumps(selection))
        self.start("--role-settings", str(receipt))
        state = self.state()
        self.assertEqual(state["framework_revision"], main)
        self.assertEqual(state["role_settings"], selection["role_settings"])
        self.assertEqual(state["config"]["framework_ref"], self.config["framework_ref"])
        snapshots = {entry["source"]: self.directory / entry["path"] for entry in state["inputs"]}
        self.assertEqual(snapshots[role].read_text(), main_role)
        self.assertEqual(snapshots[".agent/project.json"].read_bytes(), original)
        self.assertEqual(path.read_bytes(), original)
        files = sorted([item["role"], item["source"], item["sha256"]] for item in state["inputs"])
        fingerprint = hashlib.sha256(json.dumps({"framework_revision": main, "files": files},
                                               sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(state["accepted_input_fingerprint"], fingerprint)
        git(self.framework, "config", "--local", "--unset", VERSION_POLICY_KEY)
        self.assertEqual(self.call("role-settings")["framework_revision"], self.config["framework_ref"])
        self.assertEqual(self.call("role-settings", root=target)["framework_revision"], head)

    def test_start_refuses_stale_latest_preflight_even_if_new_main_changes_helper(self):
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        git(self.framework, "config", "--local", VERSION_POLICY_KEY, "latest")
        (self.framework / "roles/coordinator.md").write_text("Coordinator instructions at B.\n")
        commit(self.framework)
        receipt = self.area / "selection.json"
        selection = self.call("role-settings", "--role", "coordinator")
        receipt.write_text(json.dumps(selection))
        previous = self.area / "factory-at-b"
        git(self.framework, "worktree", "add", "--detach", previous, selection["framework_revision"])
        with (self.framework / "neumann-factory").open("a") as helper:
            helper.write("\n# New helper at C\n")
        commit(self.framework)
        use_selection = ("--role-settings", str(receipt))
        begin = self.start_args()
        for framework in (self.framework, previous):
            with self.subTest(framework=framework), patch.object(self, "framework", framework):
                result = self.call(*begin, *use_selection, expected=2)
                self.assertIn("Factory revision changed since pre-launch", result.stderr)
                self.assertIn("Resolve again with role-settings --role coordinator", result.stderr)
                self.assertEqual(list(self.runs.glob("*/")), [])
        fresh = self.call("role-settings", "--role", "coordinator")
        self.assertNotEqual(fresh["framework_revision"], selection["framework_revision"])
        receipt.write_text(json.dumps(fresh))
        self.start(*use_selection)
        self.assertEqual(self.state()["framework_revision"], fresh["framework_revision"])

    def test_latest_policy_rejects_ambiguity_missing_main_and_mismatched_helper(self):
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        begin = self.start_args()
        lookups = (("role-settings", "--role", "designer"), begin)

        def refuse_lookups(message):
            for args in lookups:
                self.assertIn(message, self.call(*args, expected=2).stderr)
            self.assertEqual(list(self.runs.glob("*/")), [])

        for value in ("", "pinned", "Latest"):
            with self.subTest(value=value):
                git(self.framework, "config", "--local", VERSION_POLICY_KEY, value)
                refuse_lookups(f"Set exactly one {VERSION_POLICY_KEY}=latest")
        git(self.framework, "config", "--local", VERSION_POLICY_KEY, "latest")
        git(self.framework, "config", "--local", "--add", VERSION_POLICY_KEY, "latest")
        refuse_lookups(f"Set exactly one {VERSION_POLICY_KEY}=latest")
        git(self.framework, "config", "--local", "--unset-all", VERSION_POLICY_KEY)
        git(self.framework, "config", "--local", VERSION_POLICY_KEY, "latest")

        git(self.framework, "switch", "-c", "other")
        git(self.framework, "branch", "-D", "main")
        git(self.framework, "tag", "main")
        git(self.framework, "tag", "refs/heads/main")
        refuse_lookups("requires a local refs/heads/main commit")
        git(self.framework, "branch", "main")
        with (self.framework / "neumann-factory").open("a") as helper:
            helper.write("\n# Uncommitted helper change\n")
        refuse_lookups(f"Helper differs from selected Factory revision {self.config['framework_ref']}")

    def test_version_policy_is_read_only_from_the_installation_git_config(self):
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        (self.framework / "roles/designer.md").write_text("New Designer instructions.\n")
        commit(self.framework)
        # A setting on the target project or in global Git configuration cannot opt in.
        git(self.root, "config", "--local", VERSION_POLICY_KEY, "latest")
        with patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(self.area / "global-config")}):
            git(self.framework, "config", "--global", VERSION_POLICY_KEY, "latest")
            self.assertEqual(self.call("role-settings")["framework_revision"], self.config["framework_ref"])
        self.start()
        git(self.framework, "config", "--local", VERSION_POLICY_KEY, "latest")
        self.assertNotEqual(self.call("role-settings")["framework_revision"], self.config["framework_ref"])
        self.assertEqual(self.call("role-settings", "--run", self.run_id)["framework_revision"],
                         self.config["framework_ref"])
        self.assertFalse(self.call("resume", "--run", self.run_id)["mismatches"])
        self.cp()
        self.assertEqual(self.state()["framework_revision"], self.config["framework_ref"])

    def test_latest_run_survives_new_main_and_retains_project_drift_checks(self):
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        role = "roles/builder.md"
        (self.framework / role).write_text("Builder instructions at B.\n")
        commit(self.framework)
        original = git(self.framework, "rev-parse", "HEAD")
        git(self.framework, "config", "--local", VERSION_POLICY_KEY, "latest")
        self.start()
        saved = self.state()
        self.assertEqual(saved["framework_revision"], original)
        (self.framework / role).write_text("Builder instructions at C.\n")
        with (self.framework / "neumann-factory").open("a") as helper:
            helper.write("\n# Helper at C\n")
        commit(self.framework)
        current = git(self.framework, "rev-parse", "HEAD")
        git(self.framework, "config", "--local", VERSION_POLICY_KEY, "invalid")
        launch = self.call("role-settings", "--run", self.run_id, "--role", "coordinator")
        self.assertEqual(launch["framework_revision"], original)
        self.assertEqual(launch["role_settings"], saved["role_settings"])
        mismatches = self.call("resume", "--run", self.run_id)["mismatches"]
        self.assertIn(f"Helper differs from selected Factory revision {original}", mismatches[0])
        self.assertIn("git worktree add --detach", mismatches[0])
        self.assertIn(original, self.check(expected=2).stderr)
        self.assertIn(original, self.cp(expected=2).stderr)
        self.assertEqual(self.state(), saved)

        previous = self.area / "factory-at-b"
        git(self.framework, "worktree", "add", "--detach", previous, original)
        self.framework = previous
        self.assertFalse(self.call("resume", "--run", self.run_id)["mismatches"])
        self.assertTrue(self.check()["eligible"])
        self.report()
        project = self.root / ".agent/project.json"
        config = json.loads(project.read_bytes())
        config["framework_ref"] = current
        config["roles"] = {"builder": {"runtime": "codex", "effort": "low"}}
        project.write_text(json.dumps(config))
        commit(self.root)
        drift = "Project configuration changed."
        self.assertTrue(any(drift in problem for problem in self.call("resume")["mismatches"]))
        self.assertIn(drift, self.call("complete", expected=2).stderr)
        self.assertIn(drift, self.cp("--accepted-revision", "HEAD", "--clear-blockers", expected=2).stderr)
        git(self.root, "switch", "--detach", saved["candidate"]["commit"])
        self.cp("--clear-blockers")
        state = self.state()
        for field in ("framework_revision", "role_settings", "config", "accepted_input_fingerprint", "inputs"):
            self.assertEqual(state[field], saved[field])
        self.assertTrue(self.check()["eligible"])
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_standalone_overrides_are_independent_of_each_other_and_delivery(self):
        self.role_file({
            "designer": {"runtime": "codex", "model": "gpt-6-luna", "effort": "low"},
            "explorer": {"runtime": "codex", "effort": "xhigh"},
            "architect": {"runtime": "codex", "effort": "low"},
        }, self.user_defaults)
        designer = self.call("role-settings", "--role", "designer")
        for role, other, effort in (("explorer", "architect", "xhigh"), ("architect", "explorer", "low")):
            with self.subTest(role=role):
                lookup = ("role-settings", "--role", role)
                self.assertEqual(self.call(*lookup)["role_settings"][role]["model"], "gpt-6.2-sol")
                self.project_roles({role: {"runtime": "codex", "model": "gpt-6.2-astra"}})
                launch = self.call(*lookup)
                self.assertEqual(launch["role_settings"][role]["effort"], effort)
                peer = self.call("role-settings", "--role", other)
                override = self.role_file({role: {"effort": "medium"}})
                choice = self.call(*lookup, "--overrides", override)
                self.assertEqual(choice["role_settings"][role], {
                    "runtime": "codex", "model": "gpt-6.2-astra", "effort": "medium",
                    "sources": {"runtime": "project", "model": "project", "effort": "caller"},
                })
                self.assertEqual(choice["argv"], ["--model", "gpt-6.2-astra", "-c", 'model_reasoning_effort="medium"'])
                self.assertEqual(self.call("role-settings", "--role", other, "--overrides", override), peer)
                self.assertEqual(self.call("role-settings", "--role", "designer", "--overrides", override), designer)
                switch = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
                override = self.role_file({role: switch})
                self.assertEqual(self.call(*lookup, "--overrides", override)["argv"],
                                 ["--model", "claude-opus-5-5", "--effort", "high"])
                self.assertEqual(self.call(*lookup), launch)
        self.assertEqual(git(self.root, "status", "--porcelain"), "")

    def test_standalone_roles_reject_invalid_settings_before_launch(self):
        for role in STANDALONE_ROLES:
            for entry, message in (
                ({"runtime": "claude-code"}, "requires a concrete model ID"),
                ({"runtime": "claude-code", "model": "claude-opus-5-5"}, "supply an explicit effort"),
                ({"model": "opus"}, "concrete model ID"),
                ({"effort": "default"}, "explicit reasoning effort"),
            ):
                with self.subTest(role=role, entry=entry):
                    override = self.role_file({role: entry})
                    refused = self.call("role-settings", "--role", role, "--overrides", override, expected=2)
                    self.assertIn(role, refused.stderr)
                    self.assertIn(message, refused.stderr)
        for role in STANDALONE_ROLES:
            self.project_roles({role: {"effort": "high"}})
            refused = self.call("role-settings", "--role", role, expected=2)
            self.assertIn(f".{role}.runtime is required", refused.stderr)

    def test_standalone_roles_stay_out_of_preflight_snapshots_dispatch_and_resume(self):
        roles = {"designer", "coordinator", "builder", "verifier", "observer"}
        self.project_roles({role: {"runtime": "codex", "effort": "low"} for role in STANDALONE_ROLES})
        selection = self.call("role-settings", "--role", "coordinator")
        self.assertEqual(set(selection["role_settings"]), roles)
        self.assertEqual(self.call("role-settings")["role_settings"], selection["role_settings"])
        receipt = self.area / "selection.json"
        receipt.write_text(json.dumps(selection))
        self.start("--role-settings", str(receipt))
        state = self.state()
        self.assertEqual(state["role_settings"], selection["role_settings"])
        self.assertEqual({item["source"] for item in state["inputs"] if item["source"].startswith("roles/")},
                         {f"roles/{role}.md" for role in roles})
        for role in STANDALONE_ROLES:
            with self.subTest(role=role):
                self.assertIn("invalid choice", self.cp("--session-role", role, expected=2).stderr)
                self.assertIn("invalid choice", self.dispatch("--role", role, expected=2).stderr)
                self.assertEqual(self.call("role-settings", "--role", role)["role_settings"][role]["effort"], "low")
        self.assertEqual(self.state(), state)
        for saved in (selection["role_settings"], None):
            if saved is None:
                self.legacy_run()
            before = self.state()
            for role in STANDALONE_ROLES:
                refused = self.call("role-settings", "--role", role, "--run", self.run_id, expected=2)
                self.assertIn(f"Open {role.capitalize()} directly", refused.stderr)
            self.assertEqual(self.call("role-settings", "--run", self.run_id)["role_settings"], saved)
            self.assertFalse(self.call("resume", "--run", self.run_id)["mismatches"])
            self.assertEqual(self.state(), before)

    def test_cli_rejects_removed_coordinator_options(self):
        start = self.start_args()
        for args in ((*start, "--coordinator-open"), (*start, "--coordinator-confirmed", "settings.json"),
                     (*start, "--role-overrides", "settings.json"), (*start, "--coordinator-selection", "settings.json"),
                     ("role-settings", "--coordinator-open"), ("role-settings", "--runtime", "codex"),
                     ("role-settings", "--model", "gpt-6-luna"), ("role-settings", "--effort", "medium")):
            with self.subTest(args=args):
                self.assertIn("unrecognized arguments", self.call(*args, expected=2).stderr)
        self.assertFalse((self.root / ".agent/runs").exists())

    def test_start_refuses_malformed_coordinator_settings_and_arguments(self):
        override = self.role_file({"builder": {"effort": "low"}})
        selection = self.call("role-settings", "--role", "coordinator", "--overrides", override)
        roles = selection["role_settings"]
        builder = roles["builder"]
        sources = builder["sources"]

        def with_builder(entry):
            return selection | {"role_settings": roles | {"builder": entry}}

        cases = (
            ("invalid JSON", "{", "Cannot load Coordinator role settings"),
            ("duplicate key", '{"role":"verifier",' + json.dumps(selection)[1:], "Duplicate selection key"),
            ("raw overrides", Path(override).read_text(), "must be the resolved output"),
            ("wrong role", json.dumps(selection | {"role": "builder"}), "must be the resolved output"),
            ("missing role", json.dumps(selection | {"role_settings": {"builder": builder}}), "every delivery role"),
            ("missing source", json.dumps(with_builder(builder | {"sources": {"effort": "caller"}})),
             "invalid field sources for builder"),
            ("invalid source", json.dumps(with_builder(builder | {"sources": sources | {"effort": []}})),
             "invalid field sources for builder"),
            ("invalid caller value", json.dumps(with_builder(builder | {"effort": "unknown"})),
             ".builder.effort must be an explicit reasoning effort"),
            ("changed worker setting", json.dumps(with_builder(builder | {"model": "gpt-6-luna"})),
             "changed since pre-launch"),
            ("changed launch arguments", json.dumps(selection | {"argv": selection["argv"] + ["--extra"]}),
             "changed since pre-launch"),
        )
        receipt = self.area / "selection.json"
        for scenario, content, message in cases:
            with self.subTest(scenario=scenario):
                receipt.write_text(content)
                refused = self.call(*self.start_args(), "--role-settings", str(receipt), expected=2)
                self.assertIn(message, refused.stderr)
                self.assertEqual(list(self.runs.glob("*/")), [])

    def test_start_validates_runtime_switch_using_only_caller_fields(self):
        settings = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
        args = self.start_settings({"builder": settings})
        receipt = Path(args[1])
        selection = json.loads(receipt.read_bytes())
        builder = selection["role_settings"]["builder"]
        sources = builder["sources"]
        for field, message in (("model", "requires a concrete model ID"), ("effort", "supply an explicit effort")):
            with self.subTest(field=field):
                builder["sources"] = sources | {field: "shipped"}
                receipt.write_text(json.dumps(selection))
                refused = self.call(*self.start_args(), *args, expected=2)
                self.assertIn(message, refused.stderr)
                self.assertEqual(list(self.runs.glob("*/")), [])

    def test_start_refuses_changed_sources_even_when_values_and_arguments_match(self):
        selection = self.call("role-settings", "--role", "coordinator")
        receipt = self.area / "selection.json"
        receipt.write_text(json.dumps(selection))
        self.project_roles({"builder": {"runtime": "codex", "effort": "high"}})
        fresh = self.call("role-settings", "--role", "coordinator")
        self.assertEqual(selection["argv"], fresh["argv"])
        self.assertEqual(selection["role_settings"]["builder"] | {
            "sources": {"runtime": "project", "model": "shipped", "effort": "project"},
        }, fresh["role_settings"]["builder"])
        args = ("--role-settings", str(receipt))
        refused = self.call(*self.start_args(), *args, expected=2)
        self.assertIn("changed since pre-launch", refused.stderr)
        self.assertEqual(list(self.runs.glob("*/")), [])
        receipt.write_text(json.dumps(fresh))
        self.create_run(*args)
        self.assertEqual(self.state()["role_settings"], fresh["role_settings"])

    def test_start_records_only_unambiguous_native_identity(self):
        root_session = "00000000-0000-4000-8000-000000000001"
        thread = "00000000-0000-4000-8000-000000000002"
        claude_session = "00000000-0000-4000-8000-000000000003"
        scenarios = (
            ({"CODEX_SESSION_ID": root_session}, ("codex", root_session, "unknown")),
            ({"CODEX_THREAD_ID": thread}, ("codex", "unknown", thread)),
            ({"CLAUDE_CODE_SESSION_ID": claude_session}, ("claude-code", claude_session, "unknown")),
            ({"CODEX_SESSION_ID": root_session, "CODEX_THREAD_ID": "../not-id"},
             ("codex", root_session, "unknown")),
            ({"CODEX_SESSION_ID": "unknown", "CODEX_THREAD_ID": " ", "CLAUDE_CODE_SESSION_ID": "invalid"},
             ("unknown", "unknown", "unknown")),
            ({"CODEX_SESSION_ID": root_session, "CLAUDE_CODE_SESSION_ID": claude_session},
             ("unknown", "unknown", "unknown")),
            ({"CODEX_THREAD_ID": thread, "CLAUDE_CODE_SESSION_ID": claude_session},
             ("unknown", "unknown", "unknown")),
        )
        for env, expected in scenarios:
            with self.subTest(env=env), patch.dict(os.environ, env):
                self.create_run()
                initial, = self.state()["sessions"]
                self.assertEqual((initial["observed"]["runtime"], initial["session_id"], initial["thread_id"]),
                                 expected)
                self.assertEqual((initial["observed"]["model"], initial["observed"]["effort"]),
                                 ("unknown", "unknown"))
                self.call("cancel")

    def test_coordinator_threads_share_a_root_session_with_independent_failures(self):
        root_session = "00000000-0000-4000-8000-000000000001"
        first = "00000000-0000-4000-8000-000000000002"
        second = "00000000-0000-4000-8000-000000000003"
        checkpoint = ("--session-role", "coordinator", "--session-id", root_session, "--runtime", "codex")
        with patch.dict(os.environ, {"CODEX_SESSION_ID": root_session, "CODEX_THREAD_ID": first}):
            self.start()
            original, = self.state()["sessions"]
            self.assertEqual((original["session_id"], original["thread_id"]), (root_session, first))
            self.cp(*checkpoint, "--launch-failure", "first thread unavailable", expected=2)
            self.cp(*checkpoint, expected=2)
            self.assertIn("first thread unavailable", self.check(expected=2).stderr)
            with patch.dict(os.environ, {"CODEX_THREAD_ID": second}):
                self.cp(*checkpoint)
                resumed = self.state()["sessions"][-1]
                self.assertEqual((resumed["session_id"], resumed["thread_id"]), (root_session, second))
                self.check()
                self.call("cancel")
                self.create_run()
                separate, = self.state()["sessions"]
                self.assertEqual((separate["session_id"], separate["thread_id"]), (root_session, second))

    def test_delayed_coordinator_commands_require_explicit_takeover(self):
        first, second, root = [str(uuid.uuid4()) for _ in range(3)]
        for identity in ("CODEX_THREAD_ID", "CODEX_SESSION_ID", "CLAUDE_CODE_SESSION_ID"):
            with self.subTest(identity=identity):
                common = {"CODEX_SESSION_ID": root} if identity == "CODEX_THREAD_ID" else {}
                with patch.dict(os.environ, common | {identity: first}):
                    self.start()
                    self.call("cancel")
                with patch.dict(os.environ, common | {identity: second}):
                    self.start()
                state_file = self.directory / "run.json"
                before = state_file.read_bytes()
                with patch.dict(os.environ, common | {identity: first}):
                    for command in (("dispatch",), ("checkpoint", "--reason", "Delayed"),
                                    ("cancel", "--reason", "Delayed cancellation"),
                                    ("integrate",), ("repair",),
                                    ("check", "--id", "unit"), ("complete",)):
                        refused = self.call(*command, expected=2)
                        self.assertIn("different Coordinator", refused.stderr)
                        self.assertIn("checkpoint --session-role coordinator", refused.stderr)
                    self.assertEqual(state_file.read_bytes(), before)
                    self.assertFalse((self.directory / "artifacts").exists())
                    resumed = self.call("resume")
                    self.assertEqual(resumed["run_id"], self.run_id)
                    self.assertIn("checkpoint --session-role coordinator", resumed["next_action"])
                    self.assertEqual(state_file.read_bytes(), before)
                    self.cp("--session-role", "coordinator")
                    session = self.state()["sessions"][-1]
                    field = "thread_id" if identity == "CODEX_THREAD_ID" else "session_id"
                    self.assertEqual(session[field], first)
                    self.check()
                with patch.dict(os.environ, common | {identity: second}):
                    self.assertIn("different Coordinator", self.check(expected=2).stderr)
                self.call("cancel")

    def test_returning_coordinator_can_take_over_to_repair_a_changed_checkout(self):
        with patch.dict(os.environ, {"CODEX_THREAD_ID": str(uuid.uuid4())}):
            self.start()
            self.check()
            self.report()
        before = self.state()
        (self.root / "code.py").write_text("# uncommitted repair\n")
        with patch.dict(os.environ, {"CODEX_THREAD_ID": str(uuid.uuid4())}):
            resumed = self.call("resume")
            self.assertIn("checkpoint --session-role coordinator", resumed["next_action"])
            self.assertTrue(resumed["mismatches"])
            self.assertIn("different Coordinator", self.call("repair", expected=2).stderr)
            self.cp("--session-role", "coordinator")
            for key in ("phase", "candidate", "run_repairs", "checks", "active_verifier"):
                self.assertEqual(self.state()[key], before[key])
            self.assertIn("Pinned candidate", self.check(expected=2).stderr)
            self.call("repair")
            self.assertIsNone(self.state()["candidate"])
            self.assertIsNone(self.state()["active_verifier"])
            self.assertEqual(self.state()["run_repairs"], 1)

    def test_deleted_configured_guide_allows_repair_and_new_assignment_then_reintegration(self):
        guide = self.root / "readme.md"
        guide.write_text("Project guide.\n")
        self.config_path.write_text(json.dumps(self.config | {"documents": ["requirements.md", guide.name]}))
        commit(self.root)
        self.start()
        assignment = self.area / "replacement.md"
        assignment.write_text("Recover the project guide before verification.")
        for recovery in (("repair",), ("checkpoint", "--new-assignment", str(assignment))):
            with self.subTest(recovery=recovery[0]):
                self.check()
                self.report()
                pinned = self.state()
                guide.unlink()
                resumed = self.call("resume")
                missing = "Missing configured project guide: readme.md"
                self.assertIn(missing, resumed["mismatches"])
                self.assertIn("`repair`", resumed["next_action"])
                self.assertIn("`checkpoint --new-assignment FILE`", resumed["next_action"])
                self.assertIn(missing, self.check(expected=2).stderr)
                agreement = self.root / "requirements.md"
                accepted = agreement.read_bytes()
                agreement.write_text("Unapproved agreement change.\n")
                self.assertIn("Accepted agreement changed", self.call(*recovery, expected=2).stderr)
                agreement.write_bytes(accepted)
                self.assertEqual(self.state(), pinned)

                recovered = self.call(*recovery)
                building = self.state()
                self.assertEqual(building["phase"], "building")
                self.assertIsNone(building["candidate"])
                self.assertIsNone(building["active_verifier"])
                self.assertFalse(building["checks"][-1]["eligible"])
                self.assertEqual(building["inputs"], pinned["inputs"])
                self.assert_next_action("Restore regular files at the configured project guide paths",
                                        checkpoint=recovered)

                commit(self.root)
                self.assertIn(missing, self.call("integrate", expected=2).stderr)
                self.assertEqual(self.state(), building)
                guide.mkdir()
                self.assertIn("Expected a regular project guide: readme.md", self.call("integrate", expected=2).stderr)
                self.assertEqual(self.state(), building)
                guide.rmdir()
                guide.write_text(f"Restored after {recovery[0]}.\n")
                commit(self.root)
                integrated = self.call("integrate")
                self.assertEqual(integrated["phase"], "verifying")
                self.assertEqual(self.state()["candidate"]["commit"], git(self.root, "rev-parse", "HEAD"))
                self.assert_next_action("`check --id unit`", checkpoint=integrated)

    def test_unavailable_guide_allows_bounded_recovery_with_protected_inputs_intact(self):
        guide = self.root / "guide.md"
        guide.write_text("Ordinary guide.\n")
        self.config_path.write_text(json.dumps(self.config | {"documents": ["requirements.md", guide.name]}))
        commit(self.root)
        self.start()
        assignment = self.area / "replacement.md"
        assignment.write_text("Restore the project guide within R1.")

        for replacement, recovery in (
            ("directory", ("repair",)),
            ("symlink", ("checkpoint", "--new-assignment", str(assignment))),
        ):
            with self.subTest(replacement=replacement):
                self.check()
                self.report()
                pinned = self.state()
                guide.unlink()
                if replacement == "directory":
                    guide.mkdir()
                else:
                    guide.symlink_to(self.assignment)
                problem = "Unavailable configured project guide: guide.md"
                resumed = self.call("resume")
                self.assertTrue(any(message.startswith(problem) for message in resumed["mismatches"]))
                self.assertIn("`repair`", resumed["next_action"])
                self.assertIn("`checkpoint --new-assignment FILE`", resumed["next_action"])
                self.assertIn(problem, self.check(expected=2).stderr)

                evidence = self.directory / pinned["checks"][-1]["outputs"][0]["path"]
                original = evidence.read_bytes()
                evidence.write_bytes(b"altered")
                self.assertIn("Check output altered", self.call(*recovery, expected=2).stderr)
                evidence.write_bytes(original)
                saved_assignment = self.directory / pinned["assignments"][-1]["path"]
                original = saved_assignment.read_bytes()
                saved_assignment.write_bytes(b"altered")
                self.assertIn("Snapshot/assignment altered", self.call(*recovery, expected=2).stderr)
                saved_assignment.write_bytes(original)
                self.assertEqual(self.state(), pinned)

                self.call(*recovery)
                recovered = self.state()
                self.assertEqual(recovered["phase"], "building")
                self.assertIsNone(recovered["candidate"])
                self.assertIsNone(recovered["active_verifier"])
                self.assertFalse(recovered["checks"][-1]["eligible"])
                self.assertEqual(recovered["inputs"], pinned["inputs"])
                commit(self.root)
                self.assertIn(problem, self.call("integrate", expected=2).stderr)
                self.assertEqual(self.state(), recovered)
                if replacement == "directory":
                    guide.rmdir()
                else:
                    guide.unlink()
                guide.write_text(f"Restored after {replacement}.\n")
                commit(self.root)
                self.call("integrate")

    def test_interactive_coordinator_can_start_and_resume_with_unknown_settings(self):
        defaults = self.call("role-settings")["role_settings"]
        self.start()
        self.assertEqual(self.state()["role_settings"], defaults)
        self.assertFalse(self.call("resume", "--run", self.run_id)["mismatches"])
        self.cp("--session-role", "coordinator", "--session-id", "resumed")
        initial, resumed = self.state()["sessions"]
        self.assertEqual((initial["session_id"], resumed["session_id"]), ("unknown", "resumed"))
        for session in (initial, resumed):
            self.assertEqual(session["role"], "coordinator")
            self.assertEqual(session["observed"], dict.fromkeys(("runtime", "model", "effort"), "unknown"))
            self.assertFalse(session["mismatches"])
        self.check()
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_interactive_coordinator_differences_do_not_change_choices_or_block_delivery(self):
        override = self.role_file({"builder": {"effort": "low"}})
        selection = self.call("role-settings", "--role", "coordinator", "--overrides", override)
        receipt = self.area / "selection.json"
        receipt.write_text(json.dumps(selection))
        Path(override).unlink()
        session_id = "00000000-0000-4000-8000-000000000010"
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": session_id}):
            self.start("--role-settings", str(receipt))
        initial, = self.state()["sessions"]
        self.assertEqual(initial["session_id"], session_id)
        self.assertEqual(initial["requested"], {"runtime": "codex", "model": "gpt-6.2-sol", "effort": "high"})
        self.assertEqual(initial["observed"], {"runtime": "claude-code", "model": "unknown", "effort": "unknown"})
        self.assertEqual(initial["mismatches"], ["runtime: requested codex, observed claude-code"])
        self.assertNotIn("user_confirmed", initial)
        self.assertFalse(self.call("resume", "--run", self.run_id)["mismatches"])
        self.cp("--session-role", "coordinator", "--session-id", "returning", "--runtime", "claude-code",
                "--model", "claude-sonnet-5", "--effort", "medium")
        current = self.state()["sessions"][-1]
        self.assertEqual(current["requested"], initial["requested"])
        self.assertEqual(current["observed"], {
            "runtime": "claude-code", "model": "claude-sonnet-5", "effort": "medium",
        })
        self.assertEqual(self.call("role-settings", "--run", self.run_id, "--role", "coordinator"), selection)
        self.check()
        self.report(session_args=("--session-role", "verifier", "--session-id", "verified"))
        self.assertEqual(self.call("complete")["phase"], "complete")
        self.assertEqual(self.state()["role_settings"], selection["role_settings"])

    def test_coordinator_launch_failure_still_blocks_progress(self):
        self.start()
        self.check()
        self.report()
        failure = self.cp("--session-role", "coordinator", "--session-id", "refused", "--effort", "low",
                          "--launch-failure", "saved model unavailable", expected=2)
        self.assertIn("saved model unavailable", json.loads(failure.stdout)["session_problem"])
        self.assertIn("saved model unavailable", self.cp(expected=2).stderr)
        self.assertIn("saved model unavailable", self.check(expected=2).stderr)
        self.assertIn("saved model unavailable", self.call("complete", expected=2).stderr)
        self.cp("--session-role", "coordinator", "--session-id", "retry", "--clear-blockers")
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_dispatched_coordinator_capture_still_requires_saved_settings(self):
        settings = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
        self.start(*self.start_settings({"coordinator": settings}))
        self.fixture_executable("claude")
        env = dict(os.environ, PATH=str(self.area) + os.pathsep + os.environ["PATH"],
                   FACTORY_FIXTURE_EXIT="0", FACTORY_OBSERVED_EFFORT="low")
        launch = self.dispatch("--role", "coordinator", env=env, expected=2)
        capture = Path(json.loads(launch.stdout)["capture_directory"]) / "invocation.json"
        blocked = self.cp("--session-capture", str(capture), expected=2)
        self.assertIn("effort: requested high, observed low", json.loads(blocked.stdout)["session_problem"])
        self.assertIn("settings mismatch", self.check(expected=2).stderr)

    def test_fresh_coordinator_prelaunch_agreement_and_saved_repair_choices(self):
        override = self.role_file({"coordinator": {"effort": "medium"}, "builder": {"model": "gpt-6-luna"}})
        receipt = self.area / "prelaunch.json"
        receipt.write_text(json.dumps(self.call("role-settings", "--role", "coordinator", "--overrides", override)))
        begin = self.start_args()
        self.project_roles({"coordinator": {"runtime": "codex", "model": "gpt-6.2-astra"}})
        args = ("--role-settings", str(receipt))
        self.assertIn("changed since pre-launch", self.call(*begin, *args, expected=2).stderr)
        self.assertEqual(list(self.runs.glob("*/")), [])
        receipt.write_text(json.dumps(self.call("role-settings", "--role", "coordinator", "--overrides", override)))
        with patch.dict(os.environ, {"CODEX_THREAD_ID": "00000000-0000-4000-8000-000000000010"}):
            self.create_run(*args)
        saved = self.state()["role_settings"]
        self.assertEqual(saved, json.loads(receipt.read_bytes())["role_settings"])
        self.assertEqual(self.state()["sessions"][0]["observed"], {
            "runtime": "codex", "model": "unknown", "effort": "unknown",
        })
        self.project_roles({"coordinator": {"runtime": "codex", "model": "gpt-6.2-sol"},
                            "builder": {"runtime": "codex", "model": "gpt-6.2-astra"}})
        self.assertFalse(self.call("resume", "--run", self.run_id)["mismatches"])
        self.cp()
        self.user_defaults.parent.mkdir(parents=True)
        self.role_file({"builder": {"runtime": "codex", "model": "gpt-6.2-astra"}}, self.user_defaults)
        self.assertFalse(self.call("resume")["mismatches"])
        self.call("integrate")
        self.call("repair")
        self.assertEqual(self.call("role-settings", "--run", self.run_id, "--role", "builder")["argv"],
                         ["--model", "gpt-6-luna", "-c", 'model_reasoning_effort="high"'])
        self.assertEqual(self.call("role-settings", "--run", self.run_id)["role_settings"], saved)
        self.cp("--session-role", "builder", "--session-id", "repair-rejected",
                "--launch-failure", "native launcher denied the saved model", expected=2)
        self.call("cancel", "--reason", "Builder exit confirmed")
        cancelled = self.state()
        reason = f"Replace {self.run_id} after its Builder model was rejected and use the current defaults."
        self.assignment.write_text(reason + "\n" + self.assignment.read_text())
        started = self.call(*begin)
        directory = self.runs / started["run_id"]
        replacement = json.loads((directory / "run.json").read_bytes())
        assignment, = replacement["assignments"]
        self.assertIn(reason, (directory / assignment["path"]).read_text())
        self.assertIn(reason, Path(started["handoff"]).read_text())
        self.assertEqual(replacement["history"][0]["reason"], "Bounded assignment accepted from requirements.md")
        self.assertEqual(replacement["run_repairs"], 0)
        self.assertEqual(replacement["role_settings"]["builder"]["model"], "gpt-6.2-astra")
        self.assertEqual(self.state(), cancelled)
        self.assertEqual(self.state()["run_repairs"], 1)
        self.assertEqual(self.state()["role_settings"], saved)

    def test_project_defaults_preserve_run_inputs_and_saved_builder_dispatch(self):
        builder = {"runtime": "claude-code", "model": "claude-sonnet-5", "effort": "medium"}
        self.project_roles({"builder": builder})
        self.start()
        initial = self.state()
        initial_config = self.config_path.read_bytes()
        self.config_path.write_bytes(initial_config + b"\n")
        self.assertTrue(any("configuration changed" in message for message in self.call("resume")["mismatches"]))
        self.assertIn("configuration changed", self.call("repair", expected=2).stderr)
        self.config_path.write_bytes(initial_config)

        updated = {"builder": {"runtime": "codex", "model": "gpt-6.2-astra"}}
        self.project_roles(updated)
        candidate_drift = "Pinned candidate HEAD or working-tree contents changed."
        self.assertEqual(self.call("resume")["mismatches"], [candidate_drift])
        self.assertIn(candidate_drift, self.check(expected=2).stderr)
        self.assertIn(candidate_drift, self.dispatch("--role", "builder", expected=2).stderr)

        valid_config = self.config_path.read_bytes()
        changed = json.loads(valid_config)
        changed["checks"][0]["timeout_seconds"] = 1
        changed["project_id"] = "other-project"
        self.config_path.write_text(json.dumps(changed))
        refused = self.call("repair", expected=2)
        self.assertIn("Project identity changed", refused.stderr)
        self.assertIn("Required checks differ", refused.stderr)
        self.config_path.write_text(json.dumps(json.loads(valid_config) | {"unrelated": True}))
        self.assertIn("configuration changed", self.call("repair", expected=2).stderr)
        self.config_path.write_text(json.dumps(json.loads(valid_config) | {"roles": {"builder": {"model": "x"}}}))
        self.assertIn(".roles.builder.runtime is required", self.call("repair", expected=2).stderr)
        self.config_path.write_bytes(valid_config)

        self.call("repair")
        (self.root / "code.py").write_text("print('dirty development')\n")
        self.fixture_executable("claude")
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"], "FACTORY_FIXTURE_EXIT": "0"}
        with patch.dict(os.environ, env):
            launch = self.call("dispatch", "--role", "builder")
        self.assertEqual(launch["requested"], builder)
        self.assertFalse(self.check()["eligible"])
        self.assertIn("clean committed candidate", self.call("integrate", expected=2).stderr)
        commit(self.root)
        development = self.check()
        self.assertTrue(development["eligible"])
        self.call("integrate")
        integrated = self.state()
        for field in ("config", "inputs", "accepted_input_fingerprint", "role_settings"):
            self.assertEqual(integrated[field], initial[field])
        self.assertTrue(integrated["checks"][-1]["eligible"])
        self.assertFalse(self.call("resume")["mismatches"])
        with patch.dict(os.environ, env):
            launch = self.call("dispatch", "--role", "verifier")
        capture = Path(launch["capture_directory"]) / "invocation.json"
        self.report(session_args=("--session-capture", str(capture)))
        self.assertEqual(self.call("complete")["phase"], "complete")
        self.create_run()
        self.assertEqual(self.state()["role_settings"]["builder"]["model"], "gpt-6.2-astra")

    def test_dispatch_from_subdirectory_uses_relative_brief_and_dispatches_at_project_root(self):
        self.start()
        nested = self.directory / "src"
        nested.mkdir()
        brief = nested / "review.md"
        brief.write_text("Review R1 against the accepted change.\n")
        self.fixture_executable("claude")
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "FACTORY_FIXTURE_EXIT": "0"}):
            record = self.invoke("dispatch", "--brief", brief.name, cwd=nested)
        capture = Path(record["capture_directory"])
        self.assertEqual(capture.parent, self.directory.resolve() / "artifacts")
        self.assertEqual(record["project_root"], str(self.root.resolve()))
        self.assertTrue((capture / record["prompt"]).read_bytes().endswith(brief.read_bytes()))
        dispatch = json.loads((capture / record["events"]).read_text().splitlines()[0])
        self.assertEqual(dispatch["launcher_cwd"], str(nested.resolve()))

    def test_dispatch_uses_saved_settings_without_changing_run_state(self):
        settings = {"runtime": "claude-code", "model": "claude-sonnet-5", "effort": "medium"}
        self.start(*self.start_settings({"verifier": settings}))
        before = (self.directory / "run.json").read_bytes()
        self.fixture_executable("claude")
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"], "FACTORY_FIXTURE_EXIT": "0",
               "FACTORY_EXPECTED_MODEL": settings["model"], "FACTORY_EXPECTED_EFFORT": settings["effort"]}
        with patch.dict(os.environ, env):
            record = json.loads(self.dispatch(expected=0).stdout)
        self.assertEqual(record["worker_role"], "verifier")
        self.assertEqual(record["requested"], settings)
        self.assertEqual((self.directory / "run.json").read_bytes(), before)

    def test_review_dispatch_captures_git_changes_without_diff_helpers(self):
        observer = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
        self.create_run(*self.start_settings({"observer": observer}))
        base = git(self.root, "rev-parse", "HEAD")
        (self.root / ".gitattributes").write_text("code.py diff=fixture\n")
        source = self.root / "code.py"
        source.write_text("print('committed')\n")
        commit(self.root)
        head = git(self.root, "rev-parse", "HEAD")
        source.write_text("print('staged')\n")
        git(self.root, "add", "code.py")
        source.write_text("print('working tree')\n")
        ignored = self.directory / "local-evidence.txt"
        ignored.write_text("Ignored evidence remains directly readable.\n")
        helper = self.area / "fixture-diff"
        helper.write_text("#!/bin/sh\ntouch " + str(self.area / "diff-called") + "\nexit 77\n")
        helper.chmod(0o700)
        git(self.root, "config", "diff.external", str(helper))
        git(self.root, "config", "diff.fixture.textconv", str(helper))
        before = (self.directory / "run.json").read_bytes()
        self.fixture_executable("claude")
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "FACTORY_FIXTURE_EXIT": "0"}):
            record = self.call("dispatch", "--role", "observer")
        diff = (Path(record["capture_directory"]) / "review.diff").read_text()
        committed, working_tree = diff.split("Tracked working-tree changes relative to dispatch HEAD")
        self.assertIn(f"from run start {base} to dispatch HEAD {head}", committed)
        self.assertIn("+print('committed')", committed)
        self.assertIn("-print('committed')", working_tree)
        self.assertIn("+print('working tree')", working_tree)
        self.assertNotIn(ignored.read_text(), diff)
        self.assertFalse((self.area / "diff-called").exists())
        self.assertEqual((self.directory / "run.json").read_bytes(), before)
        source.write_text("print('committed')\n")
        git(self.root, "add", "code.py")
        self.call("integrate")
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"], "FACTORY_FIXTURE_EXIT": "0"}
        with patch.dict(os.environ, env):
            record = self.call("dispatch", "--role", "observer")
            verifier = self.call("dispatch")
        capture = Path(record["capture_directory"])
        diff = (capture / "review.diff").read_text()
        self.assertIn(f"from run start {base} to pinned candidate {head}", diff)
        self.assertIn("+print('committed')", diff)
        self.assertNotIn("Tracked working-tree changes", diff)
        self.assertIn(f"Pinned candidate: {head}\n", (capture / "prompt.md").read_text())
        self.assertFalse((self.area / "diff-called").exists())

        run_record = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        saved = run_record.read_bytes(), handoff.read_bytes()
        captures = sorted(capture.parent.iterdir())
        marker = self.area / "claude-called"
        (self.area / "claude").write_text(
            f"#!{sys.executable}\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\n")
        diagnostic = "Pinned candidate HEAD or working-tree contents changed."
        source.write_text("print('drift after integration')\n")
        with patch.dict(os.environ, env):
            self.assertIn(diagnostic, self.dispatch(expected=2).stderr)
            commit(self.root)
            self.assertEqual(git(self.root, "status", "--porcelain"), "")
            self.assertIn(diagnostic, self.dispatch(expected=2).stderr)
            self.assertIn(diagnostic, self.dispatch("--role", "verifier", expected=2).stderr)
        self.assertFalse(marker.exists())
        self.assertEqual(sorted(capture.parent.iterdir()), captures)
        invocation = Path(verifier["capture_directory"]) / "invocation.json"
        drifted_head = git(self.root, "rev-parse", "HEAD")
        self.assertIn(diagnostic, self.report(
            session_args=("--session-capture", str(invocation)), candidate_commit=drifted_head, expected=2).stderr)
        self.assertEqual((run_record.read_bytes(), handoff.read_bytes()), saved)
        self.assert_completion_refused(diagnostic)

        self.assertEqual(self.call("repair")["phase"], "building")
        self.assertIsNone(self.state()["candidate"])
        self.assertIsNone(self.state()["active_verifier"])
        self.cp("--clear-blockers")
        self.assertIn("during the verifying phase",
                      self.cp("--report-kind", "verifier", "--report", str(self.area / "report.json"),
                              expected=2).stderr)
        self.assert_completion_refused("Completion requires the verifying phase.")
        self.assertEqual(self.call("integrate")["phase"], "verifying")
        self.assertEqual(self.state()["candidate"]["commit"], drifted_head)

    def test_review_dispatch_revalidates_after_subscription_preflight(self):
        self.start()
        executable = self.fixture_executable("claude")
        shebang, fixture = executable.read_text().split("\n", 1)
        source = self.root / "code.py"
        original = source.read_bytes()
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"], "FACTORY_FIXTURE_EXIT": "0"}
        change_run = [sys.executable, str(self.framework / "neumann-factory"), "checkpoint",
                      "--blocker", "Changed during preflight"]
        move_head = ["git", "commit", "--allow-empty", "-qm", "moved during preflight"]
        candidate_drift = "Pinned candidate HEAD or working-tree contents changed."
        actions = (
            ("run state", f"subprocess.run({change_run!r}, check=True, stdout=subprocess.PIPE)",
             "Active run changed during review dispatch"),
            ("tracked contents", "Path('code.py').write_text('# edited during preflight\\n')", candidate_drift),
            ("HEAD", f"subprocess.run({move_head!r}, check=True)", candidate_drift),
        )
        for index, (drift, action, message) in enumerate(actions):
            with self.subTest(drift=drift):
                preflight = self.area / f"preflight-{index}"
                worker = self.area / f"worker-{index}"
                executable.write_text(shebang + "\n" + dedent(f"""\
                    from pathlib import Path
                    import subprocess
                    import sys
                    if sys.argv[1:3] == ['auth', 'status']:
                        Path({str(preflight)!r}).touch()
                        {action}
                    else:
                        Path({str(worker)!r}).touch()
                    """) + fixture)
                before = self.state()
                with patch.dict(os.environ, env):
                    refused = self.dispatch(expected=2)
                self.assertIn(message, refused.stderr)
                self.assertTrue(preflight.is_file())
                self.assertFalse(worker.exists())
                self.assertFalse((self.directory / "artifacts").exists())
                if drift == "run state":
                    self.assertEqual(self.state()["blockers"], ["Changed during preflight"])
                    self.assertEqual(self.state()["candidate"], before["candidate"])
                    self.cp("--clear-blockers")
                else:
                    self.assertEqual(self.state(), before)
                source.write_bytes(original)

    def test_review_dispatch_refuses_last_minute_checkout_drift_after_tracing(self):
        self.start()
        before = self.state()
        self.fixture_executable("claude")
        plugin = self.fixture_executable("record_trace")
        with plugin.open("a") as hook:
            hook.write('\nif event["event"] == "worker_dispatched":\n    Path("code.py").write_text("changed")\n')
        git(self.root, "config", "--local", "neumannFactory.tracingPlugin", str(plugin))
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "TRACE_FIXTURE_PROJECT": str(self.root), "FACTORY_FIXTURE_EXIT": "0"}):
            refused = self.dispatch(expected=2)
        self.assertIn("Pinned candidate HEAD or working-tree contents changed.", refused.stderr)
        manifest, = self.directory.glob("artifacts/claude-*/invocation.json")
        invocation = json.loads(manifest.read_bytes())
        self.assertIsNone(invocation["exit_status"])
        self.assertIn("Pinned candidate", invocation["launch_error"])
        self.assertIsNotNone(invocation["finished_at"])
        self.assertEqual(self.state(), before)

    def test_review_dispatch_preserves_drift_detected_on_worker_return(self):
        self.start()
        self.check()
        executable = self.fixture_executable("claude")
        shebang, fixture = executable.read_text().split("\n", 1)
        source = self.root / "code.py"
        original = source.read_bytes()
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"], "FACTORY_FIXTURE_EXIT": "0"}
        change_run = [sys.executable, str(self.framework / "neumann-factory"), "checkpoint",
                      "--reason", "Progress during worker execution"]
        for action, message in (
            ("Path('code.py').write_text('dirty on return')", "Pinned candidate"),
            (f"subprocess.run({change_run!r}, check=True, capture_output=True)",
             "Active run changed during review dispatch"),
        ):
            with self.subTest(message=message):
                executable.write_text(shebang + "\n" + dedent(f"""\
                    from pathlib import Path
                    import subprocess
                    import sys
                    if sys.argv[1] == '-p':
                        {action}
                    """) + fixture)
                with patch.dict(os.environ, env):
                    refused = self.dispatch(expected=2)
                self.assertIn("Review became invalid after the worker returned", refused.stderr)
                source.write_bytes(original)
                self.assertFalse(self.call("resume")["mismatches"])
                result = json.loads(refused.stdout)
                capture = Path(result["capture_directory"]) / "invocation.json"
                record = json.loads(capture.read_bytes())
                self.assertEqual(record["exit_status"], 0)
                self.assertIn(message, record["review_problem"])
                events = (capture.parent / record["events"]).read_text().splitlines()
                self.assertIn(message, json.loads(events[-1])["review_problem"])
                recorded = self.report(expected=2, session_args=("--session-capture", str(capture)))
                self.assertIn(message, json.loads(recorded.stdout)["session_problem"])
                self.assertIn(message, self.state()["sessions"][-1]["review_problem"])
                self.assertIsNone(self.state()["active_verifier"])

    def test_building_verifier_captures_cannot_approve_reused_development_evidence(self):
        self.create_run()
        check = self.check()
        self.assertTrue(check["eligible"])
        self.fixture_executable("claude")
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"], "FACTORY_FIXTURE_EXIT": "0"}
        with patch.dict(os.environ, env):
            launches = [self.call("dispatch", "--role", "verifier") for _ in range(3)]
        captures = [str(Path(launch["capture_directory"]) / "invocation.json") for launch in launches]
        self.cp("--session-capture", captures[0])
        self.cp("--session-role", "verifier", "--session-id", "native-during-building")
        self.call("integrate")
        self.assertEqual(self.state()["checks"][-1]["id"], check["id"])
        self.assertTrue(self.state()["checks"][-1]["eligible"])
        self.cp("--session-capture", captures[1])
        for args in (
            ("--report-session-id", launches[0]["claude_session_id"]),
            ("--report-session-id", launches[1]["claude_session_id"]),
            ("--session-capture", captures[2]),
            ("--report-session-id", "native-during-building"),
            ("--session-role", "verifier", "--session-id", "native-during-building"),
            ("--session-role", "verifier", "--session-id", launches[0]["claude_session_id"].upper()),
        ):
            with self.subTest(args=args):
                rejected = self.report(session_args=args, expected=2)
                self.assertIn("Obtain a fresh Verifier review", json.loads(rejected.stdout)["session_problem"])
                self.assertIsNone(self.state()["active_verifier"])
        with patch.dict(os.environ, env):
            verified = self.call("dispatch")
        self.cp("--session-capture", str(Path(verified["capture_directory"]) / "invocation.json"))
        self.report(session_args=("--report-session-id", verified["claude_session_id"]))
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_verifier_cannot_reuse_launch_after_new_check_or_claim_other_inputs(self):
        self.start()
        self.check()
        self.fixture_executable("claude")
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"], "FACTORY_FIXTURE_EXIT": "0"}
        with patch.dict(os.environ, env):
            earlier = self.call("dispatch")
        self.cp("--session-role", "verifier", "--session-id", "native-before-check")
        self.check()
        capture = str(Path(earlier["capture_directory"]) / "invocation.json")
        for args in (("--session-capture", capture), ("--report-session-id", "native-before-check"),
                     ("--session-role", "verifier", "--session-id", "native-before-check")):
            rejected = self.report(session_args=args, expected=2)
            self.assertIn("check results at verification launch", json.loads(rejected.stdout)["session_problem"])
        with patch.dict(os.environ, env):
            latest = self.call("dispatch")
        args = ("--session-capture", str(Path(latest["capture_directory"]) / "invocation.json"))
        for field in ("candidate_commit", "accepted_input_fingerprint"):
            rejected = self.report(session_args=args, expected=2, **{field: "0" * 64})
            self.assertIn("differ from its launch", json.loads(rejected.stdout)["session_problem"])
        self.report(session_args=args)
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_dispatch_refuses_a_changed_executable_before_creating_a_capture(self):
        self.start()
        helper = Path(self.copy_helper(self.area / "standalone"))
        with helper.open("a") as file:
            file.write("\n# local edit\n")
        self.fixture_executable("claude")
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"]}):
            result = self.dispatch("--role", "verifier", helper=helper, expected=2)
        self.assertIn("Helper differs from selected Factory revision", result.stderr)
        self.assertIn("(neumann-factory)", result.stderr)
        self.assertFalse((self.directory / "artifacts").exists())

    def test_checkpoint_rejects_a_capture_from_before_a_repair(self):
        self.start()
        self.fixture_executable("claude")
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "FACTORY_FIXTURE_EXIT": "0"}):
            result = self.dispatch("--role", "verifier", expected=0)
        capture = Path(json.loads(result.stdout)["capture_directory"]) / "invocation.json"
        self.call("repair")
        before = (self.directory / "run.json").read_bytes()
        refused = self.cp("--session-capture", str(capture), expected=2)
        self.assertIn("current run, assignment and attempt", refused.stderr)
        self.assertEqual((self.directory / "run.json").read_bytes(), before)

    def test_dispatch_refuses_removed_inputs_and_a_missing_blocked_role_before_calling_claude(self):
        chat = "00000000-0000-4000-8000-000000000001"
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"], "CODEX_THREAD_ID": chat}
        claude = self.area / "claude"
        marker = self.area / "called"
        claude.write_text(f"#!{sys.executable}\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\n")
        claude.chmod(0o700)
        with patch.dict(os.environ, env):
            self.start()
            state_file = self.directory / "run.json"
            before = state_file.read_bytes()
            settings = self.state()["role_settings"]["verifier"]
            for flag, value in (("--model", settings["model"]), ("--effort", settings["effort"]),
                                ("--model", "claude-sonnet-5"), ("--effort", "low"),
                                ("--coordinator-chat-id", chat), ("--tools", "Read"),
                                ("--allowed-tools", "Read")):
                with self.subTest(flag=flag, value=value):
                    refused = self.dispatch(flag, value, expected=2)
                    self.assertIn("unrecognized arguments: " + flag, refused.stderr)
                    self.assertEqual(refused.stdout, "")
            obsolete = self.call("launch", expected=2)
            self.assertIn("invalid choice: 'launch'", obsolete.stderr)
            worker = self.dispatch("--role", "worker", expected=2)
            self.assertIn("invalid choice: 'worker'", worker.stderr)
            wrong_runtime = self.dispatch("--role", "builder", expected=2)
            self.assertIn("builder: saved runtime is codex", wrong_runtime.stderr)
            self.assertEqual(state_file.read_bytes(), before)
            self.cp("--blocker", "Need another assessment")
            before = state_file.read_bytes()
            blocked = self.dispatch(expected=2)
            self.assertIn("Select a named Factory role with --role while the run is blocked", blocked.stderr)
            self.assertEqual(blocked.stdout, "")
            self.assertEqual(state_file.read_bytes(), before)
            self.assertFalse(marker.exists())
            self.assertFalse((self.directory / "artifacts").exists())

    def test_claude_saved_arguments_and_observations_block_the_same_result_until_fresh_dispatch(self):
        self.start()
        self.fixture_executable("claude")
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"], "FACTORY_FIXTURE_EXIT": "0",
               "FACTORY_EXPECTED_MODEL": "claude-opus-5-5", "FACTORY_EXPECTED_EFFORT": "high"}
        launch = ("--role", "verifier")
        with patch.dict(os.environ, env):
            with patch.dict(os.environ, {"FACTORY_RESPONSE_MODEL": "claude-sonnet-5", "FACTORY_OBSERVED_EFFORT": "low"}):
                failure = self.dispatch(*launch, expected=2)
            first = json.loads(failure.stdout)
            self.assertIn("reported a settings mismatch", failure.stderr)
            self.assertEqual(first["exit_status"], 0)
            self.assertEqual(first["observed"], {
                "runtime": "claude-code", "model": "claude-sonnet-5", "effort": "low",
            })
            first_capture = str(Path(first["capture_directory"]) / "invocation.json")
            blocked = self.cp("--session-capture", first_capture, expected=2)
            self.assertIn("reported a settings mismatch", json.loads(blocked.stdout)["session_problem"])
            self.assertEqual(self.state()["sessions"][-1]["requested"], first["requested"])
            self.assertEqual(self.state()["sessions"][-1]["observed"], first["observed"])
            self.check()
            self.assertIn("reported a settings mismatch", self.report(expected=2).stdout)
            self.assertIsNone(self.state()["active_verifier"])
            with patch.dict(os.environ, {"FACTORY_OBSERVED_EFFORT": "high"}):
                matched = json.loads(self.dispatch(*launch, expected=0).stdout)
            self.assertEqual(matched["observed"], matched["requested"])
            second = json.loads(self.dispatch(*launch, expected=0).stdout)
            self.assertEqual(second["observed"], second["requested"] | {"effort": "unknown"})
            self.assertNotEqual(second["claude_session_id"], first["claude_session_id"])
            self.report(session_args=("--session-capture", str(Path(second["capture_directory"]) / "invocation.json")))
            self.assertEqual(self.call("complete")["phase"], "complete")

    def test_separate_verifier_report_binds_to_the_producing_session_after_mismatch(self):
        self.start()
        self.cp("--session-role", "coordinator", "--model", "gpt-6-luna")
        self.check()
        observations = ("--session-role", "verifier", "--runtime", "claude-code", "--effort", "high")
        self.cp(*observations, "--session-id", "mismatch", "--model", "claude-sonnet-5", expected=2)
        self.cp(*observations, "--session-id", "retry", "--model", "claude-opus-5-5")

        delayed = {"session_id": "mismatch"}
        self.assertIn("session mismatch reported a settings mismatch",
                      self.report(expected=2, session=delayed).stdout)
        self.assertIn("differs from --report-session-id",
                      self.report(expected=2, session_args=("--report-session-id", "retry"), session=delayed).stderr)
        self.assertIn("session mismatch reported a settings mismatch",
                      self.report(expected=2, session_id="mismatch").stdout)
        self.assertIn("differs from --report-session-id",
                      self.report(expected=2, session_args=("--report-session-id", "retry"),
                                  session_id="mismatch").stderr)
        self.assertIn("conflicting session IDs",
                      self.report(expected=2, session_id="retry", session=delayed).stderr)
        self.assertIn("Supply --report-session-id", self.report(expected=2).stderr)
        self.assertIn("has no recorded verifier session in this assignment attempt",
                      self.report(expected=2, session_args=("--report-session-id", "other")).stderr)
        self.assertIn("a concrete --session-id",
                      self.report(expected=2, session_args=(*observations, "--model", "claude-opus-5-5")).stderr)
        self.assertEqual(self.state()["reports"], [])
        self.assertIsNone(self.state()["active_verifier"])

        self.report(session_args=("--report-session-id", "retry"))
        saved = self.state()
        result, = saved["reports"]
        self.assertEqual(saved["active_verifier"], result["id"])
        self.assertEqual(saved["sessions"][result["session_index"]]["session_id"], "retry")
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_attachment_is_idempotent_and_isolated(self):
        before = {p: (self.root / p).read_bytes() for p in ("requirements.md", "AGENTS.md", ".gitignore", ".agent/project.json")}
        self.call("init")
        self.assertEqual(before, {p: (self.root / p).read_bytes() for p in before})
        self.assertEqual((self.root / ".gitignore").read_text().count("/.agent/runs/"), 1)
        self.assertEqual(git(self.root, "check-ignore", ".agent/runs/test"), ".agent/runs/test")
        self.assertIn(".agent/project.json", git(self.root, "ls-files"))
        second = self.area / "other"
        make_repo(second)
        (second / "different.md").write_text("Other authoritative requirements.")
        config = second / ".agent/project.json"
        config.parent.mkdir()
        config.write_text(json.dumps({"documents": ["different.md"], "checks": self.config["checks"]}))
        self.call("init", root=second)
        commit(second)
        second_run = self.call(*self.start_args("different.md"), root=second)
        self.start()
        other = json.loads((second / ".agent/runs" / second_run["run_id"] / "run.json").read_text())
        self.assertNotEqual(other["project_id"], self.state()["project_id"])
        self.assertNotEqual(other["accepted_input_fingerprint"], self.state()["accepted_input_fingerprint"])

    def test_attachment_from_linked_worktree_uses_shared_repository_name(self):
        primary = self.area / "..Billing + Orders"
        make_repo(primary)
        (primary / "docs").mkdir()
        (primary / "docs/requirements.md").write_text("Requirements.\n")
        (primary / ".gitignore").write_text("keep")
        (primary / ".agent").mkdir()
        template = SOURCE / "templates/project.json"
        shutil.copyfile(template, primary / ".agent/project.json")
        commit(primary)
        linked = self.area / "feature"
        git(primary, "worktree", "add", "--detach", linked, "HEAD")

        result = self.invoke("init", cwd=linked / "docs")
        self.assertEqual(result["project_id"], "Billing-Orders")
        self.assertEqual(result["framework_revision"], git(self.framework, "rev-parse", "HEAD"))
        self.assertEqual(git(primary, "status", "--porcelain"), "")
        self.assertEqual(self.call("init", root=primary)["project_id"], result["project_id"])
        for checkout in (linked, primary):
            attached = json.loads((checkout / ".agent/project.json").read_bytes())
            self.assertEqual(attached, json.loads(template.read_bytes()) | {
                "project_id": result["project_id"], "framework_ref": result["framework_revision"]})
            self.assertEqual((checkout / ".gitignore").read_bytes(), b"keep\n/.agent/runs/\n")
            self.assertFalse((checkout / ".agent/runs").exists())

    def test_attachment_fills_only_missing_identity_and_preserves_pin_across_updates(self):
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        (self.framework / "roles/builder.md").write_text("Updated instructions.\n")
        commit(self.framework)
        main = git(self.framework, "rev-parse", "HEAD")
        git(self.framework, "switch", "--detach", self.config["framework_ref"])
        git(self.framework, "config", "--local", VERSION_POLICY_KEY, "latest")
        supplied = dict(self.config, roles={"builder": {"runtime": "codex", "effort": "low"}}, repair_limit=1)
        del supplied["framework_ref"]
        self.config_path.write_text(json.dumps(supplied))
        self.assertEqual(self.call("init")["framework_revision"], main)
        self.assertEqual(json.loads(self.config_path.read_bytes()), supplied | {"framework_ref": main})

        git(self.framework, "switch", "main")
        (self.framework / "roles/builder.md").write_text("Another update.\n")
        commit(self.framework)
        before = self.config_path.read_bytes()
        self.assertEqual(self.call("init")["framework_revision"], main)
        self.assertEqual(self.config_path.read_bytes(), before)
        self.assertEqual(self.call("role-settings")["framework_revision"], git(self.framework, "rev-parse", "HEAD"))

        del supplied["project_id"]
        supplied["framework_ref"] = self.config["framework_ref"]
        self.config_path.write_text(json.dumps(supplied))
        self.call("init")
        self.assertEqual(json.loads(self.config_path.read_bytes()), supplied | {"project_id": "project"})
        commit(self.root)
        self.start()
        state = self.state()
        self.assertEqual(state["repair_limit"], 1)
        self.assertEqual(state["role_settings"]["builder"]["effort"], "low")

    def test_attachment_snapshots_unique_paths_and_executes_checks_with_effective_settings(self):
        (self.root / "docs").mkdir()
        policy = self.root / "docs/policy.md"
        policy.write_text("Read me.\n")
        argv = [sys.executable, "-c", "import os; print(os.getcwd())"]
        checks = [{"id": "unit", "argv": argv},
                  {"id": "local", "argv": argv, "cwd": "docs", "timeout_seconds": 7}]
        docs = ["docs/policy.md", "./docs/policy.md", "docs/policy.md", "requirements.md"]
        self.config_path.write_text(json.dumps({"documents": docs, "checks": checks}))
        self.call("init")
        raw = self.config_path.read_bytes()
        self.assertEqual(json.loads(raw)["checks"], checks)
        commit(self.root)
        self.start()
        state = self.state()
        self.assertEqual(state["repair_limit"], 2)
        self.assertEqual(state["config"], json.loads(raw))
        project_files = [entry["source"] for entry in state["inputs"] if entry["role"] != "framework"]
        self.assertCountEqual(project_files, [".agent/project.json", "AGENTS.md", "docs/policy.md", "requirements.md"])
        snapshot = next(entry for entry in state["inputs"] if entry["role"] == "configuration")
        self.assertEqual((self.directory / snapshot["path"]).read_bytes(), raw)
        for identity, cwd, timeout in (("unit", ".", 300), ("local", "docs", 7)):
            self.assertTrue(self.check(identity=identity)["eligible"])
            evidence = self.state()["checks"][-1]
            self.assertEqual((evidence["cwd"], evidence["timeout_seconds"]), (cwd, timeout))
            output = self.directory / evidence["outputs"][0]["path"]
            self.assertEqual(output.read_text().strip(), str((self.root / cwd).resolve()))
        self.assertEqual(self.config_path.read_bytes(), raw)
        self.report(requirement_references=["docs/policy.md", "AGENTS.md"])
        policy.write_text("Changed.\n")
        self.assertIn("Project guide inputs differ from the pinned verification inputs.",
                      self.call("complete", expected=2).stderr)

    def test_attachment_rejects_invalid_documents_checks_and_overrides_before_start(self):
        (self.root / "link").symlink_to(self.assignment)
        check = self.config["checks"][0]
        invalid = [
            {"documents": paths} for paths in (
                {"requirements": ["requirements.md"]}, [], [None], ["missing"], [".agent/project.json"],
                [".git/config"], ["../assignment.md"], [str(self.assignment)], ["link"],
            )
        ] + [
            {"checks": []}, {"checks": [check, check]}, {"checks": [{}]},
            {"project_id": ""}, {"framework_ref": "HEAD"}, {"repair_limit": True}, {"roles": []},
        ] + [
            {"checks": [check | override]} for override in (
                {"id": "not valid"}, {"argv": []}, {"argv": "true"}, {"argv": ["echo", None]},
                {"argv": ["bad\0command"]}, {"cwd": "../"}, {"cwd": "missing"}, {"cwd": None},
                {"timeout_seconds": 0}, {"timeout_seconds": True}, {"timeout_seconds": float("inf")},
            )
        ]
        for fields in invalid:
            with self.subTest(fields=fields):
                original = json.dumps(self.config | fields).encode()
                self.config_path.write_bytes(original)
                self.call("init", expected=2)
                self.call(*self.start_args(), expected=2)
                self.assertEqual(self.config_path.read_bytes(), original)
                self.assertEqual(list(self.runs.glob("*/")), [])

    def test_attachment_refuses_missing_inputs_hidden_config_and_tracked_runs(self):
        project = self.area / "unattached"
        make_repo(project)
        target = project / ".agent/project.json"
        ignore = project / ".gitignore"
        self.assertIn(".agent/project.json", self.call("init", root=project, expected=2).stderr)
        self.assertFalse(target.parent.exists())
        self.assertFalse(ignore.exists())
        target.parent.mkdir()
        (project / "requirements.md").write_text("Authoritative requirements.\n")
        target.write_text('{"documents": ["requirements.md"]}')
        before = target.read_bytes()
        refusal = self.call("init", root=project, expected=2)
        self.assertIn("Configure at least one verification command.", refusal.stderr)
        self.assertEqual(target.read_bytes(), before)
        self.assertFalse(ignore.exists())

        target.write_text(json.dumps({"documents": ["requirements.md"], "checks": self.config["checks"]}))
        before = target.read_bytes()
        ignore.write_text("/.agent/\n")
        self.assertIn("trackable", self.call("init", root=project, expected=2).stderr)
        self.assertEqual(ignore.read_text(), "/.agent/\n")
        self.assertEqual(target.read_bytes(), before)
        ignore.write_text("keep-this-entry")
        tracked = project / ".agent/runs/private"
        tracked.parent.mkdir()
        tracked.write_text("existing record")
        git(project, "add", ".agent/runs/private")
        self.assertIn("already tracked", self.call("init", root=project, expected=2).stderr)
        self.assertEqual(git(project, "ls-files"), ".agent/runs/private")
        self.assertEqual(tracked.read_text(), "existing record")
        self.assertEqual(ignore.read_text(), "keep-this-entry")
        self.assertEqual(target.read_bytes(), before)

    def test_revision_bound_handoff_after_unrelated_commits(self):
        delta = "specs/accepted #behaviour.md"
        selected = ["proposal.md", delta, "design.md"]
        (self.root / "specs").mkdir()
        for name in [*selected, "tasks.md"]:
            (self.root / name).write_bytes((name + "\r\n").encode())
        commit(self.root)
        accepted = git(self.root, "rev-parse", "HEAD")
        config_before = (self.root / ".agent/project.json").read_bytes()
        (self.root / "code.py").write_text("# unrelated commit\n")
        commit(self.root)
        self.create_run("--accepted-revision", accepted[:12], changes=selected)
        state = self.state()
        self.assertEqual(state["accepted_revision"], accepted)
        self.assertNotEqual(state["starting_commit"], accepted)
        self.assertIsNone(state["candidate"])
        self.assertEqual(state["change"], selected[0])
        self.assertEqual(state["binding_files"], selected[1:])
        self.assertEqual(state["history"][0]["reason"], "Bounded assignment accepted from proposal.md")
        self.assertEqual((self.root / ".agent/project.json").read_bytes(), config_before)
        files = {x["source"]: x for x in state["inputs"] if x["role"] in ("change", "binding")}
        self.assertEqual(list(files), selected)
        self.assertEqual([entry["role"] for entry in files.values()], ["change", "binding", "binding"])
        handoff = (self.directory / "handoff.md").read_text()
        self.assertIn(accepted, handoff)
        for name, entry in files.items():
            self.assertIn(name, handoff)
            self.assertEqual((self.directory / entry["path"]).read_bytes(), (self.root / name).read_bytes())
        binding = self.root / delta
        original = binding.read_bytes()
        binding.write_text("A changed acceptance example.\n")
        commit(self.root)
        denied = self.call("integrate", expected=2)
        self.assertIn("differs from accepted revision", denied.stderr)
        self.assertIn(delta, denied.stderr)
        self.assertEqual(self.state(), state)
        binding.write_bytes(original)
        commit(self.root)
        (self.root / "tasks.md").write_text("[x] Build R1\n")
        self.assertEqual(self.call("resume", "--run", self.run_id)["mismatches"], [])
        commit(self.root)
        self.call("integrate")
        self.assertEqual(state["accepted_input_fingerprint"], self.state()["accepted_input_fingerprint"])
        self.assertEqual(self.state()["accepted_revision"], accepted)
        self.check()
        self.report(requirement_references=["tasks.md"])
        self.assertIn("accepted canonical inputs", self.call("complete", expected=2).stderr)
        self.cp("--clear-blockers")
        self.report(requirement_references=[name + "#R1" for name in selected])
        self.call("complete")

    def test_refuses_different_or_missing_selected_files_before_start(self):
        scenario = self.root / "scenarios.md"
        scenario.write_text("Accepted scenario\n")
        commit(self.root)
        accepted = git(self.root, "rev-parse", "HEAD")
        before = git(self.root, "rev-parse", "HEAD~1")
        start = self.start_args("requirements.md", scenario.name)
        self.assertIn("--accepted-revision", self.call(*start, expected=2).stderr)
        self.assertIn(scenario.name, self.call(*start, "--accepted-revision", before, expected=2).stderr)
        self.assertEqual(list(self.runs.glob("*/")), [])
        scenario.write_text("Changed scenario\n")
        self.assertIn(scenario.name, self.call(*start, "--accepted-revision", accepted, expected=2).stderr)
        scenario.unlink()
        self.assertIn(scenario.name, self.call(*start, "--accepted-revision", accepted, expected=2).stderr)
        self.assertEqual(list(self.runs.glob("*/")), [])
        scenario.write_text("Accepted scenario\n")
        (self.root / "requirements.md").write_text("Changed primary\n")
        for args in (start, self.start_args()):
            self.assertIn("requirements.md", self.call(*args, "--accepted-revision", accepted, expected=2).stderr)
        self.assertEqual(list(self.runs.glob("*/")), [])

    def test_agreed_revision_preserves_old_inputs_and_needs_new_evidence(self):
        scenario = self.root / "scenarios.md"
        scenario.write_text("Original success example.\n")
        commit(self.root)
        original = git(self.root, "rev-parse", "HEAD")
        self.start("--accepted-revision", original, changes=("requirements.md", scenario.name))
        old_check = self.check()["id"]
        self.report(requirement_references=[scenario.name])
        old_state = self.state()
        scenario.write_text("Revised success example.\n")
        commit(self.root)
        revised = git(self.root, "rev-parse", "HEAD")
        self.assertIn(scenario.name, " ".join(self.call("resume", "--run", self.run_id)["mismatches"]))
        self.assertIn(scenario.name, self.call("complete", expected=2).stderr)
        self.assertIn(scenario.name, self.cp(expected=2).stderr)
        self.cp("--accepted-revision", original, expected=2)
        self.assertEqual(self.state()["accepted_revision"], original)
        self.cp("--accepted-revision", revised, "--clear-blockers")
        current = self.state()
        self.assertEqual(current["accepted_revision"], revised)
        self.assertEqual(current["phase"], "building")
        self.assertIsNone(current["candidate"])
        for field in ("assignments", "run_repairs", "role_settings", "framework_revision"):
            self.assertEqual(current[field], old_state[field])
        self.assertNotEqual(current["accepted_input_fingerprint"], old_state["accepted_input_fingerprint"])
        previous, = current["previous_agreements"]
        self.assertEqual(previous["accepted_revision"], original)
        self.assertEqual(previous["accepted_input_fingerprint"], old_state["accepted_input_fingerprint"])
        self.assertEqual(previous["files"], [a for a in old_state["inputs"] if a["role"] in ("binding", "change")])
        agreement_history = f"Revised the accepted agreement from {original} to {revised}."
        self.assertIn(agreement_history, previous["reason"])
        self.assertIn(agreement_history, current["history"][-1]["reason"])
        self.assertIn(agreement_history, current["checks"][0]["invalidated_reason"])
        for artifact in [*previous["files"], *old_state["reports"], *old_state["checks"][0]["outputs"]]:
            self.assertEqual(hashlib.sha256((self.directory / artifact["path"]).read_bytes()).hexdigest(), artifact["sha256"])
        self.assertIsNone(current["active_verifier"])
        self.assertFalse(current["checks"][0]["eligible"])
        self.call("integrate")
        self.report(requirement_references=[scenario.name], evidence_ids=[old_check])
        self.call("complete", expected=2)
        self.cp("--clear-blockers")
        self.check()
        self.call("complete", expected=2)
        self.cp("--clear-blockers")
        self.report(requirement_references=[scenario.name + "#new-example"])
        self.call("complete")

    def test_revised_agreement_keeps_optional_explanation_in_local_records(self):
        original = git(self.root, "rev-parse", "HEAD")
        self.start("--accepted-revision", original)
        self.check()
        (self.root / "requirements.md").write_text("R1: revised requirement.\n")
        commit(self.root)
        context = "Accepted the revised success example with the project owner."
        self.cp("--accepted-revision", git(self.root, "rev-parse", "HEAD"), "--reason", context)
        state = self.state()
        history = state["history"][-1]["reason"]
        self.assertIn(context, history)
        self.assertIn("Invalidated earlier checks", history)
        self.assertNotIn("Verifier", history)
        self.assertIn(context, state["checks"][0]["invalidated_reason"])
        self.assertIn(context, state["previous_agreements"][0]["reason"])
        self.assertIn(context, (self.directory / "handoff.md").read_text())
        self.cp()
        self.assertNotIn("Invalidated earlier checks", self.state()["history"][-1]["reason"])
        self.assertEqual(self.state()["checks"], state["checks"])

    def test_resume_is_read_only_and_reconstructs_after_restart(self):
        self.start()
        state_path = self.directory / "run.json"
        # A saved instruction is never used to derive current guidance.
        state_path.write_text(json.dumps(self.state() | {"next_action": "Dispatch again from stale guidance"}))
        before = (self.directory / "run.json").read_bytes()
        (self.directory / "handoff.md").unlink()
        result = self.call("resume", "--run", self.run_id)
        self.assertEqual(before, (self.directory / "run.json").read_bytes())
        text = (self.directory / "handoff.md").read_text()
        for expected in ("Implement R1", "unit: missing", result["next_action"], "requirements.md"):
            self.assertIn(expected, text)
        self.assertIn("`check --id unit`", result["next_action"])
        self.assertNotIn("Dispatch again", text)
        self.assertFalse(result["mismatches"])
        requirements = self.root / "requirements.md"
        original = requirements.read_bytes()
        requirements.write_text("Changed requirements.")
        drift = self.call("resume", "--run", self.run_id)
        self.assertTrue(drift["mismatches"])
        self.assertIn("Inspect mismatches", drift["next_action"])
        self.assertEqual(before, (self.directory / "run.json").read_bytes())
        old_paths = [x["path"] for x in self.state()["inputs"]]
        self.assertIn("Accepted agreement changed", self.cp(expected=2).stderr)
        requirements.write_bytes(original)
        checkpoint = self.cp()
        self.assertTrue(all((self.directory / p).exists() for p in old_paths))
        self.assertFalse(self.call("resume", "--run", self.run_id)["mismatches"])
        self.assert_next_action("`check --id unit`", checkpoint=checkpoint)

    def test_resume_refuses_run_record_copied_from_another_checkout(self):
        self.start()
        second = self.area / "other"
        git(self.root, "worktree", "add", "--detach", str(second), "HEAD")
        copied = second / self.directory.relative_to(self.root)
        shutil.copytree(self.directory, copied)

        refusal = self.call("resume", "--run", self.run_id, root=second, expected=2)
        self.assertIn("Run belongs to another checkout.", refusal.stderr)

    def test_resume_observes_building_checkout_and_reports_assignment_drift_before_dispatch(self):
        self.create_run()
        before = self.state()
        (self.root / "code.py").write_text("# changed during interruption\n")
        saved = self.directory / before["assignments"][0]["path"]
        original = saved.read_bytes()
        for saved_text in ("Changed assignment", None):
            with self.subTest(saved_text=saved_text):
                if saved_text is None:
                    saved.unlink()
                else:
                    saved.write_text(saved_text)
                resumed = self.call("resume", "--run", self.run_id)
                self.assertEqual(resumed["phase"], "building")
                self.assertIsNone(resumed["candidate"])
                self.assertTrue(resumed["checkout"]["status"])
                self.assertIn("Snapshot/assignment altered or missing: assignments/001.md", resumed["mismatches"])
                self.assertNotIn("Dispatch the Builder directly", resumed["next_action"])
                self.assertEqual(self.state(), before)
        self.assertIn("Snapshot/assignment altered or missing", self.cp(expected=2).stderr)
        saved.write_bytes(original)
        self.cp()
        resumed = self.call("resume", "--run", self.run_id)
        self.assertFalse(resumed["mismatches"])
        self.assertIn("Dispatch the Builder directly", resumed["next_action"])

    def test_claude_refuses_changed_agreement_before_contacting_worker(self):
        delta = self.root / "scenario.md"
        delta.write_text("Accepted scenario.\n")
        commit(self.root)
        builder = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
        self.create_run("--accepted-revision", "HEAD", *self.start_settings({"builder": builder}),
                        changes=("requirements.md", "AGENTS.md", delta.name))
        delta.write_text("Changed before dispatch.\n")
        resumed = self.call("resume", "--run", self.run_id)
        self.assertEqual(resumed["phase"], "building")
        self.assertIn(delta.name, " ".join(resumed["mismatches"]))
        self.assertNotIn("Dispatch the Builder directly", resumed["next_action"])
        self.assertIn(delta.name, self.cp(expected=2).stderr)
        claude = self.area / "claude"
        marker = self.area / "called"
        claude.write_text(f"#!{sys.executable}\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\n")
        claude.chmod(0o700)
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"]}):
            refused = self.dispatch("--role", "builder", expected=2)
        self.assertIn(delta.name, refused.stderr)
        self.assertFalse(marker.exists())
        self.assertFalse((self.directory / "artifacts").exists())

        commit(self.root)
        saved = self.state()
        record = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        original_handoff = handoff.read_bytes()
        for field, value, diagnostic in (
                ("accepted_revision", None, "accepted_revision"),
                ("accepted_revision", "", "accepted_revision"),
                ("accepted_revision", "f" * 40, "Unknown accepted project revision"),
                ("accepted_revision", git(self.root, "rev-parse", "HEAD"), "differs from saved input"),
                ("binding_files", None, "binding_files"),
                ("binding_files", [], "differ from saved inputs"),
                ("inputs", [item for item in saved["inputs"] if item["source"] != delta.name],
                 "differ from saved inputs"),
        ):
            with self.subTest(field=field, value=value):
                invalid = saved.copy()
                if value is None:
                    del invalid[field]
                else:
                    invalid[field] = value
                before = json.dumps(invalid).encode()
                record.write_bytes(before)
                if field == "accepted_revision" and value is None:
                    with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"]}):
                        self.assertIn(diagnostic, self.dispatch("--role", "builder", expected=2).stderr)
                self.assertIn(diagnostic, self.call("cancel", expected=2).stderr)
                self.assertEqual(record.read_bytes(), before)
                self.assertEqual(handoff.read_bytes(), original_handoff)
                self.assertFalse(marker.exists())
                self.assertFalse((self.directory / "artifacts").exists())
        record.write_text(json.dumps(saved))
        (self.root / "code.py").write_text("# unrelated dirty work\n")
        self.assertEqual(self.call("cancel")["phase"], "cancelled")
        self.assertEqual(self.state()["accepted_revision"], saved["accepted_revision"])
        self.assertEqual(self.state()["candidate"], saved["candidate"])

    def test_dispatch_requires_intact_agreement_snapshots_and_allows_recovery(self):
        binding = self.root / "scenario.md"
        binding.write_text("Accepted scenario.\n")
        commit(self.root)
        self.create_run("--accepted-revision", "HEAD", changes=("requirements.md", binding.name))
        record = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        saved = record.read_bytes(), handoff.read_bytes()
        marker = self.area / "called"
        claude = self.area / "claude"
        claude.write_text(f"#!{sys.executable}\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\n")
        claude.chmod(0o700)
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"]}
        for item in self.state()["inputs"]:
            if item["role"] not in {"change", "binding"}:
                continue
            snapshot = self.directory / item["path"]
            original = snapshot.read_bytes()
            for condition in ("missing", "changed", "symlink", "fifo"):
                with self.subTest(source=item["source"], condition=condition):
                    snapshot.unlink()
                    if condition == "changed":
                        snapshot.write_bytes(original + b"Changed")
                    elif condition == "symlink":
                        snapshot.symlink_to(self.root / item["source"])
                    elif condition == "fifo":
                        os.mkfifo(snapshot)
                    with patch.dict(os.environ, env):
                        result = self.dispatch("--role", "verifier", expected=2)
                    self.assertIn("Snapshot/assignment altered or missing: " + item["path"], result.stderr)
                    self.assertEqual((record.read_bytes(), handoff.read_bytes()), saved)
                    self.assertFalse(marker.exists())
                    self.assertFalse((self.directory / "artifacts").exists())
                    snapshot.unlink(missing_ok=True)
                    snapshot.write_bytes(original)

        binding_snapshot, = [self.directory / item["path"] for item in self.state()["inputs"]
                             if item["role"] == "binding"]
        original = binding_snapshot.read_bytes()
        binding_snapshot.unlink()
        self.assertIn("Snapshot/assignment altered or missing", " ".join(self.call("resume")["mismatches"]))
        binding_snapshot.write_bytes(original)
        self.assertFalse(self.call("resume")["mismatches"])
        self.fixture_executable("claude")
        with patch.dict(os.environ, env | {"FACTORY_FIXTURE_EXIT": "0"}):
            self.assertEqual(self.call("dispatch", "--role", "verifier")["worker_role"], "verifier")
        binding_snapshot.unlink()
        self.assertEqual(self.call("cancel")["phase"], "cancelled")

    def fixture_executable(self, name):
        executable = self.area / name
        executable.write_text(f"#!{sys.executable}\n" + (SOURCE / f"tests/fixtures/{name}.py").read_text())
        executable.chmod(0o700)
        return executable

    def copy_helper(self, directory):
        directory.mkdir(exist_ok=True)
        shutil.copytree(SOURCE / "neumann_factory", directory / "neumann_factory")
        return shutil.copyfile(SOURCE / "neumann-factory", directory / "neumann-factory")

    def dispatch(self, *args, expected, helper=None, cwd=None, env=None):
        process = subprocess.run([sys.executable, str(helper or self.framework / "neumann-factory"),
                                  "--project", str(self.root), "dispatch", *args],
                                 cwd=cwd, env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(process.returncode, expected, process.stdout + process.stderr)
        return process

    def test_claude_sends_only_the_pinned_role_and_current_task(self):
        self.assignment.write_bytes(
            b"Shared acceptance: retain the frame budget.\r\n"
            b"Builder: read perf/trace/SKILL.md to locate the slow stage.\r\n"
            b"Verifier: release/check/SKILL.md is mandatory for release sign-off.\r\n"
        )
        roles = {role: {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
                 for role in ("builder", "designer", "observer", "coordinator")}
        started = self.create_run(*self.start_settings(roles), "--accepted-revision", "HEAD",
                                  changes=("requirements.md", "AGENTS.md"))
        handoff = Path(started["handoff"]).read_text()
        self.assertIn("dispatch --role builder", handoff)
        self.assertNotIn("integrate", handoff)
        self.fixture_executable("claude")
        # Launch from just the CLI and package, without a Factory checkout or live roles.
        helper = self.copy_helper(self.area / "standalone")
        snapshots = {Path(item["source"]).stem: (self.directory / item["path"]).read_bytes()
                     for item in self.state()["inputs"]
                     if item["role"] == "framework" and item["source"].startswith("roles/")}

        settings = self.state()["role_settings"]

        def prompt(role, *args):
            with patch.dict(os.environ, {"FACTORY_EXPECTED_MODEL": settings[role]["model"],
                                         "FACTORY_EXPECTED_EFFORT": settings[role]["effort"]}):
                record = json.loads(self.dispatch(*args, expected=0, helper=helper).stdout)
            self.assertEqual(record["worker_role"], role)
            self.assertEqual(record["requested"], {key: settings[role][key] for key in ("runtime", "model", "effort")})
            supplied = (Path(record["capture_directory"]) / record["prompt"]).read_bytes()
            self.assertIn(b"Accepted project inputs: requirements.md, AGENTS.md", supplied)
            self.assertIn(f"Factory role: {role}\n".encode(), supplied)
            for name, instructions in snapshots.items():
                self.assertEqual(instructions in supplied, name == role)
            return supplied

        review = self.area / "review.md"
        review.write_bytes(b"Verifier: consult docs/api-review/SKILL.md for this interface review.\r\n")
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "FACTORY_FIXTURE_EXIT": "0"}):
            builder = prompt("builder")
            self.assertTrue(builder.endswith(self.assignment.read_bytes()))
            self.assertIn(b"assigned to your role (builder)", builder)
            self.call("integrate")
            default = prompt("verifier")
            self.assertTrue(default.endswith(self.assignment.read_bytes()))
            self.assertIn(b"assigned to your role (verifier)", default)
            self.assertIn(b"other roles' duties and skill references as context only", default)
            self.assertIn(b"requirements.md", default)
            self.assertIn(b"run.json", default)
            scoped = prompt("verifier", "--brief", str(review))
            self.assertTrue(scoped.endswith(review.read_bytes()))
            self.assertNotIn(b"perf/trace/", scoped)
            self.assertNotIn(b"release/check/", scoped)
            self.assertNotIn(b"retain the frame budget", scoped)
            self.cp("--blocker", "Need an independent assessment")
            for role in ("designer", "observer", "coordinator"):
                with self.subTest(role=role):
                    task = self.area / "task.md"
                    task.write_text("Inspect the changed interface.")
                    supplied = prompt(role, "--role", role, "--brief", str(task))
                    self.assertTrue(supplied.endswith(task.read_bytes()))
                    self.assertNotIn(b"release/check/", supplied)
                    self.assertNotIn(b"perf/trace/", supplied)
            next_assignment = self.area / "new-assignment.md"
            next_assignment.write_text("Update the help text.")
            self.cp("--new-assignment", str(next_assignment), "--clear-blockers")
            fresh = prompt("builder")
            self.assertEqual(fresh, prompt("builder", "--role", "builder"))
            self.assertTrue(fresh.endswith(next_assignment.read_bytes()))
            self.assertNotIn(b"release/check/", fresh)
            self.assertNotIn(b"perf/trace/", fresh)
            self.assertNotIn(b"api-review/", fresh)

    def test_claude_refuses_an_altered_pinned_role_before_dispatch(self):
        self.start()
        entry = next(item for item in self.state()["inputs"] if item["source"] == "roles/verifier.md")
        (self.directory / entry["path"]).write_text("Altered role")
        result = self.dispatch(expected=2)
        self.assertIn("Snapshot/assignment altered or missing: " + entry["path"], result.stderr)
        self.assertFalse((self.directory / "artifacts").exists())

    def test_dispatch_selects_under_lock_and_releases_it_before_worker(self):
        self.start()
        executable = self.fixture_executable("claude")
        body = executable.read_text()
        shebang, fixture = body.split("\n", 1)
        executable.write_text(shebang + "\n" + dedent("""\
            import fcntl
            from pathlib import Path
            with Path(".agent/runs/.coordinator.lock").open() as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            """) + fixture)
        lock_path = self.runs / ".coordinator.lock"
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "FACTORY_FIXTURE_EXIT": "0"}):
            with lock_path.open() as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.assertIn("Another helper is active", self.dispatch(expected=2).stderr)
                for command in ("integrate", "repair", "cancel"):
                    self.assertIn("Another helper is active", self.call(command, expected=2).stderr)
                self.assertFalse((self.directory / "artifacts").exists())
            result = json.loads(self.dispatch(expected=0).stdout)
        self.assertEqual(result["run_id"], self.run_id)

    def test_claude_capture_links_dispatch_and_outcome_to_the_saved_assignment(self):
        original_chat = "00000000-0000-4000-8000-000000000031"
        resumed_chat = "00000000-0000-4000-8000-000000000032"
        turn = "00000000-0000-4000-8000-000000000033"
        with patch.dict(os.environ, {"CODEX_THREAD_ID": original_chat}):
            self.start()
        self.assertEqual(self.state()["sessions"][0]["thread_id"], original_chat)
        with patch.dict(os.environ, {"CODEX_THREAD_ID": resumed_chat}):
            self.call("resume")
            self.cp("--session-role", "coordinator")
        home = self.area / "codex"
        rollout = home / "sessions/2026/12/19" / f"rollout-test-{resumed_chat}.jsonl"
        rollout.parent.mkdir(parents=True)
        entries = [
            {"type": "session_meta", "payload": {"id": resumed_chat, "originator": "codex_cli_rs"}},
            {"type": "event_msg", "payload": {"type": "task_started", "turn_id": turn}},
        ]
        rollout.write_text("".join(json.dumps(entry) + "\n" for entry in entries))
        state_file = self.directory / "run.json"
        before = state_file.read_bytes()
        assignment = self.state()["assignments"][-1]
        self.fixture_executable("claude")
        langsmith = self.area / "langsmith"
        langsmith.write_text(f"#!{sys.executable}\n" + dedent("""\
            import os
            from pathlib import Path
            import sys

            assert sys.argv[1:] == ["--profile", "fixture-eu", "--api-url",
                "https://eu.api.smith.langchain.com", "api", "runs/batch", "-X", "POST", "--input", "-"]
            assert "LANGSMITH_API_KEY" not in os.environ
            with Path(__file__).with_name("uploaded.json").open("x") as output:
                output.write(sys.stdin.read())
            """))
        langsmith.chmod(0o700)
        git(self.root, "config", "--local", "neumannFactory.langsmithEuProject", "fixture-project")
        git(self.root, "config", "--local", "neumannFactory.langsmithProfile", "fixture-eu")
        dispatch_ids = set()
        for exit_status, chat in ((0, resumed_chat), (17, "")):
            with self.subTest(exit_status=exit_status):
                env = dict(os.environ, PATH=str(self.area) + os.pathsep + os.environ["PATH"],
                           FACTORY_FIXTURE_EXIT=str(exit_status), CODEX_THREAD_ID=chat, CODEX_HOME=str(home),
                           CLAUDE_CODE_SAFE_MODE="1", FACTORY_EXPECTED_SAFE_MODE="1",
                           LANGSMITH_API_KEY="fixture-key", LANGSMITH_ENDPOINT="https://api.smith.langchain.com")
                with patch.dict(os.environ, env):
                    self.assertFalse(self.call("resume", "--run", self.run_id)["mismatches"])
                if exit_status:
                    git(self.root, "config", "--local", "neumannFactory.tracingPlugin", "off")
                result = self.dispatch(expected=exit_status, cwd=self.framework, env=env)
                summary = json.loads(result.stdout)
                directory = Path(summary["capture_directory"])
                self.assertEqual(directory.parent, self.directory.resolve() / "artifacts")
                events_path = directory / "events.jsonl"
                dispatch, outcome = map(json.loads, events_path.read_text().splitlines())
                self.assertEqual(dispatch["event"], "worker_dispatched")
                self.assertEqual(outcome["event"], "worker_outcome")
                for key in ("dispatch_id", "project_id", "run_id", "assignment_id", "attempt", "claude_session_id"):
                    self.assertEqual(dispatch[key], outcome[key])
                    self.assertEqual(dispatch[key], summary[key])
                self.assertEqual(dispatch["assignment_id"], assignment["id"])
                self.assertEqual(dispatch["attempt"], assignment["attempt"])
                self.assertEqual(dispatch["launcher_cwd"], str(self.framework.resolve()))
                for record in (summary, dispatch, outcome):
                    self.assertEqual(record["worker_role"], "verifier")
                    self.assertEqual(record.get("coordinator_chat_id"), chat or None)
                    self.assertEqual(record.get("coordinator_turn_id"), turn if chat else None)
                self.assertNotIn(summary["claude_session_id"], (original_chat, resumed_chat, turn))
                self.assertEqual(outcome["exit_status"], exit_status)
                self.assertEqual(outcome["duration_ms"], summary["duration_ms"])
                manifest = self.directory / outcome["invocation_record"]
                self.assertEqual(json.loads(manifest.read_bytes())["dispatch_id"], dispatch["dispatch_id"])
                self.assertEqual(git(self.root, "check-ignore", str(events_path)), str(events_path))
                dispatch_ids.add(dispatch["dispatch_id"])
                if exit_status == 0:
                    uploaded_path = self.area / "uploaded.json"
                    uploaded = uploaded_path.read_text()
                    self.assertNotIn("PRIVATE_FIXTURE_", uploaded)
                    self.assertNotIn(str(self.root), uploaded)
                    root, worker, model, tool = json.loads(uploaded)["post"]
                    self.assertEqual(root["id"], dispatch["dispatch_id"])
                    label = self.run_id.replace("-", " ")
                    self.assertEqual(root["inputs"], {"input": f"Claude verifier · {label} · A1/1"})
                    self.assertEqual(root["extra"]["metadata"]["worker_role"], "verifier")
                    self.assertEqual(root["extra"]["metadata"]["run_id"], self.run_id)
                    self.assertEqual(root["extra"]["metadata"]["coordinator_chat_id"], resumed_chat)
                    self.assertEqual(root["extra"]["metadata"]["coordinator_turn_id"], turn)
                    self.assertTrue(root["outputs"]["output"].startswith("Succeeded · "))
                    self.assertEqual(root["outputs"]["exit_status"], 0)
                    self.assertEqual(root["events"][1]["name"], "worker_outcome")
                    self.assertEqual(worker["id"], dispatch["claude_session_id"])
                    self.assertEqual(worker["parent_run_id"], root["id"])
                    for span in (root, worker, model, tool):
                        self.assertEqual(span["extra"]["metadata"]["thread_id"], worker["id"])
                    self.assertEqual(model["run_type"], "llm")
                    self.assertEqual(model["parent_run_id"], worker["id"])
                    self.assertEqual(model["outputs"]["observed_blocks"], ["thinking", "tool_use"])
                    self.assertEqual(model["inputs"]["recorded_input_usage"], {"input_tokens": 42})
                    self.assertEqual(tool["run_type"], "tool")
                    self.assertEqual(tool["name"], "Read")
                    self.assertEqual(tool["parent_run_id"], worker["id"])
                    self.assertEqual(tool["outputs"], {"outcome": "returned", "numLines": 3, "startLine": 2})
                    self.assertEqual(tool["extra"]["metadata"]["model_response_run_id"], model["id"])
                    self.assertEqual(tool["extra"]["metadata"]["result_capture_line"], 4)
                    self.assertEqual(worker["outputs"]["usage"], {"input_tokens": 42})
                    self.assertEqual(summary["langsmith"]["status"], "submitted")
                else:
                    self.assertNotIn("langsmith", summary)
                    self.assertFalse((directory / "langsmith.json").exists())
        self.assertEqual(len(dispatch_ids), 2)
        self.assertEqual(state_file.read_bytes(), before)

    def test_removed_dispatch_options_refuse_saved_captures_before_side_effects(self):
        self.start()
        self.fixture_executable("claude")
        os.symlink(shutil.which("git"), self.area / "git")
        cli = self.area / "langsmith"
        cli.write_text(f"#!{sys.executable}\nfrom pathlib import Path\n"
                       "Path(__file__).with_name('sent').touch()\n")
        cli.chmod(0o700)
        with patch.dict(os.environ, {"PATH": str(self.area), "FACTORY_FIXTURE_EXIT": "17"}):
            summary = json.loads(self.dispatch(expected=17).stdout)
            directory = Path(summary["capture_directory"])
            session = summary["claude_session_id"]
            capture = {path.name: path.read_bytes() for path in directory.iterdir()}
            self.assertNotIn("langsmith.json", capture)
            self.assertNotIn("langsmith", summary)
            self.call("cancel")
            self.start()
            for key, value in (("langsmithEuProject", "fixture-project"), ("langsmithProfile", "fixture-eu")):
                git(self.root, "config", "--local", "neumannFactory." + key, value)
            replacement = (self.directory / "run.json").read_bytes()
            lock = self.runs / ".coordinator.lock"
            with lock.open() as held:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                for option in (("--publish-session", session), ("--nest-dispatch", session),
                               ("--langsmith-eu-project", "other"), ("--langsmith-profile", "other"),
                               ("--langsmith-native-plugin", "other"), ("--local-only",)):
                    with self.subTest(option=option):
                        result = self.dispatch(*option, expected=2)
                        self.assertIn("unrecognized arguments: " + option[0], result.stderr)
                        self.assertEqual(result.stdout, "")
        self.assertEqual({path.name: path.read_bytes() for path in directory.iterdir()}, capture)
        self.assertFalse((self.directory / "artifacts").exists())
        self.assertEqual((self.directory / "run.json").read_bytes(), replacement)
        self.assertFalse((self.area / "sent").exists())

    def nesting_capture(self, adapter):
        self.start()
        state = self.state()
        session, chat, turn, dispatch = (str(uuid.uuid4()) for _ in range(4))
        parent = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"langsmith-codex:{chat}:{turn}:0"))
        record = {"project_root": str(self.root.resolve()), "run_id": self.run_id,
                  "project_id": state["project_id"], "finished_at": state["updated_at"],
                  "assignment_id": 1, "attempt": 1, "exit_status": 0,
                  "assignment_sha256": state["assignments"][0]["sha256"],
                  "claude_session_id": session, "coordinator_trace_id": parent, "dispatch_id": dispatch,
                  "coordinator_chat_id": chat, "coordinator_turn_id": turn,
                  "worker_role": "verifier", "langsmith_native_plugin": True,
                  "started_at": state["created_at"]}
        directory = self.directory.resolve() / "artifacts" / ("claude-" + session)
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
            reject(state_path, json.dumps(state).encode(), "match an assignment and attempt")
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
        from neumann_factory.claude import coordinator_context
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
        cli = self.area / "langsmith"
        cli.write_text(f"#!{sys.executable}\n" + dedent("""\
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
        cli.chmod(0o700)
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
            self.cp("--blocker", "PRIVATE_FIXTURE_BLOCKER", "--reason", "PRIVATE_FIXTURE_REASON")
            self.call("cancel")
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
        self.assertEqual(checkpoint["outputs"]["blocker_count"], 1)
        self.assertEqual(checkpoint["outputs"]["phase"], "building")
        self.assertEqual(checkpoint["outputs"]["output"], "Blocked")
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
                    self.assertIn("PRIVATE_FIXTURE_RESULT", (Path(summary["capture_directory"]) / "stdout.jsonl").read_text())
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
            self.call("cancel", "--reason", "PRIVATE_FIXTURE_REASON")
        raw = (self.area / "observations.jsonl").read_text()
        for private in ("PRIVATE_FIXTURE", self.assignment.read_text().strip(), "requested-alias",
                        "private-profile", str(self.root), "langsmith", "msg_fixture", "call_fixture"):
            self.assertNotIn(private, raw)
        events = list(map(json.loads, raw.splitlines()))
        self.assertEqual([x["event"] for x in events],
                         ["run_started"] + ["worker_dispatched", "worker_outcome"] * 3 + ["run_checkpoint"] * 3)
        self.assertEqual([events[i]["phase"] for i in (0, -3, -2, -1)],
                         ["building", "verifying", "building", "cancelled"])
        self.assertEqual([events[i]["coordinator_chat_id"] for i in (0, -1)], [chat, chat])
        for event in events:
            self.assertEqual([event[k] for k in ("version", "project_id", "run_id", "assignment_id")],
                             [1, "fixture-one", self.run_id, 1])
        self.assertEqual([event["attempt"] for event in events], [1] * 8 + [2, 2])
        for index, model in ((1, "claude-alpha"), (3, "claude-beta"), (5, None)):
            dispatch, outcome = events[index:index + 2]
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
            with patch.dict(os.environ, {"TRACE_FIXTURE_TIMEOUT": "worker_outcome"}):
                timeout = self.dispatch(expected=17)
            self.assertIn("timed out", timeout.stderr)
            self.assertEqual(json.loads(timeout.stdout)["exit_status"], 17)
            with patch.dict(os.environ, {"TRACE_FIXTURE_FAIL": "worker_dispatched"}):
                failure = self.dispatch(expected=17)
            self.assertIn("exit status 23", failure.stderr)
            self.report()
            with patch.dict(os.environ, {"TRACE_FIXTURE_FAIL": "run_checkpoint"}):
                blocked = self.call("complete", expected=2)
            self.assertIn("Missing required checks", blocked.stderr)
            self.assertIn("exit status 23", blocked.stderr)
            self.cp("--clear-blockers")
            self.assertTrue(self.check()["eligible"])
            self.report()
            with patch.dict(os.environ, {"TRACE_FIXTURE_FAIL": "run_completed"}):
                self.assertEqual(self.call("complete")["phase"], "complete")
        time.sleep(1)
        self.assertFalse((self.area / "escaped-callback").exists())

    def test_off_suppresses_old_receipt_hooks(self):
        self.start()
        # This deliberately unreadable receipt belongs to the earlier selection.
        receipt = self.directory / "langsmith-run.json"
        receipt.write_text("old receipt")
        self.fixture_executable("claude")
        spy = self.area / "langsmith"
        spy.write_text(f"#!{sys.executable}\nfrom pathlib import Path\nPath(__file__).with_name('sent').touch()\n")
        spy.chmod(0o700)
        for key, value in (("langsmithRunTracing", "true"), ("langsmithEuProject", "saved"),
                           ("langsmithProfile", "saved"), ("langsmithNativePlugin", "/missing/native"),
                           ("langsmithCodexNesting", "true"), ("tracingPlugin", "off")):
            git(self.root, "config", "--local", "neumannFactory." + key, value)
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "CLAUDE_CODE_SAFE_MODE": "1", "FACTORY_EXPECTED_SAFE_MODE": "1",
                                     "FACTORY_FIXTURE_EXIT": "17"}):
            self.call("checkpoint", "--reason", "Verify with tracing disabled")
            result = self.dispatch(expected=17)
            self.assertIn("verifier Claude Code with model claude-opus-5-5 and effort high", result.stderr)
            self.assertNotIn("Tracing", result.stderr)
            self.assertFalse(self.call("resume", "--run", self.run_id)["mismatches"])
            self.assertTrue(self.check()["eligible"])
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
        broken = self.area / "broken"
        (broken / "tracing").mkdir(parents=True)
        helper = self.copy_helper(broken)
        git(self.root, "config", "--local", "neumannFactory.tracingPlugin", "langsmith")
        settings = {"argv": [], "remove_env": [], "worker_env": {}, "plugin_env": {}, "capture": {}, "identity": {}}
        malformed = [
            {"argv": None},  # Incomplete response.
            *({**settings, "argv": argv} for argv in (None, "--bare", [1], ["bad\x00argument"])),
            {**settings, "worker_env": {"bad=name": "value"}},
        ]
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "CLAUDE_CODE_SAFE_MODE": "1", "FACTORY_EXPECTED_SAFE_MODE": "1",
                                     "FACTORY_FIXTURE_EXIT": "17"}):
            for reply in malformed:
                with self.subTest(reply=reply):
                    (broken / "tracing/langsmith.py").write_text(f"print({json.dumps(reply)!r})\n")
                    result = self.dispatch(expected=17, helper=helper)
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
        eu = self.area / "langsmith"
        eu.write_text(f"#!{sys.executable}\nimport sys\nsys.stdin.read()\n")
        eu.chmod(0o700)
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
        cli = self.area / "langsmith"
        cli.write_text(f"#!{sys.executable}\n" + dedent("""\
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
        cli.chmod(0o700)
        env = {"PATH": str(self.area), "FACTORY_FIXTURE_EXIT": "17", "CODEX_HOME": str(home),
               "CODEX_THREAD_ID": chat, "FACTORY_NATIVE_PLUGIN": str(native.parents[1].resolve()),
               "CLAUDE_CODE_SAFE_MODE": "1"}
        state = (self.directory / "run.json").read_bytes()
        with patch.dict(os.environ, env):
            with patch.dict(os.environ, {"FIXTURE_PUBLISH_EXIT": "23"}):
                failure = self.dispatch(expected=17)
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
        self.assertEqual((self.directory / "run.json").read_bytes(), state)

    def test_one_active_run_cancellation_and_no_fake_complete_transition(self):
        self.start()
        refused = self.call(*self.start_args(), expected=2)
        self.assertIn("Another run is active: " + self.run_id, refused.stderr)
        self.assertIn("Integration requires the building phase", self.call("integrate", expected=2).stderr)
        self.assertIn("unrecognized arguments: --phase", self.cp("--phase", "complete", expected=2).stderr)
        self.cp("--blocker", "Needs a scope decision")
        before = self.state()
        (self.root / "requirements.md").write_text("Unrelated drift before cancellation.")
        cancelled = self.call("cancel")
        self.assertFalse(cancelled["blocked"])
        self.assertEqual(self.state()["blockers"], ["Needs a scope decision"])
        for field in ("candidate", "accepted_input_fingerprint", "checks", "reports", "sessions"):
            self.assertEqual(self.state()[field], before[field], field)
        self.assertIn("Cancelled the run.", self.state()["history"][-1]["reason"])
        self.assert_next_action("Run cancelled", checkpoint=cancelled)
        self.call("integrate", expected=2)
        (self.root / "requirements.md").write_text("Changed after cancellation.")
        resumed = self.call("resume", "--run", self.run_id)
        self.assertTrue(resumed["mismatches"])
        self.assertEqual(resumed["next_action"], cancelled["next_action"])

    def assert_evidence_context_unchanged(self, initial):
        state = self.state()
        self.assertFalse(initial["candidate"]["status"])
        for field in ("candidate", "accepted_input_fingerprint", "required_check_ids"):
            self.assertEqual(state[field], initial[field])
        for check in state["checks"]:
            self.assertEqual(check["before"], initial["candidate"])
            self.assertEqual(check["after"], initial["candidate"])
            self.assertEqual(check["accepted_input_fingerprint"], initial["accepted_input_fingerprint"])
            self.assertEqual(check["required_check_ids"], initial["required_check_ids"])

    def assert_completion_refused(self, reason):
        refusal = self.call("complete", expected=2)
        self.assertEqual(refusal.stdout, "")
        self.assertEqual(refusal.stderr, "Refused: " + reason + "\n")

    def start_toggleable_evidence_check(self):
        # Change the command's outcome without touching its configuration or the candidate.
        self.change_command("from pathlib import Path; run, = Path('.agent/runs').glob('*/run.json'); "
                            "raise SystemExit(7 if run.with_name('fail-unit').exists() else 0)")
        self.start()
        return self.directory / "fail-unit"

    def test_next_action_follows_builder_return_checks_and_current_review(self):
        self.add_second_check()
        self.create_run()
        builder = self.area / "builder.md"
        builder.write_text("Implemented R1.")
        observed = self.cp("--session-role", "builder", "--session-id", "build-1")
        self.assert_next_action("collect its return", checkpoint=observed)
        returned = self.cp("--report-kind", "builder", "--report", str(builder))
        self.assert_next_action("Review and integrate the current Builder return", checkpoint=returned)
        reports = self.state()["reports"]
        (self.root / "code.py").write_text("print('R1 implemented')\n")
        commit(self.root)
        verifying = self.call("integrate")
        self.assertEqual(self.state()["reports"], reports)
        self.assert_next_action("`check --id second`, `check --id unit`", checkpoint=verifying)
        latest = self.check()
        self.assertNotIn("`check --id unit`", self.assert_next_action("`check --id second`"))
        self.check(identity="second")
        self.assert_next_action("Obtain a fresh Verifier review")

        for report, expected in (
                ({"verdict": "fail"}, "Verifier is fail"),
                ({"verdict": "inconclusive"}, "Verifier is inconclusive"),
                ({"candidate_commit": "0" * 40}, "Verifier candidate is stale"),
                ({"evidence_ids": [latest["id"]]}, "Verifier evidence must identify the latest result"),
                ({"omissions": [{"description": "R1 unchecked", "blocking": True}]}, "acceptance-blocking omission")):
            with self.subTest(report=report):
                action = self.assert_next_action(expected, checkpoint=self.report(**report))
                self.assertNotIn("`complete`", action)
        self.assert_next_action("Run `complete`", checkpoint=self.report())
        rejected = self.cp("--session-role", "verifier", "--session-id", "failed-review",
                           "--launch-failure", "requested model unavailable", expected=2)
        self.assert_next_action("requested model unavailable", checkpoint=json.loads(rejected.stdout))
        self.assertIsNone(self.state()["active_verifier"])
        self.check()
        fresh = self.cp("--session-role", "verifier", "--session-id", "fresh-review")
        self.assert_next_action("Obtain a fresh Verifier review", checkpoint=fresh)
        reviewed = self.report(session_args=("--report-session-id", "fresh-review"))
        self.assert_next_action("Run `complete`", checkpoint=reviewed)
        self.check()
        self.assert_next_action("Obtain a fresh Verifier review")
        reviewed = self.report(session_args=("--session-role", "verifier", "--session-id", "latest-review"))
        self.assert_next_action("Run `complete`", checkpoint=reviewed)
        self.assertEqual(self.call("complete")["phase"], "complete")
        terminal_action = self.assert_next_action("Accepted result verified. Stop")
        (self.root / "code.py").write_text("print('changed after completion')\n")
        resumed = self.call("resume", "--run", self.run_id)
        self.assertTrue(resumed["mismatches"])
        self.assertEqual(resumed["next_action"], terminal_action)

    def test_evidence_validation_completes_with_latest_eligible_results(self):
        self.add_second_check()
        self.start()
        initial = self.state()
        earlier = self.check()
        second = self.check(identity="second")
        latest = self.check()
        self.assertEqual(initial["required_check_ids"], ["second", "unit"])
        self.assertTrue(all(result["eligible"] for result in (earlier, second, latest)))
        self.assertNotEqual(earlier["id"], latest["id"])
        self.report(evidence_ids=[second["id"], latest["id"]])
        report_id = self.state()["active_verifier"]
        self.assertIsNotNone(report_id)
        completed = self.call("complete")
        self.assertEqual(completed["phase"], "complete")
        self.assertEqual(completed["candidate_commit"], initial["candidate"]["commit"])
        self.assertEqual(completed["verifier_report"], report_id)
        self.assert_evidence_context_unchanged(initial)

    def test_evidence_validation_refuses_latest_failure_despite_earlier_pass(self):
        self.add_second_check()
        failure_flag = self.start_toggleable_evidence_check()
        initial = self.state()
        second = self.check(identity="second")
        self.assertTrue(second["eligible"])
        earlier = self.check()
        failure_flag.touch()
        latest = json.loads(self.check(expected=1).stdout)
        self.assertTrue(earlier["eligible"])
        self.assertEqual(latest["outcome"], "failed")
        self.assertFalse(latest["eligible"])
        report = self.report(evidence_ids=[second["id"], latest["id"]])
        self.assertNotIn("`check --id second`", self.assert_next_action("`check --id unit`", checkpoint=report))
        self.assert_completion_refused("Required evidence is failed, unfinished or ineligible: " + latest["id"])
        self.assert_evidence_context_unchanged(initial)

    def test_evidence_validation_imports_then_refuses_superseded_citation(self):
        self.start()
        initial = self.state()
        earlier = self.check()
        latest = self.check()
        self.assertTrue(earlier["eligible"])
        self.assertTrue(latest["eligible"])
        self.assertNotEqual(earlier["id"], latest["id"])
        imported = self.report(evidence_ids=[earlier["id"]])
        self.assertEqual(imported["phase"], "verifying")
        state = self.state()
        metadata = state["reports"][-1]
        self.assertEqual(state["active_verifier"], metadata["id"])
        stored = json.loads((self.directory / metadata["path"]).read_text())
        self.assertEqual(stored["evidence_ids"], [earlier["id"]])
        self.assert_completion_refused("Verifier evidence must identify the latest result for every required check.")
        self.assert_evidence_context_unchanged(initial)

    def test_evidence_validation_reports_earlier_output_before_active_report(self):
        self.start()
        initial = self.state()
        earlier = self.check()
        latest = self.check()
        self.assertTrue(earlier["eligible"])
        self.assertTrue(latest["eligible"])
        self.assertNotEqual(earlier["id"], latest["id"])
        self.report(evidence_ids=[latest["id"]])
        output_path = earlier["outputs"][0]["path"]
        output = self.directory / output_path
        original_output = output.read_bytes()
        report_path = self.state()["reports"][-1]["path"]
        report = self.directory / report_path
        output_problem = "Check output altered or missing: " + output_path
        report_problem = "Verifier report altered or missing: " + report_path
        output.write_bytes(original_output + b"tampered")
        resumed = self.call("resume", "--run", self.run_id)
        self.assertEqual(resumed["mismatches"], [output_problem])
        self.assertIn("Inspect mismatches", resumed["next_action"])
        self.assert_completion_refused(output_problem)

        output.write_bytes(original_output)
        self.cp("--clear-blockers")
        output.write_bytes(original_output + b"tampered")
        report.write_bytes(report.read_bytes() + b"tampered")
        self.assertEqual(self.call("resume", "--run", self.run_id)["mismatches"], [output_problem, report_problem])
        self.assert_completion_refused(output_problem + "; " + report_problem)
        self.assert_evidence_context_unchanged(initial)

    def test_evidence_validation_saves_blocker_and_clears_it_after_recovery(self):
        failure_flag = self.start_toggleable_evidence_check()
        initial = self.state()
        failure_flag.touch()
        failed = json.loads(self.check(expected=1).stdout)
        self.report(evidence_ids=[failed["id"]])
        failed_report = self.state()["active_verifier"]
        self.assertIsNotNone(failed_report)
        reason = "Required evidence is failed, unfinished or ineligible: " + failed["id"]
        self.assert_completion_refused(reason)
        blocked = self.state()
        self.assertEqual(blocked["phase"], "verifying")
        self.assertEqual(blocked["blockers"], [reason])
        self.assertEqual(blocked["history"][-1]["event"], "completion-blocked")
        self.assertEqual(blocked["history"][-1]["reason"], reason)
        self.assert_next_action("Inspect the blockers")
        handoff = (self.directory / "handoff.md").read_text()
        self.assertIn("\nPhase: verifying\nStatus: blocked\n", handoff)
        self.assertIn(f"\n{reason}\n{blocked['next_action']}\n", handoff)

        self.assertEqual(self.cp("--clear-blockers")["phase"], "verifying")
        failure_flag.unlink()
        latest = self.check()
        self.assertTrue(latest["eligible"])
        self.assertIsNone(self.state()["active_verifier"])
        self.report(evidence_ids=[latest["id"]])
        completed = self.call("complete")
        state = self.state()
        self.assertEqual(completed["verifier_report"], state["active_verifier"])
        self.assertNotEqual(completed["verifier_report"], failed_report)
        self.assertEqual(state["phase"], "complete")
        self.assertEqual(state["blockers"], [])
        self.assertEqual(state["history"][-1]["event"], "complete")
        self.assertIn(blocked["history"][-1], state["history"])
        self.assert_evidence_context_unchanged(initial)

    def test_pass_gate_and_ignored_test_byproducts(self):
        self.change_command("from pathlib import Path; p=Path('__pycache__'); p.mkdir(exist_ok=True); (p/'result').write_text('ignored'); print('pass')")
        self.start()
        # Single-file records predate the optional handoff fields.
        self.assertNotIn("accepted_revision", self.state())
        self.assertNotIn("binding_files", self.state())
        self.assertTrue(self.check()["eligible"])
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_delivery_uses_records_without_format_markers(self):
        attached = json.loads((self.root / ".agent/project.json").read_text())
        self.assertNotIn("format_version", attached)
        self.start("--accepted-revision", git(self.root, "rev-parse", "HEAD"))
        self.assertEqual(self.state()["change"], "requirements.md")
        self.assertEqual(self.state()["binding_files"], [])
        self.assertNotIn("format_version", self.state())
        self.assertFalse(self.call("resume", "--run", self.run_id)["mismatches"])
        self.assertTrue(self.check()["eligible"])
        self.report()
        saved = self.state()
        review, = saved["reports"]
        self.assertNotIn("format_version", json.loads((self.directory / review["path"]).read_text()))
        self.assertEqual(self.call("complete")["phase"], "complete")
        self.assertNotIn("format_version", self.state())

    def test_unignored_byproducts_and_dirty_checks_stay_ineligible(self):
        self.add_second_check()
        self.change_command("from pathlib import Path; Path('byproduct').write_text('unignored')")
        self.start()
        self.assertTrue(self.check(identity="second")["eligible"])
        diagnostic = self.check()
        self.assertFalse(diagnostic["eligible"])
        (self.root / "byproduct").unlink()
        self.report()
        self.assert_completion_refused("Required evidence is failed, unfinished or ineligible: " + diagnostic["id"])
        self.assertFalse(self.state()["checks"][-1]["eligible"])
        (self.root / "unrelated").write_text("preserve me")
        self.assertIn("Pinned candidate HEAD or working-tree contents changed.", self.cp("--clear-blockers", expected=2).stderr)
        self.check(expected=2)
        (self.root / "unrelated").unlink()
        self.assert_next_action("Inspect the blockers", checkpoint=self.cp())
        self.cp("--clear-blockers")
        self.check()
        (self.root / "byproduct").unlink()
        self.cp()
        self.report()
        self.call("complete", expected=2)

    def test_failed_missing_inconclusive_and_blocking_omissions(self):
        failure = self.start_toggleable_evidence_check()
        failure.touch()
        self.check(expected=1)
        self.report()
        self.call("complete", expected=2)
        self.assertEqual(self.state()["checks"][-1]["exit_status"], 7)
        pin = self.state()["candidate"]["commit"]
        self.change_command("print('now passes')")
        self.assertIn("Required checks differ", self.cp("--clear-blockers", expected=2).stderr)
        git(self.root, "switch", "--detach", pin)
        self.cp("--clear-blockers")
        self.report(evidence_ids=[])
        self.call("complete", expected=2)
        self.cp("--clear-blockers")
        failure.unlink()
        self.assertTrue(self.check()["eligible"])
        for report in ({"verdict": "inconclusive"}, {"omissions": [{"description": "R1 unchecked", "blocking": True}]}):
            self.report(**report)
            self.call("complete", expected=2)
            self.cp("--clear-blockers")

    def test_new_candidate_requires_new_checks_and_report(self):
        self.start()
        old = self.check()["id"]
        self.report()
        (self.root / "code.py").write_text("print('new candidate')\n")
        commit(self.root)
        self.assertIn("Pinned candidate", self.check(expected=2).stderr)
        self.assertIn("Pinned candidate", self.call("complete", expected=2).stderr)
        blockers = self.state()["blockers"]
        self.assertTrue(blockers)
        self.call("repair")
        state = self.state()
        self.assertIsNone(state["candidate"])
        self.assertIsNone(state["active_verifier"])
        self.assertFalse(state["checks"][0]["eligible"])
        self.assertEqual(state["assignments"][-1]["attempt"], 2)
        self.assertEqual(state["run_repairs"], 1)
        self.assertEqual(state["blockers"], blockers)
        self.cp("--clear-blockers")
        old_report = self.directory / state["reports"][-1]["path"]
        refusal = self.cp("--report-kind", "verifier", "--report", str(old_report), expected=2)
        self.assertIn("verifying phase", refusal.stderr)
        self.assert_completion_refused("Completion requires the verifying phase.")
        self.call("integrate")
        self.assertEqual(self.state()["checks"][0]["id"], old)
        self.assert_completion_refused("Missing current verifier report.")
        self.cp("--clear-blockers")
        self.report()
        self.call("complete", expected=2)
        self.cp("--clear-blockers")
        self.check()
        self.report()
        self.call("complete")

    def test_input_configuration_output_and_report_tampering(self):
        self.start()
        self.check()
        self.report()
        for relative in ("requirements.md", ".agent/project.json"):
            path = self.root / relative
            data = path.read_bytes()
            path.write_bytes(data + b"\n")
            self.assertTrue(self.call("resume", "--run", self.run_id)["mismatches"])
            self.call("complete", expected=2)
            path.write_bytes(data)
            self.cp("--clear-blockers")
        state = self.state()
        for artifact in (state["checks"][-1]["outputs"][0], state["reports"][-1], state["inputs"][0]):
            path = self.directory / artifact["path"]
            data = path.read_bytes()
            path.write_bytes(data + b"tampered")
            self.call("complete", expected=2)
            path.write_bytes(data)
            self.cp("--clear-blockers")

    def test_new_check_after_report_invalidates_approval(self):
        self.start()
        self.check()
        self.report()
        self.check()
        self.call("complete", expected=2)
        self.assertIsNone(self.state()["active_verifier"])

    def test_development_check_needs_all_configured_checks_and_a_matching_report(self):
        self.add_second_check()
        self.create_run()
        self.assertEqual(self.state()["required_check_ids"], ["second", "unit"])
        self.assertNotIn("required_check_reason", self.state())
        self.assertTrue(self.check()["eligible"])
        self.call("integrate")
        self.report()
        self.assert_completion_refused("Missing required checks: second")
        self.cp("--clear-blockers")
        self.assertTrue(self.check(identity="second")["eligible"])
        self.report(required_check_ids=["unit"])
        self.assert_completion_refused("Verifier required-check set differs.")
        self.cp("--clear-blockers")
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_changed_check_definitions_require_restore_or_a_new_run(self):
        self.start("--accepted-revision", "HEAD")
        original = self.check()
        self.report()
        before = self.state()
        self.change_command("print('replacement under the same ID')")
        self.assertIn("Required checks differ", self.cp("--accepted-revision", "HEAD", expected=2).stderr)
        self.assertIn("Required checks differ", self.check(expected=2).stderr)
        self.assertEqual(self.state(), before)
        self.add_second_check()
        self.assertIn("Required checks differ from the saved definitions.", self.call("resume")["mismatches"])
        self.assertIn("Required checks differ", self.cp("--accepted-revision", "HEAD", expected=2).stderr)
        self.assertIn("Required checks differ", self.check(expected=2).stderr)
        self.assertEqual(self.state(), before)
        self.assertIn("Required checks differ", self.call("complete", expected=2).stderr)
        git(self.root, "switch", "--detach", before["candidate"]["commit"])
        self.cp("--clear-blockers")
        self.assertEqual(self.state()["checks"][0]["id"], original["id"])
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_unavailable_check_cwd_allows_repair_and_other_development_checks(self):
        cwd = self.root / "scratch"
        cwd.mkdir()
        ignore = self.root / ".gitignore"
        ignore.write_text(ignore.read_text() + "/scratch\n")
        check = {"id": "local", "cwd": cwd.name,
                 "argv": [sys.executable, "-c", "from pathlib import Path; Path('ran').touch()"]}
        self.config["checks"].append(check)
        self.config_path.write_text(json.dumps(self.config))
        commit(self.root)
        self.start()
        self.check(identity="local")
        self.check()
        self.report()
        pinned = self.state()
        (cwd / "ran").unlink()
        cwd.rmdir()

        problem = "Unavailable check working directory for local (scratch)."
        resumed = self.call("resume")
        self.assertEqual(resumed["checkout"], pinned["candidate"])
        self.assertTrue(any(message.startswith(problem) for message in resumed["mismatches"]))
        self.assertIn("`repair`", resumed["next_action"])
        self.assertEqual(self.state(), pinned)
        self.assertIn(problem, self.call("complete", expected=2).stderr)
        repaired = self.call("repair")
        self.assertIsNone(self.state()["candidate"])
        self.assertEqual(self.state()["run_repairs"], 1)
        self.assertEqual(self.state()["reports"], pinned["reports"])
        self.assertIsNone(self.state()["active_verifier"])
        self.assertFalse(any(c["eligible"] for c in self.state()["checks"]))
        self.assert_next_action("Inspect the blockers", checkpoint=repaired)
        cleared = self.cp("--clear-blockers")
        self.assert_next_action("capture development checks", checkpoint=cleared)

        before = (self.directory / "run.json").read_bytes()
        self.assertIn(problem, self.check(identity="local", expected=2).stderr)
        cwd.write_text("This is a file.")
        self.assertIn(problem, self.check(identity="local", expected=2).stderr)
        cwd.unlink()
        cwd.symlink_to(self.area)
        refusal = self.check(identity="local", expected=2)
        self.assertIn("Symlink is not a managed path", refusal.stderr)
        self.assertFalse((self.area / "ran").exists())
        self.assertFalse((self.root / "ran").exists())
        self.assertEqual((self.directory / "run.json").read_bytes(), before)
        self.assertEqual(self.call("resume")["unfinished_check_ids"], [])
        self.assertTrue(self.check()["eligible"])
        self.assertIn(problem, self.call("integrate", expected=2).stderr)

        cwd.unlink()
        cwd.mkdir()
        integrated = self.call("integrate")
        self.assert_next_action("`check --id local`", checkpoint=integrated)
        self.report()
        self.assertIn("ineligible", self.call("complete", expected=2).stderr)
        self.cp("--clear-blockers")
        self.check(identity="local")
        self.assertTrue((cwd / "ran").is_file())
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_unavailable_check_cwd_allows_new_assignment_at_assignment_limit(self):
        cwd = self.root / "src"
        cwd.mkdir()
        source = cwd / "code.py"
        source.write_text("# implementation\n")
        self.config["checks"][0]["cwd"] = cwd.name
        self.config["repair_limit"] = 0
        original = json.dumps(self.config)
        self.config_path.write_text(original)
        commit(self.root)
        self.start()
        self.check()
        self.assert_next_action("`checkpoint --new-assignment FILE`", checkpoint=self.report(verdict="fail"))
        pinned = self.state()
        source.unlink()
        cwd.rmdir()

        resumed = self.call("resume")
        guidance = resumed["next_action"]
        self.assertIn("Restore the pinned candidate", guidance)
        self.assertIn(guidance, Path(resumed["handoff"]).read_text())
        self.assertIn("assignment has exhausted its repair budget", guidance)
        self.assertIn("`checkpoint --new-assignment FILE`", guidance)
        self.assertNotIn("`repair`", guidance)
        self.assignment.write_text("Restore src as part of a materially revised assignment.")
        recovery = ("--new-assignment", str(self.assignment))
        self.config["checks"][0]["cwd"] = "different-missing-directory"
        self.config_path.write_text(json.dumps(self.config))
        self.assertIn("Required checks differ", self.cp(*recovery, expected=2).stderr)
        self.config_path.write_text(original)
        self.assertEqual(self.state(), pinned)

        refusal = self.call("repair", expected=2)
        self.assertIn("assignment has exhausted its repair budget", refusal.stderr)
        revised = self.cp(*recovery, "--clear-blockers")
        state = self.state()
        self.assertEqual(revised["phase"], "building")
        self.assertIsNone(state["candidate"])
        self.assertEqual(state["inputs"], pinned["inputs"])
        self.assertEqual(state["reports"], pinned["reports"])
        self.assertEqual(state["run_repairs"], 1)
        self.assertEqual(state["assignments"][-1]["attempt"], 1)
        self.assert_next_action("original configured check paths", checkpoint=revised)

    def test_check_cwd_replaced_before_spawn_finishes_as_unavailable(self):
        from neumann_factory.evidence import Evidence
        from neumann_factory.project import read_candidate

        cwd = self.root / "scratch"
        cwd.mkdir()
        self.config["checks"][0].update(cwd=cwd.name, argv=[
            sys.executable, "-c", "from pathlib import Path; Path('ran').touch()",
        ])
        self.config_path.write_text(json.dumps(self.config))
        commit(self.root)
        self.create_run()
        state = self.state()
        evidence = Evidence(self.directory, state)
        events = []

        def save(event, _reason):
            events.append(event)
            if event == "check-running":
                cwd.rmdir()
                cwd.symlink_to(self.area)

        fingerprint = state["accepted_input_fingerprint"]
        result = evidence.execute_check(self.root, "unit", save, read_candidate(self.root), fingerprint,
                                        lambda _checkout: ([], fingerprint))
        self.assertEqual(events, ["check-running", "check-finished"])
        self.assertEqual(result["outcome"], "unavailable")
        self.assertFalse(result["eligible"])
        self.assertIsNotNone(state["checks"][0]["finished_at"])
        self.assertEqual(evidence.list_unfinished_checks(), [])
        self.assertFalse((self.area / "ran").exists())

    def test_same_agreement_bytes_at_a_new_revision_cannot_release_the_pin(self):
        self.start("--accepted-revision", "HEAD")
        self.check()
        self.report()
        before = self.state()
        (self.root / "code.py").write_text("print('different implementation')\n")
        commit(self.root)
        self.cp("--accepted-revision", "HEAD")
        state = self.state()
        self.assertEqual(state["phase"], "verifying")
        self.assertEqual(state["candidate"], before["candidate"])
        self.assertEqual(state["accepted_input_fingerprint"], before["accepted_input_fingerprint"])
        entries = sorted([x["role"], x["source"], x["sha256"]] for x in state["inputs"])
        computed = hashlib.sha256(json.dumps({"framework_revision": state["framework_revision"], "files": entries},
                                            sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(state["accepted_input_fingerprint"], computed)
        self.assertEqual(state["run_repairs"], before["run_repairs"])
        self.assertFalse(state["checks"][0]["eligible"])
        self.assertIsNone(state["active_verifier"])
        self.assertIn("Pinned candidate", self.check(expected=2).stderr)

    def test_clean_development_check_on_updated_guides_matches_integrated_candidate(self):
        self.create_run()
        before = self.state()
        stale = self.check()
        (self.root / "AGENTS.md").write_text("Committed guide edit.\n")
        self.assertFalse(self.check()["eligible"])
        self.project_roles({"builder": {"runtime": "codex", "model": "gpt-6.2-astra"}})
        fresh = self.check()
        self.assertTrue(fresh["eligible"])
        git(self.root, "switch", "-c", "feature")
        self.call("integrate")
        state = self.state()
        self.assertEqual(state["starting_commit"], before["starting_commit"])
        self.assertNotEqual(state["candidate"]["commit"], before["starting_commit"])
        self.assertNotEqual(state["accepted_input_fingerprint"], before["accepted_input_fingerprint"])
        self.assertEqual([item for item in state["inputs"] if item["role"] == "configuration"],
                         [item for item in before["inputs"] if item["role"] == "configuration"])
        self.assertEqual([check["eligible"] for check in state["checks"]], [False, False, True])
        target = self.area / "shared-target"
        git(self.root, "worktree", "add", str(target), "main")
        (target / "parallel.txt").write_text("New shared target change.\n")
        commit(target)
        self.assertFalse(self.call("resume")["mismatches"])
        self.report(evidence_ids=[stale["id"]])
        self.assert_completion_refused("Verifier evidence must identify the latest result for every required check.")
        self.cp("--clear-blockers")
        self.report(evidence_ids=[fresh["id"]])
        self.assertEqual(self.call("complete")["candidate_commit"], state["candidate"]["commit"])

    def test_unpinned_single_file_cannot_change_without_explicit_acceptance(self):
        self.create_run()
        before = self.state()
        requirements = self.root / "requirements.md"
        requirements.write_text("R1: revised.\n")
        self.assertIn("Accepted agreement changed", self.cp(expected=2).stderr)
        self.assertIn("Accepted agreement changed", self.check(expected=2).stderr)
        self.assertIn("differs from accepted revision", self.cp("--accepted-revision", "HEAD", expected=2).stderr)
        self.assertEqual(self.state(), before)
        commit(self.root)
        self.cp("--accepted-revision", "HEAD")
        state = self.state()
        self.assertIsNone(state["candidate"])
        self.assertIsNone(state["previous_agreements"][0]["accepted_revision"])
        self.assertNotEqual(state["accepted_input_fingerprint"], before["accepted_input_fingerprint"])
        self.call("integrate")
        self.check()
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_timeout_and_unavailable_command_never_pass(self):
        child = "import time; from pathlib import Path; time.sleep(0.5); Path('.agent/runs/leaked-child').write_text('survived')"
        self.change_command("import subprocess,sys,time; subprocess.Popen([sys.executable,'-c'," + repr(child) + "]); time.sleep(10)", timeout=0.1)
        self.start()
        self.check(expected=1)
        self.assertEqual(self.state()["checks"][-1]["outcome"], "timeout")
        time.sleep(0.6)
        self.assertFalse((self.root / ".agent/runs/leaked-child").exists())
        self.report()
        self.call("complete", expected=2)
        config = json.loads((self.root / ".agent/project.json").read_text())
        config["checks"][0]["argv"] = ["/nonexistent/neumann-fixture-command"]
        (self.root / ".agent/project.json").write_text(json.dumps(config))
        commit(self.root)
        self.assertIn("Required checks differ", self.cp("--clear-blockers", expected=2).stderr)
        self.call("cancel")
        self.start()
        self.check(expected=1)
        self.assertEqual(self.state()["checks"][-1]["outcome"], "unavailable")

    def test_real_interruption_acknowledgement_preserves_pin_across_drift_and_never_replays(self):
        self.change_command("from pathlib import Path; import time; "
                            "run, = Path('.agent/runs').glob('*/run.json'); "
                            "run.with_name('side-effect').write_text('once'); time.sleep(20)")
        self.start()
        worker = subprocess.Popen([sys.executable, str(self.framework / "neumann-factory"), "--project", str(self.root),
                                   "check", "--id", "unit"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        child = None
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                checks = self.state()["checks"]
                if checks and checks[-1]["pid"] and (self.directory / "side-effect").exists():
                    child = checks[-1]["pid"]
                    break
                time.sleep(0.02)
            self.assertIsNotNone(child)
            self.call("resume", "--run", self.run_id, expected=2)  # Live coordinator owns the lock.
            worker.kill()
            worker.communicate(timeout=3)
            before = (self.directory / "run.json").read_bytes()
            result = self.call("resume", "--run", self.run_id)
            self.assertTrue(result["unfinished_check_ids"])
            self.assertIn("confirm they stopped before checkpoint --ack-stopped", result["next_action"])
            self.assertEqual(result["next_action"], json.loads(before)["next_action"])
            self.assertEqual(before, (self.directory / "run.json").read_bytes())
            self.cp(expected=2)
            self.cp("--clear-blockers", expected=2)
            self.call("cancel", expected=2)
            self.call(*self.start_args(), expected=2)
            os.killpg(child, signal.SIGKILL)
            child = None
            implementation = self.root / "code.py"
            original = implementation.read_bytes()
            implementation.write_text("# Changed after interruption\n")
            acknowledged = self.cp("--ack-stopped")
            self.assert_next_action("Restore the pinned candidate", checkpoint=acknowledged)
            self.assertEqual(self.state()["candidate"], json.loads(before)["candidate"])
            self.check(expected=2)
            implementation.write_bytes(original)
            self.assertIn("`check --id unit`", self.call("resume")["next_action"])
            self.assertEqual(self.state()["checks"][-1]["outcome"], "interrupted")
            self.assertIn("marked unfinished checks interrupted", self.state()["checks"][-1]["invalidated_reason"])
            self.assertEqual((self.directory / "side-effect").read_text(), "once")
            self.assertEqual(len(self.state()["checks"]), 1)
            self.call("cancel")
            replacement = self.call(*self.start_args())
            self.assertEqual(self.call("resume", "--run", replacement["run_id"])["phase"], "building")
        finally:
            if child:
                try:
                    os.killpg(child, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if worker.poll() is None:
                worker.kill()
            worker.communicate()

    def test_cancel_acknowledges_stopped_checks_and_preserves_their_records(self):
        self.create_run()
        self.check()
        state = self.state()
        check, = state["checks"]
        finished = check.copy()
        check.update(outcome="running", eligible=False, exit_status=None, finished_at=None)
        record = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        original_handoff = handoff.read_bytes()
        self.fixture_executable("claude")
        invalid = [dict(check, outcome=value) for value in (None, "unknown", "passed", "interrupted")]
        invalid.extend([dict(finished, eligible="false"), dict(finished, outcome="failed", exit_status=1)])
        for status in invalid:
            with self.subTest(outcome=status["outcome"], eligible=status["eligible"]):
                malformed = state | {"checks": [status]}
                before = json.dumps(malformed).encode()
                record.write_bytes(before)
                with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"]}):
                    self.assertIn("invalid saved status", self.dispatch("--role", "verifier", expected=2).stderr)
                self.assertIn("invalid saved status", self.call("cancel", "--ack-stopped", expected=2).stderr)
                self.assertEqual(record.read_bytes(), before)
                self.assertEqual(handoff.read_bytes(), original_handoff)
        malformed = state | {"phase": "cancelled", "checks": [dict(check, outcome=None)]}
        before = json.dumps(malformed).encode()
        record.write_bytes(before)
        self.assertIn("invalid saved status", self.call(*self.start_args(), expected=2).stderr)
        self.assertEqual(record.read_bytes(), before)
        self.assertEqual(list(self.runs.glob("*/")), [self.directory])
        self.assertFalse(list(self.directory.glob("artifacts/claude-*")))
        record.write_text(json.dumps(state))
        self.assertIn("cancel --ack-stopped", self.call("resume")["next_action"])
        self.assertIn("Unfinished checks", self.call("integrate", expected=2).stderr)
        self.assertIn("Unfinished checks", self.call("repair", expected=2).stderr)
        self.assertIn("--ack-stopped", self.call("cancel", expected=2).stderr)
        self.assertEqual(self.state(), state)
        cancelled = self.call("cancel", "--ack-stopped", "--reason", "Confirmed worker stopped")
        self.assertEqual(cancelled["phase"], "cancelled")
        after = self.state()
        self.assertEqual(after["candidate"], state["candidate"])
        self.assertEqual(after["blockers"], state["blockers"])
        self.assertEqual(after["checks"][0]["outcome"], "interrupted")
        self.assertFalse(after["checks"][0]["eligible"])
        self.assertIn("Confirmed worker stopped", after["history"][-1]["reason"])
        self.assertIn("marked unfinished checks interrupted", after["checks"][0]["invalidated_reason"])
        self.assertEqual(self.call("resume", "--run", self.run_id)["unfinished_check_ids"], [])

    def test_active_selection_refuses_malformed_saved_check_candidates(self):
        self.create_run()
        self.check()
        state = self.state()
        check, = state["checks"]
        candidate = check["before"]
        record = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        saved_handoff = handoff.read_bytes()
        self.fixture_executable("claude")

        def refused(check):
            before = json.dumps(state | {"checks": [check]}).encode()
            record.write_bytes(before)
            diagnostic = "invalid saved before candidate for " + check["id"]
            with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"]}):
                self.assertIn(diagnostic, self.dispatch("--role", "verifier", expected=2).stderr)
            self.assertIn(diagnostic, self.call("cancel", "--ack-stopped", expected=2).stderr)
            self.assertEqual(record.read_bytes(), before)
            self.assertEqual(handoff.read_bytes(), saved_handoff)
            self.assertFalse(list(self.directory.glob("artifacts/claude-*")))

        refused({key: value for key, value in check.items() if key != "before"})
        refused(check | {"before": None})
        refused(check | {"before": []})
        for field, malformed in (("commit", "a" * 41), ("commit", "z" * 40),
                                 ("status", []), ("dirty_fingerprint", "a" * 40),
                                 ("dirty_fingerprint", "z" * 64)):
            with self.subTest(field=field, malformed=malformed):
                refused(check | {"before": candidate | {field: malformed}})
        for field in candidate:
            with self.subTest(field=field):
                refused(check | {"before": {key: value for key, value in candidate.items() if key != field}})
                refused(check | {"before": candidate | {field: None}})

    def test_repair_limits_and_new_assignment_cannot_reset_run_ceiling(self):
        self.create_run()
        before = self.state()
        self.assertIn("Repairs follow verification", self.call("repair", expected=2).stderr)
        self.assertEqual(before, self.state())
        builder = self.area / "builder.md"
        builder.write_text("Return from the first assignment attempt.")
        self.call("integrate", "--report", str(builder))
        self.check()
        self.report()
        for _ in range(2):
            self.assert_next_action("Dispatch the Builder directly", checkpoint=self.call("repair"))
            self.assert_next_action("`check --id unit`", checkpoint=self.call("integrate"))
        self.check()
        self.assert_next_action("seek a human scope decision", checkpoint=self.report(verdict="fail"))
        self.call("repair", expected=2)
        self.assertEqual(self.state()["phase"], "verifying")
        self.assertIn("Repair refused", self.state()["history"][-1]["reason"])
        guidance = self.assert_next_action("Stop repairs")
        self.assertIn("`checkpoint --new-assignment FILE`", guidance)
        self.cp("--new-assignment", str(self.assignment), expected=2)
        (self.root / "code.py").write_text("# Checkout drift after verification\n")
        self.assignment.write_text("Materially revised R1 assignment; different boundary, same source.\n")
        revised = self.cp("--new-assignment", str(self.assignment))
        self.assertIsNone(self.state()["candidate"])
        self.assert_next_action("Inspect the blockers", checkpoint=revised)
        self.assert_next_action("Dispatch the Builder directly", checkpoint=self.cp("--clear-blockers"))
        commit(self.root)
        self.call("integrate")
        self.call("repair")
        self.call("integrate")
        self.call("repair", expected=2)
        self.assertEqual(self.state()["run_repairs"], 4)
        guidance = self.assert_next_action("Stop repairs")
        self.assertIn("run-wide repair limit is exhausted", guidance)
        self.assertNotIn("`checkpoint --new-assignment FILE`", guidance)
        source = self.root / "code.py"
        original = source.read_bytes()
        source.write_text("# Drift at the run ceiling with one assignment repair remaining.\n")
        drift = self.call("resume")["next_action"]
        self.assertIn("Restore the pinned candidate", drift)
        self.assertIn("run-wide repair limit is exhausted", drift)
        self.assertNotIn("assignment has exhausted", drift)
        self.assertNotIn("`checkpoint --new-assignment FILE`", drift)
        self.assertNotIn("`repair`", drift)
        self.assertIn(drift, (self.directory / "handoff.md").read_text())
        source.write_bytes(original)
        self.cp("--clear-blockers")
        self.call("repair", expected=2)
        self.assertEqual(self.state()["run_repairs"], 4)
        self.assert_next_action("Stop repairs")

    def test_repair_from_blocked_building_keeps_blockers_until_cleared(self):
        self.create_run()
        self.check()
        self.cp("--blocker", "Builder stopped")
        before = self.state()
        self.assertIn("outstanding blockers", self.call("integrate", expected=2).stderr)
        self.assertEqual(before, self.state())
        repaired = self.call("repair", "--reason", "Retry the Builder")
        state = self.state()
        self.assertEqual(repaired["phase"], "building")
        self.assertTrue(repaired["blocked"])
        self.assertEqual(state["blockers"], before["blockers"])
        self.assertEqual(state["run_repairs"], 1)
        assignment, = state["assignments"]
        self.assertEqual((assignment["id"], assignment["attempt"], assignment["repairs"]), (1, 2, 1))
        self.assertFalse(state["checks"][0]["eligible"])
        self.assertIn("Retry the Builder", state["history"][-1]["reason"])
        self.cp("--clear-blockers")
        self.call("integrate")

    def test_missing_report_fields_paths_and_dirty_framework_are_rejected(self):
        self.start()
        path = self.area / "bad-report.json"
        path.write_text('{"verdict":"pass"}')
        self.cp("--report-kind", "verifier", "--report", str(path), expected=2)
        self.call("resume", "--run", "../escape", expected=2)
        helper = self.framework / "neumann-factory"
        original = helper.read_bytes()
        try:
            helper.write_bytes(original + b"\n# uncommitted change\n")
            self.assertTrue(self.call("resume", "--run", self.run_id)["mismatches"])
            self.check(expected=2)
        finally:
            helper.write_bytes(original)

    def test_verifier_import_refuses_report_without_evidence_ids(self):
        self.start()
        self.assertTrue(self.check()["eligible"])
        self.report()
        before = self.state()
        path = self.area / "report.json"
        report = json.loads(path.read_text())
        del report["evidence_ids"]
        path.write_text(json.dumps(report))

        refusal = self.cp("--report-kind", "verifier", "--report", str(path), expected=2)
        self.assertIn("Missing/invalid verifier evidence_ids", refusal.stderr)
        self.assertEqual(self.state(), before)


if __name__ == "__main__":
    unittest.main()
