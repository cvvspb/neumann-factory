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

from neumann_factory.session import native_builder_return_id, native_review_id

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
        temp = tempfile.TemporaryDirectory(prefix="factory-definitions-")
        cls.addClassCleanup(temp.cleanup)
        area = Path(temp.name)
        cls.framework = area / "framework"
        cls.project_seed = area / "project"
        with cls.isolated_home(area / "home"):
            make_repo(cls.framework)
            for name in ("neumann-factory", "AGENTS.md"):
                shutil.copyfile(SOURCE / name, cls.framework / name)
            for folder in ("roles", "workflows", "tracing", "neumann_factory"):
                shutil.copytree(SOURCE / folder, cls.framework / folder,
                                ignore=shutil.ignore_patterns("__pycache__"))
            commit(cls.framework)

            root = cls.project_seed
            make_repo(root)
            (root / "requirements.md").write_text("R1: a bounded verified change.\n")
            (root / "AGENTS.md").write_text("Preserve unrelated work.\n")
            (root / ".gitignore").write_text("keep-this-entry\n__pycache__/\n")
            (root / "code.py").write_text("print('candidate')\n")
            config_path = root / ".agent/project.json"
            config_path.parent.mkdir()
            config = {"project_id": "fixture-one",
                      "framework_ref": git(cls.framework, "rev-parse", "HEAD"),
                      "documents": ["requirements.md"],
                      "checks": [{"id": "unit", "argv": [sys.executable, "-B", "-c", "print('captured')"]}]}
            config_path.write_text(json.dumps(config))
            # Attach a clean project once through the real CLI. Each test copies
            # the entire repository, including the Git index and object store.
            json.loads(subprocess.check_output([sys.executable, str(cls.framework / "neumann-factory"),
                                                "--project", str(root), "init"]))
            commit(root)

    @staticmethod
    def isolated_home(home):
        home.mkdir()
        env = {key: value for key, value in os.environ.items() if key not in RUNTIME_IDENTITY_ENV}
        env.pop("CLAUDE_CODE_SAFE_MODE", None)
        return patch.dict(os.environ, {**env, "HOME": str(home)}, clear=True)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="factory-risk-")
        self.addCleanup(temp.cleanup)
        self.area = Path(temp.name)
        home = self.area / "home"
        isolated = self.isolated_home(home)
        isolated.start()
        self.addCleanup(isolated.stop)
        self.user_defaults = home / ".config/neumann-factory/role-defaults.json"
        self.root = shutil.copytree(self.project_seed, self.area / "project")
        self.assignment = self.area / "assignment.md"
        self.assignment.write_text("Implement R1 in code.py; no external actions. Next: builder.\n")
        self.config_path = self.root / ".agent/project.json"
        self.config = json.loads(self.config_path.read_bytes())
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

    def assert_next_action(self, expected, *, result=None):
        record = self.directory / "run.json"
        before = record.read_bytes()
        saved = json.loads(before)["next_action"]
        self.assertIn(expected, saved)
        if result is not None:
            self.assertEqual(result["next_action"], saved)
        handoff = self.directory / "handoff.md"
        self.assertIn("\n" + saved + "\n", handoff.read_text())
        if self.state()["phase"] in {"complete", "cancelled"}:
            self.assertIn("No active run", self.call("resume", expected=2).stderr)
        else:
            self.assertEqual(self.call("resume")["next_action"], saved)
        self.assertIn("\n" + saved + "\n", handoff.read_text())
        self.assertEqual(record.read_bytes(), before)
        return saved

    def verifier_file(self, **overrides):
        state = self.state()
        latest = {c["check_id"]: c for c in state["checks"]}
        report = {"verdict": "pass", "review_id": native_review_id(state),
                  "candidate_commit": state["candidate"]["commit"],
                  "accepted_input_fingerprint": state["accepted_input_fingerprint"],
                  "required_check_ids": state["required_check_ids"],
                  "evidence_ids": [latest[k]["id"] for k in state["required_check_ids"] if k in latest],
                  "requirement_references": ["requirements.md#R1"], "omissions": []}
        report.update(overrides)
        path = self.area / "report.json"
        path.write_text(json.dumps(report))
        return path

    def builder_file(self, body, *, return_id=None):
        path = self.area / "builder.md"
        path.write_text(f"Builder return ID: {return_id or native_builder_return_id(self.state())}\n{body}")
        return path

    def captured_builder_file(self, capture):
        path = self.area / "builder.md"
        stream = (Path(capture["capture_directory"]) / "stdout.jsonl").read_bytes()
        path.write_text(json.loads(stream.splitlines()[-1])["result"])
        return path

    def report(self, *, expected=0, session_id=None, **overrides):
        path = self.verifier_file(**overrides)
        identity = ("--session-id", session_id) if session_id else ()
        return self.call("report", "verifier", str(path), *identity, expected=expected)

    def worker_env(self, **extra):
        return dict(os.environ, PATH=str(self.area) + os.pathsep + os.environ["PATH"],
                    **({"FACTORY_FIXTURE_EXIT": "0"} | extra))

    def role_file(self, roles, name="role-overrides.json"):
        path = self.area / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"roles": roles}))
        return str(path)

    def start_settings(self, overrides):
        return "--overrides", self.role_file(overrides)

    def project_roles(self, roles):
        path = self.root / ".agent/project.json"
        config = json.loads(path.read_text())
        config["roles"] = roles
        path.write_text(json.dumps(config))
        commit(self.root)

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
        source = self.call("roles", "designer")
        self.assertEqual(source["argv"], ["--model", "gpt-6.2-sol", "-c", 'model_reasoning_effort="high"'])
        shipped = source["role_settings"]
        for role in ("designer", "coordinator", "builder", "observer"):
            self.assertEqual(shipped[role], {
                "runtime": "codex", "model": "gpt-6.2-sol", "effort": "high",
                "sources": dict.fromkeys(("runtime", "model", "effort"), "shipped"),
            })
        verifier = self.call("roles", "verifier")
        self.assertEqual(verifier["argv"], ["--model", "claude-opus-5-5", "--effort", "high"])
        self.assertEqual(shipped["verifier"]["runtime"], "claude-code")
        self.role_file({
            "builder": {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "xhigh"},
            "coordinator": {"runtime": "codex", "effort": "medium"},
        }, self.user_defaults)
        self.assertEqual(self.call("roles")["role_settings"]["builder"]["effort"], "xhigh")
        self.project_roles({
            "builder": {"runtime": "codex", "model": "gpt-6-luna"},
            "verifier": {"runtime": "claude-code", "model": "claude-sonnet-5"},
        })
        role = self.call("roles")["role_settings"]["builder"]
        self.assertEqual(role, {"runtime": "codex", "model": "gpt-6-luna", "effort": "high",
                                "sources": {"runtime": "project", "model": "project", "effort": "shipped"}})
        args = self.start_settings({"builder": {"model": "gpt-6.2-astra"}})
        selection = self.call("roles", "coordinator", *args)
        self.start(*args)
        saved = self.state()["role_settings"]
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
        resolved = self.call("roles", "verifier", "--overrides", effort)
        self.assertEqual(resolved["argv"], ["--model", "gpt-6.2-sol", "-c", 'model_reasoning_effort="high"'])
        self.assertEqual(resolved["role_settings"]["builder"]["model"], "gpt-6-luna")
        self.assertEqual(resolved["role_settings"]["builder"]["effort"], "medium")
        self.assertEqual(resolved["role_settings"]["coordinator"], shipped["coordinator"])
        self.assertEqual(self.call("roles")["role_settings"]["verifier"]["runtime"], "claude-code")

    def test_role_settings_refuse_incomplete_switch_and_bad_defaults_before_launch(self):
        switch = {"runtime": "claude-code"}
        for entry, message in (
            (switch, "requires a concrete model ID"),
            (switch | {"model": "claude-opus-5-5"}, "supply an explicit effort"),
            ({"model": "opus"}, "concrete model ID"),
        ):
            with self.subTest(entry=entry):
                override = self.role_file({"builder": entry})
                result = self.call("roles", "--overrides", override, expected=2)
                self.assertIn("builder", result.stderr)
                self.assertIn(message, result.stderr)
        self.project_roles({"builder": {"model": "gpt-6-luna"}})
        self.assertIn(".builder.runtime is required", self.call("roles", expected=2).stderr)
        self.assertEqual(list(self.runs.glob("*/")), [])

    def test_user_defaults_follow_the_user_across_clones_and_freeze_at_start(self):
        clone = self.area / "another-factory"
        git(self.area, "clone", "--quiet", "--no-local", self.framework, clone)
        git(clone, "config", "--local", "neumannFactory.roleDefaultsFile", "obsolete.json")
        shipped = self.call("roles")
        self.assertFalse(self.user_defaults.parent.exists())
        self.role_file({"builder": {"runtime": "codex", "effort": "medium"}}, self.user_defaults)
        first = self.call("roles")
        self.assertEqual(first["role_settings"]["builder"], {
            "runtime": "codex", "model": "gpt-6.2-sol", "effort": "medium",
            "sources": {"runtime": "user", "model": "shipped", "effort": "user"},
        })
        self.framework = clone
        self.assertEqual(self.call("roles"), first)
        self.start()
        self.assertEqual(self.state()["role_settings"], first["role_settings"])

        self.role_file({"builder": {"runtime": "codex", "effort": "low"}}, self.user_defaults)
        handoff = self.directory / "handoff.md"
        handoff.write_text("Lookups do not regenerate this handoff.")
        updated = self.call("roles")
        self.assertEqual(self.call("roles", "builder")["role_settings"], updated["role_settings"])
        self.assertEqual(handoff.read_text(), "Lookups do not regenerate this handoff.")
        self.assertEqual(updated["role_settings"]["builder"]["effort"], "low")
        self.assertEqual(self.call("resume")["role_settings"], first["role_settings"])
        self.call("cancel")
        self.create_run()
        self.user_defaults.unlink()
        self.assertEqual(self.call("roles"), shipped)
        self.assertEqual(self.call("resume")["role_settings"], updated["role_settings"])
        self.user_defaults.write_text("{")
        self.assertEqual(self.call("resume")["role_settings"], updated["role_settings"])
        self.assertFalse(self.call("resume")["mismatches"])

    def test_invalid_user_defaults_identify_the_file_before_lookup_or_start(self):
        def refused(message):
            for command in (("roles",), self.start_args()):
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
                lookup = ("roles", role)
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
                          self.call("roles", role, expected=2).stderr)

    def test_project_defaults_to_current_worktree_and_explicit_root_wins(self):
        linked = self.area / "feature"
        git(self.root, "worktree", "add", "--detach", linked, "HEAD")
        nested = linked / "src"
        nested.mkdir()
        (nested / "task.md").write_text("Build R1 from this worktree.")
        start_linked = ("start", "--change", "requirements.md", "--assignment", "task.md")
        earlier = self.invoke(*start_linked, cwd=nested)["run_id"]
        self.invoke("cancel", "Replacing earlier run", cwd=nested)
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
        self.invoke("resume", "--takeover", cwd=nested)
        resumed = self.invoke("resume", cwd=linked)
        self.assertEqual(resumed["run_id"], linked_run["run_id"])
        self.assertEqual(resumed["phase"], "building")
        prior = linked / ".agent/runs" / earlier
        self.assertEqual(json.loads((prior / "run.json").read_bytes())["phase"], "cancelled")
        self.assertIn("Run cancelled", (prior / "handoff.md").read_text())
        self.assertEqual(self.invoke("--project", str(self.root), "resume", cwd=nested)["run_id"], self.run_id)
        self.assertEqual(self.state()["phase"], "verifying")

    def test_active_commands_reject_removed_run_flags(self):
        self.create_run()
        before = self.state()
        handoff = self.directory / "handoff.md"
        handoff.write_text("No handoff refresh on a usage error.")
        help_text = subprocess.check_output([sys.executable, str(self.framework / "neumann-factory"),
                                             "resume", "--help"], text=True)
        self.assertNotIn("--run", help_text)
        for command, args in (("dispatch", ()), ("report", ("builder", str(self.assignment))),
                              ("integrate", ()), ("repair", ()), ("cancel", ()),
                              ("resume", ()), ("complete", ())):
            with self.subTest(command=command):
                refused = self.call(command, *args, "--run", self.run_id, expected=2)
                self.assertIn("unrecognized arguments: --run", refused.stderr)
        for flag in ("--r", "--ru", "--run"):
            with self.subTest(flag=flag):
                refused = self.call("cancel", flag, self.run_id, expected=2)
                self.assertIn("unrecognized arguments: " + flag, refused.stderr)

        self.assertEqual(self.state(), before)
        self.assertEqual(handoff.read_text(), "No handoff refresh on a usage error.")

    def test_active_commands_refuse_zero_or_multiple_runs(self):
        commands = (("resume",), ("resume", "--takeover"), ("dispatch",),
                    ("report", "builder", str(self.assignment)), ("integrate",), ("repair",),
                    ("cancel",), ("complete",))
        for args in commands:
            self.assertIn("No active run", self.call(*args, expected=2).stderr)
        self.start()
        self.report()
        self.call("complete")
        completed = self.run_id
        self.create_run()
        self.call("cancel")
        cancelled = self.run_id
        for args in commands:
            self.assertIn("No active run", self.call(*args, expected=2).stderr)
        for run_id, phase in ((completed, "complete"), (cancelled, "cancelled")):
            prior = self.runs / run_id
            state = json.loads((prior / "run.json").read_bytes())
            self.assertEqual(state["phase"], phase)
            handoff = prior / "handoff.md"
            contents = handoff.read_bytes()
            self.assertIn(state["next_action"], contents.decode())
            self.assertIn("unrecognized arguments: --run", self.call("resume", "--run", run_id, expected=2).stderr)
            self.assertEqual(handoff.read_bytes(), contents)
            for check in state["checks"]:
                self.assertTrue(all((prior / item["path"]).is_file() for item in check["outputs"]))
        self.start()
        other = self.runs / "other"
        other.mkdir()
        (other / "run.json").write_text(json.dumps(self.state() | {"run_id": other.name}))
        for args in commands:
            before = (self.directory / "run.json").read_bytes()
            conflict = self.call(*args, expected=2).stderr
            for text in ("Multiple active runs", self.run_id, other.name):
                self.assertIn(text, conflict)
            self.assertNotIn("--run", conflict)
            self.assertEqual((self.directory / "run.json").read_bytes(), before)
        self.assertFalse((other / "handoff.md").exists())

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
        self.assertIn("Invalid run record", self.call("integrate", expected=2).stderr)
        previous = self.state() | {"run_id": sibling.name, "phase": "complete"}
        for field, value in (("run_id", self.run_id), ("checkout_root", str(self.area)),
                             ("phase", "unknown"), ("assignments", []), ("checks", [None]), ("sessions", [None])):
            with self.subTest(field=field):
                record.write_text(json.dumps(previous | {field: value}))
                self.assertIn(str(record), self.call("cancel", expected=2).stderr)
        self.assertEqual((self.directory / "run.json").read_bytes(), before)
        self.assertFalse(list(self.directory.glob("artifacts/claude-*")))
        self.assertIn(str(record), self.call("resume", expected=2).stderr)
        record.write_text(json.dumps(previous))
        self.assertEqual(self.call("resume")["run_id"], self.run_id)
        git(self.root, "add", "--force", str(record))
        for args in (("resume",), ("dispatch",)):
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
        for args in (("--version", "roles"), ("--framework=" + str(self.framework), "roles"),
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

    def test_removed_lifecycle_commands_and_options_have_no_side_effects(self):
        self.start()
        record = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        before = record.read_bytes(), handoff.read_bytes()
        for args in (
            ("checkpoint", "--next", "Complete", "--blocker", "Waiting"),
            ("integrate", "--reason", "why"), ("repair", "--reason", "why"), ("cancel", "--reason", "why"),
            ("integrate", "why"), ("repair", "why"), ("cancel", "extra", "arguments"),
            ("check", "--id", "unit"), ("integrate", "--id", "unit"),
            ("integrate", "--ack-stopped"), ("cancel", "--ack-stopped"),
            ("integrate", "--accepted-revision", "HEAD"),
            ("integrate", "--session-capture", str(self.assignment)),
            ("integrate", "--runtime", "codex"), ("integrate", "--session-id", "orphan"),
            ("report", "builder", str(self.assignment), "--reason", "why"),
            ("report", "builder", str(self.assignment), "--report-session-id", "worker"),
            ("report", "builder", str(self.assignment), "--launch-failure", "worker"),
            ("resume", "--run", self.run_id, "--takeover"), ("resume", "--reason", "why"),
            ("repair", "--new-assignment", str(self.assignment)),
        ):
            with self.subTest(args=args):
                self.call(*args, expected=2)
                self.assertEqual((record.read_bytes(), handoff.read_bytes()), before)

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
        self.assertEqual((saved["id"], saved["attempt"], state["run_repairs"]), (1, 1, 0))
        self.assertNotIn("repairs", saved)
        self.assertNotIn("repair_limit", state)
        self.assertEqual((self.directory / saved["path"]).read_bytes(), assignment)
        self.assertEqual([entry["event"] for entry in state["history"]], ["start"])
        self.assertEqual(state["next_action"], resumed["next_action"])
        coordinator, = state["sessions"]
        self.assertEqual(coordinator["role"], "coordinator")
        self.assertEqual(coordinator["observed"]["runtime"], "codex")
        self.assertFalse((self.directory / "artifacts").exists())
        self.assertEqual(resumed["role_settings"], state["role_settings"])
        self.assertEqual(resumed["framework_revision"], state["framework_revision"])
        self.assertNotIn("argv", resumed)
        self.assertEqual(state["checks"], [])
        self.assertIn("Completion requires the verifying phase",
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
                saved = json.loads((self.runs / run_id / "run.json").read_bytes())
                self.assertEqual(saved["run_id"], run_id)
                self.assertEqual(saved["phase"], phase)
                self.assertEqual(saved["change"], "requirements.md")
        self.assertEqual(self.call("resume")["run_id"], self.run_id)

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
        selected = self.call("roles", "coordinator")
        self.assertEqual(selected["role_settings"]["coordinator"]["model"], "gpt-6.2-sol")

    def test_native_builder_report_records_dirty_building_progress_atomically(self):
        self.create_run()
        original = self.state()
        (self.root / "code.py").write_text("uncommitted work")
        builder = self.area / "builder.md"
        builder.touch()
        args = ("report", "builder", str(builder), "--session-id", "build-1")
        self.assertIn("Empty report", self.call(*args, expected=2).stderr)
        self.assertEqual(self.state(), original)
        self.builder_file("Implemented R1. Review pending.")
        recorded = self.call(*args)
        self.assertIsNone(recorded["candidate"])
        self.assertEqual(recorded["phase"], "building")
        self.assert_next_action("Review and integrate the current Builder return", result=recorded)
        state = self.state()
        self.assertEqual(state["checks"], [])
        self.assertEqual(len(state["reports"]), 1)
        self.assertEqual(recorded["report_id"], self.call(*args)["report_id"])
        self.assertEqual(self.state(), state)
        previous = builder.read_bytes()
        self.builder_file("Conflicting report.", return_id=native_builder_return_id(original))
        self.assertIn("differ from", self.call(*args, expected=2).stderr)
        self.assertEqual(self.state(), state)

        # Another native turn can address a follow-up before integration.
        self.builder_file("Followed up on R1.", return_id=recorded["builder_return_id"])
        followup = self.call(*args)
        self.assertNotEqual(followup["report_id"], recorded["report_id"])
        self.assertNotEqual(followup["builder_return_id"], recorded["builder_return_id"])
        latest = self.state()
        self.assertEqual(len(latest["reports"]), 2)
        builder.write_bytes(previous)
        self.assertEqual(self.call(*args)["report_id"], recorded["report_id"])
        self.assertEqual(self.state(), latest)

    def test_integrate_committed_guides_and_builder_return_in_one_update(self):
        self.create_run()
        before = self.state()
        guide = self.root / "AGENTS.md"
        guide.write_text("Preserve unrelated work and use the new command.\n")
        builder = self.builder_file("Updated the operating instructions.")
        args = ("integrate", "--report", str(builder), "--session-id", "build-1")
        self.assertIn("clean committed candidate", self.call(*args, expected=2).stderr)
        self.assertEqual(self.state(), before)
        commit(self.root)
        head = git(self.root, "rev-parse", "HEAD")
        self.assertIn("Dispatch the Builder directly", self.call("resume")["next_action"])
        paths = sorted(self.directory.rglob("*"))
        self.assertIn("--session-id requires --report",
                      self.call("integrate", "--session-id", "build-1", expected=2).stderr)
        self.assertEqual(self.state(), before)
        for options, error in (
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
        self.assertTrue(state["checks"][0]["eligible"])
        self.assertIsNone(state["active_verifier"])
        old_guide, = [item for item in before["inputs"] if item["source"] == "AGENTS.md" and item["role"] == "document"]
        new_guide, = [item for item in state["inputs"] if item["source"] == "AGENTS.md" and item["role"] == "document"]
        self.assertEqual((self.directory / old_guide["path"]).read_text(), "Preserve unrelated work.\n")
        self.assertEqual((self.directory / new_guide["path"]).read_bytes(), guide.read_bytes())
        report, = state["reports"]
        self.assertEqual(report["classification"], "agent report; not a tool-captured check")
        self.assertEqual((report["kind"], report["assignment_id"], report["attempt"]), ("builder", 1, 1))
        self.assertEqual(state["sessions"][report["session_index"]]["session_id"], "build-1")
        history = next(entry for entry in state["history"] if entry["event"] == "integrate")
        self.assertEqual(history["event"], "integrate")
        self.assertIn("Integrated candidate " + head, history["reason"])
        self.assertIn("committed project guide changes", history["reason"])
        self.assertLess(state["history"].index(history), next(i for i, entry in enumerate(state["history"]) if entry["event"] == "check-running"))
        self.assert_next_action("fresh Verifier review", result=integrated)

    def test_integrate_refuses_changed_agreement_configuration_and_evidence(self):
        self.create_run()
        before = self.state()
        requirements = self.root / "requirements.md"
        original = requirements.read_bytes()
        requirements.write_text("Different acceptance criteria.")
        commit(self.root)
        self.assertIn("Accepted agreement", self.call("integrate", expected=2).stderr)
        requirements.write_bytes(original)
        original_config = self.config_path.read_bytes()
        self.config_path.write_bytes(original_config + b"\n")
        commit(self.root)
        self.assertIn("configuration", self.call("integrate", expected=2).stderr)
        self.assertEqual(self.state(), before)
        self.config_path.write_bytes(original_config)
        commit(self.root)
        self.call("integrate")
        before = self.state()
        output = self.directory / before["checks"][0]["outputs"][0]["path"]
        original_output = output.read_bytes()
        output.write_text("Altered evidence.")
        self.assertIn("Check output altered or missing", self.call("integrate", expected=2).stderr)
        self.assertEqual(self.state(), before)
        output.write_bytes(original_output)
        self.assertEqual(self.call("integrate")["checks"], [])
        self.assertEqual(self.state(), before)

    def test_initial_integration_reobserves_checkout_and_inputs_after_preparation(self):
        from neumann_factory import run as delivery

        guide = self.root / "local-guide.md"
        guide.write_text("Original local guide.\n")
        with (self.root / ".gitignore").open("a") as ignore:
            ignore.write(guide.name + "\n")
        self.config_path.write_text(json.dumps(self.config | {
            "documents": ["requirements.md", guide.name],
        }))
        commit(self.root)
        code = self.root / "code.py"
        original_code = code.read_bytes()
        self.create_run()
        builder = self.builder_file("Reviewed the fixture changes.")
        # A committed guide change makes integration prepare a fresh snapshot.
        (self.root / "AGENTS.md").write_text("Updated committed guide.\n")
        commit(self.root)
        record, handoff = (self.directory / name for name in ("run.json", "handoff.md"))
        before = record.read_bytes(), handoff.read_bytes()
        original_snapshot = delivery.save_snapshot
        for drift, diagnostic in (
            ("working tree", "Checkout changed during integration"),
            ("HEAD", "Checkout changed during integration"),
            ("ignored guide", delivery.DOCUMENT_DRIFT),
        ):
            with self.subTest(drift=drift):
                instance = delivery.Run.open(self.root.resolve(), self.framework)
                original_record = instance._record_external

                def record_return(*args):
                    result = original_record(*args)
                    if drift == "working tree":
                        code.write_text("# Changed during report import.\n")
                    return result

                def prepare_snapshot(*args):
                    manifest = original_snapshot(*args)
                    if drift == "HEAD":
                        git(self.root, "commit", "--allow-empty", "-qm", "moved HEAD during snapshot")
                    elif drift == "ignored guide":
                        guide.write_text("Changed during snapshot preparation.\n")
                    return manifest

                with (patch.object(instance, "_record_external", side_effect=record_return),
                      patch.object(delivery, "save_snapshot", side_effect=prepare_snapshot)):
                    with self.assertRaises(delivery.Refused) as refused:
                        instance.integrate(builder, "build-drift")
                self.assertIn(diagnostic, str(refused.exception))
                self.assertEqual((record.read_bytes(), handoff.read_bytes()), before)
                code.write_bytes(original_code)
                guide.write_text("Original local guide.\n")
        self.call("integrate", "--report", str(builder), "--session-id", "build-drift")
        accepted = self.state()
        self.assertEqual(accepted["candidate"]["commit"], git(self.root, "rev-parse", "HEAD"))
        self.assertEqual(len(accepted["reports"]), 1)
        self.assertTrue(accepted["checks"][0]["eligible"])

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
        report = self.builder_file("Builder return for review.")
        args = ("integrate", "--report", str(report), "--session-id", "build-1")
        paths = sorted(self.directory.rglob("*"))
        record = self.directory / "run.json"
        handoff = self.directory / "handoff.md"
        saved = record.read_bytes(), handoff.read_bytes()

        def refused(name):
            self.assertEqual(git(self.root, "status", "--porcelain"), "")
            result = self.call(*args, expected=2)
            self.assertIn("Accepted agreement file must match the candidate commit: " + name, result.stderr)
            self.assertEqual((record.read_bytes(), handoff.read_bytes()), saved)
            self.assertEqual(sorted(self.directory.rglob("*")), paths)

        for name in (selected[0], selected[-1]):
            path = self.root / name
            original = path.read_bytes()
            with self.subTest(name=name, candidate="missing blob"):
                with (self.root / ".git/info/exclude").open("a") as exclude:
                    exclude.write(f"/{name}\n")
                git(self.root, "rm", "--cached", "--", name)
                commit(self.root)
                self.assertEqual(git(self.root, "ls-tree", "HEAD", "--", name), "")
                self.assertEqual(git(self.root, "check-ignore", name), name)
                self.assertEqual(path.read_bytes(), original)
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
                git(self.root, "restore", "--source=HEAD^", "--staged", "--worktree", "--", name)
                commit(self.root)

        (self.root / "AGENTS.md").write_text("Updated guide for the accepted change.\n")
        commit(self.root)
        self.assertEqual(self.call(*args)["phase"], "verifying")

    def test_integrate_does_not_adopt_candidate_for_failed_or_mismatched_builder(self):
        self.project_roles({"builder": {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}})
        self.create_run()
        self.fixture_executable("claude")
        builder = self.area / "builder.md"
        (self.root / "code.py").write_text("# new implementation")
        commit(self.root)
        args = ("integrate", "--report", str(builder))
        for env, status, diagnostic in (
                ({"FACTORY_FIXTURE_EXIT": "17"}, 17, "exit status 17"),
                ({"FACTORY_OBSERVED_EFFORT": "low"}, 2, "settings mismatch"),
                ({"FACTORY_FIXTURE_DUPLICATE_RESULT": "1"}, 2, "single final result"),
        ):
            launch = self.dispatch("--role", "builder", env=self.worker_env(**env), expected=status)
            captured = json.loads(launch.stdout)
            self.captured_builder_file(captured)
            self.assertIn(diagnostic, captured["return_problem"])
            before = self.state()
            identity = captured["claude_session_id"]
            for alias in (identity, identity.upper(), uuid.UUID(identity).hex):
                self.assertIn(diagnostic, self.call(*args, "--session-id", alias, expected=2).stderr)
            self.assertIn(diagnostic, self.call(*args, expected=2).stderr)
            self.builder_file("Attempt to relabel a captured Builder.")
            self.assertIn("original captured Builder", self.call(*args, "--session-id", identity, expected=2).stderr)
            self.assertIn("concrete identity", self.call(*args, expected=2).stderr)
            capture_directory = Path(captured["capture_directory"])
            moved = capture_directory.rename(self.area / ("displaced-" + captured["dispatch_id"]))
            try:
                self.assertIn("original captured Builder",
                              self.call(*args, "--session-id", captured["dispatch_id"], expected=2).stderr)
            finally:
                moved.rename(capture_directory)
            self.assertEqual(self.state(), before)
            self.assertIsNone(before["candidate"])
            self.assertEqual(before["reports"], [])
            self.assertEqual(before["checks"], [])
        self.builder_file("A fresh native Builder's return.")
        self.call(*args, "--session-id", "native-retry")
        state = self.state()
        report, = state["reports"]
        self.assertEqual(state["sessions"][report["session_index"]]["session_id"], "native-retry")

    def test_native_builder_continues_with_a_new_return_for_each_attempt_and_assignment(self):
        self.create_run()
        builder = self.builder_file("Builder claim from the original attempt.")
        commands = (("integrate", "--report", str(builder)), ("report", "builder", str(builder)))
        self.call(*commands[0], "--session-id", "original")
        self.call("repair")
        for attempt in ("retry", "revised"):
            before = self.state()
            for command in commands:
                refusal = self.call(*command, "--session-id", "original", expected=2)
                self.assertIn("previous assignment or attempt", refusal.stderr)
                self.assertEqual(self.state(), before)
            self.builder_file(f"Builder claim from {attempt}.")
            report = self.call(*commands[1], "--session-id", "original")
            self.assertEqual(report["report_id"], self.call(*commands[1], "--session-id", "original")["report_id"])
            self.assertIn("Conflicting report session IDs",
                          self.call(*commands[1], "--session-id", "different", expected=2).stderr)
            self.call(*commands[0], "--session-id", "original")
            state = self.state()
            self.assertEqual(state["sessions"][state["reports"][-1]["session_index"]]["session_id"], "original")
            if attempt == "retry":
                self.assignment.write_text("Materially revised assignment for R1.")
                self.call("repair", "--assignment", str(self.assignment))
        self.assertEqual(len(state["reports"]), 3)
        self.assertEqual(len({s["builder_return_id"] for s in state["sessions"] if s["role"] == "builder"}), 3)
        self.call("cancel")
        self.create_run()
        self.builder_file("A purported new claim from a previous run's Builder.")
        self.assertIn("another run", self.call(*commands[1], "--session-id", "original", expected=2).stderr)

    def test_dispatch_rejects_stdout_replaced_after_observing_settings(self):
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO
        from types import SimpleNamespace

        from neumann_factory import claude, run as delivery

        self.project_roles({"builder": {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}})
        self.create_run()
        self.fixture_executable("claude")
        record_observations = claude._record_role_observations

        def swap_stdout(directory, record, *args):
            record_observations(directory, record, *args)
            path = directory / record["stdout"]
            original = path.read_bytes()
            path.write_bytes(original.replace(b'"model": "claude-opus-5-5"', b'"model": "claude-sonnet-5"'))

        summary = StringIO()
        with (patch.dict(os.environ, self.worker_env()),
              patch.object(claude, "_record_role_observations", side_effect=swap_stdout),
              redirect_stdout(summary), redirect_stderr(StringIO())):
            status = delivery.dispatch_session(self.root.resolve(), SimpleNamespace(role="builder", brief_path=None))
        record = json.loads(summary.getvalue())
        self.assertEqual(status, 2, record)
        self.assertEqual(record["observed"]["model"], "claude-opus-5-5")
        self.assertIn("Capture output altered", record["return_problem"])
        stream = Path(record["capture_directory"]) / record["stdout"]
        self.assertIn(b'"model": "claude-sonnet-5"', stream.read_bytes())
        self.assertEqual(self.state()["reports"], [])

    def test_dispatch_interrupted_import_recovers_exact_builder_return_once(self):
        self.project_roles({"builder": {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}})
        self.create_run()
        executable = self.fixture_executable("claude")
        self.hold_checkout_lock_on_return(executable)
        result = json.loads(self.dispatch("--role", "builder", env=self.worker_env(FACTORY_HOLD_LOCK="1"),
                                          expected=2).stdout)
        self.assertTrue(result["recoverable_capture"])
        self.assertEqual(self.state()["reports"], [])
        builder = self.captured_builder_file(result)
        original = builder.read_bytes()
        builder.write_bytes(original + b"\nChanged bytes.")
        args = ("report", "builder", str(builder), "--session-id", result["claude_session_id"])
        self.wait_for_fixture_lock()
        self.assertIn("unregistered outcome", self.dispatch(env=self.worker_env(), expected=2).stderr)
        self.assertIn("Unregistered builder capture",
                      self.call("report", "builder", str(self.builder_file("Ambiguous native report.")), expected=2).stderr)
        builder.write_bytes(original + b"\nChanged bytes.")
        self.assertIn("differ from the captured return", self.call(*args, expected=2).stderr)
        builder.write_bytes(original)
        self.assertIn("Conflicting report session IDs",
                      self.call(*args[:-1], result["dispatch_id"], expected=2).stderr)
        for name in ("stdout.jsonl", "stderr.log", "prompt.md", "events.jsonl"):
            artifact = Path(result["capture_directory"]) / name
            data = artifact.read_bytes()
            artifact.write_bytes(data + b"changed")
            self.assertIn("Capture output altered", self.call(*args, expected=2).stderr)
            artifact.write_bytes(data)
        capture = Path(result["capture_directory"])
        stream = capture / result["stdout"]
        manifest = capture / "invocation.json"
        original_stdout, original_manifest = stream.read_bytes(), manifest.read_bytes()
        mismatched = original_stdout.replace(b'"model": "claude-opus-5-5"', b'"model": "claude-sonnet-5"')
        self.assertNotEqual(mismatched, original_stdout)
        invocation = json.loads(original_manifest)
        relative_stdout = str(stream.relative_to(self.directory.resolve()))
        output = next(item for item in invocation["capture_outputs"] if item["path"] == relative_stdout)
        output["sha256"] = hashlib.sha256(mismatched).hexdigest()
        stream.write_bytes(mismatched)
        manifest.write_text(json.dumps(invocation))
        before = self.state()
        self.assertIn("Capture observations differ from stdout", self.call(*args, expected=2).stderr)
        self.assertEqual(self.state(), before)
        stream.write_bytes(original_stdout)
        invocation = json.loads(original_manifest)
        invocation["session_initialised"] = not invocation["session_initialised"]
        manifest.write_text(json.dumps(invocation))
        self.assertIn("Capture session initialization differs from stdout", self.call(*args, expected=2).stderr)
        self.assertEqual(self.state(), before)
        manifest.write_bytes(original_manifest)
        report = self.call(*args)
        self.assertEqual(self.call(*args)["report_id"], report["report_id"])
        self.call("integrate", "--report", str(builder), "--session-id", result["claude_session_id"])
        self.assertEqual(len(self.state()["reports"]), 1)

    def test_builder_and_verifier_continue_with_distinct_returns_on_current_evidence(self):
        settings = {"runtime": "claude-code", "model": "claude-sonnet-5", "effort": "medium"}
        self.create_run(*self.start_settings({"builder": settings}))
        self.fixture_executable("claude")
        recorder = self.fixture_executable("record_trace")
        key = "neumannFactory.tracingPlugin"
        git(self.root, "config", "--local", key, str(recorder))
        trace_env = patch.dict(os.environ, {"TRACE_FIXTURE_PROJECT": str(self.root)})
        trace_env.start()
        self.addCleanup(trace_env.stop)
        self.user_defaults.parent.mkdir(parents=True, exist_ok=True)
        self.user_defaults.write_text(json.dumps({"roles": {"builder": {
            "runtime": "codex", "model": "another-default", "effort": "low",
        }}}))
        brief = self.area / "repair.md"
        brief.write_text("Address the boundary finding in the last verdict.")
        builder_runs, reviews = [], []
        original_code = (self.root / "code.py").read_text()
        for index, code in enumerate(("print('first')\n", "print('fixed')\n", "print('revised')\n")):
            if index == 1:
                self.call("repair")
            if index == 2:
                self.assignment.write_text("Refine the revised fixture implementation for the same agreement.")
                self.call("repair", "--assignment", str(self.assignment))
            options = ("--brief", str(brief)) if index == 1 else ()
            run = json.loads(self.dispatch(*options, expected=0, env=self.worker_env(
                FACTORY_EXPECTED_MODEL=settings["model"], FACTORY_EXPECTED_EFFORT=settings["effort"],
                FACTORY_FIXTURE_EXPECT_CODE=original_code, FACTORY_FIXTURE_EDIT=code,
            )).stdout)
            original_code = code
            builder_runs.append(run)
            prompt = (Path(run["capture_directory"]) / "prompt.md").read_text()
            self.assertIn("Inspect Git HEAD, status and relevant changes", prompt)
            self.assertIn(self.assignment.read_text().strip(), prompt)
            self.assertEqual(run["requested"], settings)
            if index:
                prior_review = next(r for r in self.state()["reports"] if r["id"] == reviews[-1]["report_id"])
                self.assertIn(prior_review["path"], prompt)
                old = self.captured_builder_file(builder_runs[index - 1])
                refused = self.call("report", "builder", str(old), expected=2)
                self.assertIn("previous assignment or attempt", refused.stderr)
            if index == 1:
                self.assertIn(brief.read_text(), prompt)
            commit(self.root)
            check, = self.call("integrate")["checks"]
            review = json.loads(self.dispatch(expected=0, env=self.worker_env(
                FACTORY_FIXTURE_VERDICT="fail" if index < 2 else "pass",
            )).stdout)
            reviews.append(review)
            state = self.state()
            verdict = next(r for r in state["reports"] if r["id"] == review["report_id"])
            self.assertEqual(json.loads((self.directory / verdict["path"]).read_bytes())["evidence_ids"], [check["id"]])
            if index < 2:
                self.assertIn("Verifier is fail", self.call("complete", expected=2).stderr)

        for records in (builder_runs, reviews):
            self.assertEqual([r["resumed"] for r in records], [False, True, True])
            self.assertEqual(len({r["claude_session_id"] for r in records}), 1)
            self.assertEqual(len({r["capture_directory"] for r in records}), 3)
            self.assertEqual(len({r["report_id"] for r in records}), 3)
        self.assertNotEqual(builder_runs[0]["claude_session_id"], reviews[0]["claude_session_id"])
        self.assertIn("different role", self.report(session_id=builder_runs[0]["claude_session_id"], expected=2).stderr)
        metadata = (self.area / "observations.jsonl").read_text()
        self.assertNotIn("PRIVATE_FIXTURE", metadata)
        outcomes = [event for event in map(json.loads, metadata.splitlines()) if event["event"] == "worker_outcome"]
        adapter = runpy.run_path(str(SOURCE / "tracing/langsmith.py"))
        children = [adapter["langsmith_runs"](event, "fixture")[1] for event in outcomes]
        self.assertEqual(len({child["id"] for child in children}), 6)
        self.assertEqual(len({child["extra"]["metadata"]["thread_id"] for child in children}), 2)
        self.call("complete")
        old_id = builder_runs[0]["claude_session_id"]
        self.create_run(*self.start_settings({"builder": settings}))
        claimed = self.builder_file("An old producer cannot cross runs.")
        self.assertIn("another run", self.call("report", "builder", str(claimed), "--session-id", old_id, expected=2).stderr)
        new = json.loads(self.dispatch(expected=0, env=self.worker_env()).stdout)
        self.assertFalse(new["resumed"])
        self.assertNotEqual(new["claude_session_id"], old_id)
        other = self.area / "other"
        git(self.root, "clone", "--local", str(self.root), str(other))
        self.call(*self.start_args(), *self.start_settings({"builder": settings}), root=other)
        with patch.dict(os.environ, self.worker_env()):
            separate = self.call("dispatch", root=other)
        self.assertFalse(separate["resumed"])
        self.assertNotIn(separate["claude_session_id"], {old_id, new["claude_session_id"]})

    def test_builder_fallback_and_interruption_keep_each_invocation(self):
        settings = {"runtime": "claude-code", "model": "claude-sonnet-5", "effort": "medium"}
        self.create_run(*self.start_settings({"builder": settings}))
        self.fixture_executable("claude")
        first = json.loads(self.dispatch(expected=0, env=self.worker_env()).stdout)
        self.call("integrate")
        self.call("repair")
        fallback = json.loads(self.dispatch(expected=0, env=self.worker_env(FACTORY_FIXTURE_UNAVAILABLE="1")).stdout)
        self.assertFalse(fallback["resumed"])
        self.assertEqual(fallback["requested"], settings)
        self.assertNotEqual(fallback["claude_session_id"], first["claude_session_id"])
        failed_capture = self.directory / "artifacts" / ("claude-" + fallback["fallback_from"])
        failure = json.loads((failed_capture / "invocation.json").read_text())
        self.assertTrue(failure["resume_unavailable"])
        self.assertEqual(failure["claude_session_id"], first["claude_session_id"])
        interrupted = json.loads(self.dispatch(expected=130, env=self.worker_env(FACTORY_FIXTURE_INTERRUPT="1")).stdout)
        self.assertTrue(interrupted["interrupted"])
        self.assertEqual(interrupted["claude_session_id"], fallback["claude_session_id"])
        self.assertEqual(len(list(self.directory.glob("artifacts/claude-*"))), 4)
        self.assertEqual(len(self.state()["reports"]), 2)
        replacement = json.loads(self.dispatch("--role", "builder", expected=0, env=self.worker_env()).stdout)
        self.assertFalse(replacement["resumed"])
        self.assertNotEqual(replacement["claude_session_id"], interrupted["claude_session_id"])

    def test_builder_lock_survives_launcher_exit_and_pending_invocation_needs_recovery(self):
        settings = {"runtime": "claude-code", "model": "claude-sonnet-5", "effort": "medium"}
        self.create_run(*self.start_settings({"builder": settings}))
        executable = self.fixture_executable("claude")
        shebang, script = executable.read_text().split("\n", 1)
        ready, release, done = (self.area / name for name in ("ready", "release", "done"))
        executable.write_text(shebang + "\n" + dedent(f"""\
            import atexit
            import time
            from pathlib import Path
            import sys
            if sys.argv[1] == "-p" and not Path({str(release)!r}).exists():
                atexit.register(Path({str(done)!r}).touch)
                Path({str(ready)!r}).touch()
                deadline = time.monotonic() + 10
                while not Path({str(release)!r}).exists() and time.monotonic() < deadline:
                    time.sleep(0.02)
            """) + script)
        process = subprocess.Popen([sys.executable, str(self.framework / "neumann-factory"), "--project",
                                    str(self.root), "dispatch"], env=self.worker_env(),
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            deadline = time.monotonic() + 10
            while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(ready.exists())
            self.assertIn("Another Builder is active",
                          self.dispatch("--role", "builder", expected=2, env=self.worker_env()).stderr)
            self.assertIn("Another Builder is active", self.call("integrate", expected=2).stderr)
            process.kill()
            process.communicate(timeout=10)
            self.assertIn("Another Builder is active",
                          self.dispatch("--role", "builder", expected=2, env=self.worker_env()).stderr)
        finally:
            release.touch()
            if process.poll() is None:
                process.kill()
            process.communicate(timeout=10)
            deadline = time.monotonic() + 10
            while not done.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
        with (self.runs / ".builder.lock").open() as lock:
            deadline = time.monotonic() + 5
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.02)
        capture, = self.directory.glob("artifacts/claude-*/invocation.json")
        self.assertIsNone(json.loads(capture.read_bytes())["finished_at"])
        self.assertIn("unregistered outcome", self.dispatch(expected=2, env=self.worker_env()).stderr)
        fresh = json.loads(self.dispatch("--role", "builder", expected=0, env=self.worker_env()).stdout)
        self.assertFalse(fresh["resumed"])
        self.assertEqual(len(self.state()["reports"]), 1)

    def test_dispatch_interrupted_import_recovers_exact_verifier_return_once(self):
        coordinator = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
        self.start(*self.start_settings({"coordinator": coordinator}))
        executable = self.fixture_executable("claude")
        # Share the lock fixture with the Builder recovery scenario by installing
        # the same wrapper at the worker's final return.
        self.hold_checkout_lock_on_return(executable)
        result = json.loads(self.dispatch(env=self.worker_env(FACTORY_HOLD_LOCK="1"), expected=2).stdout)
        self.assertTrue(result["recoverable_capture"])
        self.assertIsNone(self.state()["active_verifier"])
        self.wait_for_fixture_lock()
        # A captured Coordinator worker does not register ownership.
        self.dispatch("--role", "coordinator", env=self.worker_env(), expected=0)
        stream = Path(result["capture_directory"]) / "stdout.jsonl"
        stdout = stream.read_bytes()
        report = self.area / "captured-verdict.json"
        report.write_text(json.loads(stdout.splitlines()[-1])["result"])
        args = ("report", "verifier", str(report), "--session-id", result["claude_session_id"])
        stream.write_bytes(stdout + b"\n")
        self.assertIn("Capture output altered", self.call(*args, expected=2).stderr)
        stream.write_bytes(stdout)
        accepted = self.call(*args)
        self.assertEqual(self.call(*args)["report_id"], accepted["report_id"])
        self.assertEqual(len(self.state()["reports"]), 1)
        self.call("complete")

    def test_delayed_dispatch_cannot_replace_a_new_verdict_on_the_same_checks(self):
        self.start()
        executable = self.fixture_executable("claude")
        fresh = self.verifier_file(verdict="fail")
        command = [sys.executable, str(self.framework / "neumann-factory"), "--project", str(self.root),
                   "report", "verifier", str(fresh), "--session-id", "newer-verifier"]
        hook = dedent(f"""\
            import subprocess
            current = json.loads(subprocess.check_output({command[:4] + ['resume']!r}))
            report = json.loads(Path({str(fresh)!r}).read_bytes())
            report["review_id"] = current["verifier_review_id"]
            Path({str(fresh)!r}).write_text(json.dumps(report))
            subprocess.run({command!r}, check=True, stdout=subprocess.DEVNULL)
            """)
        executable.write_text(executable.read_text().replace("sys.exit(int(os.environ", hook + "sys.exit(int(os.environ"))
        result = json.loads(self.dispatch(env=self.worker_env(), expected=2).stdout)
        self.assertIn("stale", result["return_problem"])
        state = self.state()
        newest, = state["reports"]
        self.assertEqual(state["active_verifier"], newest["id"])
        self.assertEqual(state["sessions"][newest["session_index"]]["session_id"], "newer-verifier")
        self.call("complete", expected=2)

    def test_displaced_verifier_dispatch_cannot_change_or_recover_over_inherited_verdict(self):
        original = {"CODEX_SESSION_ID": str(uuid.uuid4())}
        replacement = {"CODEX_SESSION_ID": str(uuid.uuid4())}
        executable = self.fixture_executable("claude")
        with patch.dict(os.environ, original):
            self.start()
            accepted = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        inherited = accepted["report_id"]
        command = [sys.executable, str(self.framework / "neumann-factory"), "--project", str(self.root),
                   "resume", "--takeover"]
        saved = ("run.json", "handoff.md")
        hook = dedent(f"""\
            import subprocess
            subprocess.run({command!r}, check=True, capture_output=True, env=os.environ | {replacement!r})
            for name in {saved!r}:
                (Path({str(self.area)!r}) / name).write_bytes((Path(run_path.decode()).parent / name).read_bytes())
            """)
        executable.write_text(executable.read_text().replace("sys.exit(int(os.environ", hook + "sys.exit(int(os.environ"))
        with patch.dict(os.environ, original):
            result = json.loads(self.dispatch(env=self.worker_env(), expected=2).stdout)
        self.assertIn("different Coordinator", result["return_problem"])

        before = [(self.area / name).read_bytes() for name in saved]
        self.assertEqual([(self.directory / name).read_bytes() for name in saved], before)
        self.assertEqual(self.state()["active_verifier"], inherited)
        capture = Path(result["capture_directory"])
        manifest = (capture / "invocation.json").read_bytes()
        stream = (capture / "stdout.jsonl").read_bytes()
        self.assertEqual(json.loads(manifest)["exit_status"], 0)
        verdict = self.area / "captured-verdict.json"
        verdict.write_text(json.loads(stream.splitlines()[-1])["result"])
        args = ("report", "verifier", str(verdict), "--session-id", result["claude_session_id"])
        with patch.dict(os.environ, replacement):
            refused = self.call(*args, expected=2)
            self.assertIn("Capture is stale: it was launched by a different Coordinator", refused.stderr)
            self.assertEqual([(self.directory / name).read_bytes() for name in saved], before)

        with patch.dict(os.environ, original):
            self.assertIn("resume --takeover", self.call("resume")["next_action"])
            self.assertEqual((self.directory / "run.json").read_bytes(), before[0])
            self.call("resume", "--takeover")
            self.assertEqual(self.state()["sessions"][-1]["session_id"], original["CODEX_SESSION_ID"])
            before = [(self.directory / name).read_bytes() for name in saved]
            refused = self.call(*args, expected=2)
            self.assertIn("Capture is stale: Coordinator ownership changed after launch", refused.stderr)
            self.assertEqual([(self.directory / name).read_bytes() for name in saved], before)
            self.assertEqual(self.state()["active_verifier"], inherited)

            recorded, = self.state()["reports"]
            retry = self.call("report", "verifier", str(self.directory / recorded["path"]),
                              "--session-id", accepted["claude_session_id"])
            self.assertEqual(retry["report_id"], inherited)
            self.assertEqual((self.directory / "run.json").read_bytes(), before[0])
            self.assertEqual(self.call("complete")["verifier_report"], inherited)
        self.assertEqual((capture / "invocation.json").read_bytes(), manifest)
        self.assertEqual((capture / "stdout.jsonl").read_bytes(), stream)

    def test_native_returns_stay_stale_after_coordinator_ownership_round_trip(self):
        original, replacement = str(uuid.uuid4()), str(uuid.uuid4())

        def round_trip():
            with patch.dict(os.environ, {"CODEX_THREAD_ID": replacement}):
                self.call("resume", "--takeover")
            self.call("resume", "--takeover")

        with patch.dict(os.environ, {"CODEX_SESSION_ID": str(uuid.uuid4()), "CODEX_THREAD_ID": original}):
            self.create_run()
            delayed = self.builder_file("Not registered before takeover.")
            round_trip()
            before = self.state()
            self.assertIn("Builder return ID is stale", self.call(
                "report", "builder", str(delayed), "--session-id", "same-builder", expected=2,
            ).stderr)
            self.assertEqual(self.state(), before)
            self.call("integrate", "--report", str(self.builder_file("Current work.")), "--session-id", "same-builder")
            inherited = self.report(session_id="same-verifier")["report_id"]
            old = self.verifier_file(verdict="fail")
            round_trip()
            before = self.state()
            self.assertIn("review ID is stale", self.call(
                "report", "verifier", str(old), "--session-id", "same-verifier", expected=2,
            ).stderr)
            self.assertEqual(self.state(), before)
            self.assertEqual(self.call("complete")["verifier_report"], inherited)

    def test_same_coordinator_can_replace_unregistered_native_requests(self):
        identity = {"CODEX_SESSION_ID": str(uuid.uuid4()), "CODEX_THREAD_ID": str(uuid.uuid4())}
        with patch.dict(os.environ, identity):
            self.create_run()
            record = self.directory / "run.json"
            initial_state = self.state()
            before = record.read_bytes()
            builder_id = self.call("resume")["builder_return_id"]
            delayed_builder = self.builder_file("Original work.", return_id=builder_id).rename(
                self.area / "delayed-builder.md")
            self.assertEqual(self.call("resume")["builder_return_id"], builder_id)
            self.assertEqual(record.read_bytes(), before)

            replacement_builder_id = self.call("resume", "--takeover")["builder_return_id"]
            self.assertNotEqual(replacement_builder_id, builder_id)
            before = record.read_bytes()
            refused = self.call("report", "builder", str(delayed_builder),
                                "--session-id", "original-builder", expected=2)
            self.assertIn("Builder return ID is stale", refused.stderr)
            self.assertEqual(record.read_bytes(), before)

            builder = self.builder_file("Replacement work.", return_id=replacement_builder_id)
            integrated = self.call("integrate", "--report", str(builder), "--session-id", "replacement-builder")
            integrated_state = self.state()
            builder_report, = integrated_state["reports"]
            self.assertEqual((self.directory / builder_report["path"]).read_bytes(), builder.read_bytes())
            self.assertEqual(integrated_state["assignments"], initial_state["assignments"])

            before = record.read_bytes()
            review_id = self.call("resume")["verifier_review_id"]
            delayed_review = self.verifier_file(review_id=review_id).rename(self.area / "delayed-verifier.json")
            self.assertEqual(self.call("resume")["verifier_review_id"], review_id)
            self.assertEqual(record.read_bytes(), before)

            replacement_review_id = self.call("resume", "--takeover")["verifier_review_id"]
            self.assertNotEqual(replacement_review_id, review_id)
            before = record.read_bytes()
            refused = self.call("report", "verifier", str(delayed_review),
                                "--session-id", "original-verifier", expected=2)
            self.assertIn("Verifier review ID is stale", refused.stderr)
            self.assertIn("Missing current verifier report", self.call("complete", expected=2).stderr)
            self.assertEqual(record.read_bytes(), before)

            replacement = self.report(review_id=replacement_review_id, session_id="replacement-verifier")
            completed = self.call("complete")
            self.assertEqual(completed["verifier_report"], replacement["report_id"])
            self.assertEqual(completed["candidate_commit"], integrated["candidate_commit"])
            final_state = self.state()
            self.assertEqual(final_state["checks"], integrated_state["checks"])
            self.assertEqual(final_state["required_check_ids"], integrated_state["required_check_ids"])
            self.assertEqual(final_state["assignments"], initial_state["assignments"])
            self.assertEqual(final_state["run_repairs"], initial_state["run_repairs"])

    def test_unregistered_verifier_return_cannot_recover_across_intervening_decisions(self):
        self.start()
        self.hold_checkout_lock_on_return(self.fixture_executable("claude"))
        original = json.loads(self.dispatch(env=self.worker_env(FACTORY_HOLD_LOCK="1"), expected=2).stdout)
        self.assertTrue(original["recoverable_capture"])
        self.wait_for_fixture_lock()
        self.assertIsNone(self.state()["active_verifier"])
        self.report(verdict="fail", session_id="intervening-verifier")
        self.assertIsNotNone(self.state()["active_verifier"])
        self.dispatch(env=self.worker_env(FACTORY_FIXTURE_EXIT="17"), expected=17)
        before = self.state()
        self.assertIsNone(before["active_verifier"])
        stream = Path(original["capture_directory"]) / "stdout.jsonl"
        report = self.area / "captured-verdict.json"
        report.write_text(json.loads(stream.read_bytes().splitlines()[-1])["result"])
        refused = self.call("report", "verifier", str(report), "--session-id",
                            original["claude_session_id"], expected=2)
        self.assertIn("Capture is stale", refused.stderr)
        self.assertEqual(self.state(), before)
        self.assertIn("Missing current verifier report", self.call("complete", expected=2).stderr)

    def test_delayed_dispatch_stays_stale_after_a_failed_review_clears_the_verdict(self):
        self.start()
        checks = self.state()["checks"]
        executable = self.fixture_executable("claude")
        command = [sys.executable, str(self.framework / "neumann-factory"), "--project", str(self.root),
                   "dispatch"]
        hook = dedent(f"""\
            if os.environ.pop("FACTORY_INTERVENE", None):
                import subprocess
                subprocess.run({command!r}, check=True, capture_output=True)
                failed = subprocess.run({command!r}, capture_output=True,
                                        env=dict(os.environ, FACTORY_FIXTURE_EXIT="17"))
                assert failed.returncode == 17, failed.stderr
            """)
        executable.write_text(executable.read_text().replace("sys.exit(int(os.environ", hook + "sys.exit(int(os.environ"))
        result = json.loads(self.dispatch(env=self.worker_env(FACTORY_INTERVENE="1"), expected=2).stdout)
        self.assertIn("Capture is stale for the current assignment or verification context", result["return_problem"])
        state = self.state()
        self.assertEqual(state["checks"], checks)
        self.assertIsNone(state["active_verifier"])
        accepted, = state["reports"]
        current = state["sessions"][accepted["session_index"]]
        failed = state["sessions"][accepted["session_index"] + 1]
        self.assertIn("exit status 17", failed["launch_failure"])
        earlier = self.area / "earlier-verdict.json"
        earlier.write_text(json.loads((Path(result["capture_directory"]) / "stdout.jsonl")
                                      .read_bytes().splitlines()[-1])["result"])
        refused = self.call("report", "verifier", str(earlier), "--session-id",
                            result["claude_session_id"], expected=2)
        self.assertIn("Capture is stale", refused.stderr)
        recorded = self.call("report", "verifier", str(self.directory / accepted["path"]),
                             "--session-id", current["session_id"])
        self.assertEqual(recorded["report_id"], accepted["id"])
        self.assertEqual(self.state(), state)
        self.assertIn("Missing current verifier report", self.call("complete", expected=2).stderr)

    def test_helper_mismatch_at_dispatch_return_keeps_capture_and_saved_verdict(self):
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        self.start()
        previous = self.report()["report_id"]
        record, handoff = (self.directory / name for name in ("run.json", "handoff.md"))
        executable = self.fixture_executable("claude")
        module = self.framework / "neumann_factory/role.py"
        before = self.area / "before-worker-change"
        before.mkdir()
        hook = dedent(f"""\
            for source in {tuple(map(str, (record, handoff)))!r}:
                path = Path(source)
                (Path({str(before)!r}) / path.name).write_bytes(path.read_bytes())
            with Path({str(module)!r}).open('a') as helper:
                helper.write('\\n# Changed during dispatch.\\n')
            """)
        executable.write_text(executable.read_text().replace("sys.exit(int(os.environ", hook + "sys.exit(int(os.environ"))

        result = json.loads(self.dispatch(env=self.worker_env(), expected=2).stdout)
        self.assertIn("Helper differs from selected Factory revision", result["return_problem"])
        self.assertTrue(result["recoverable_capture"])
        self.assertTrue((Path(result["capture_directory"]) / "invocation.json").is_file())
        for path in (record, handoff):
            self.assertEqual(path.read_bytes(), (before / path.name).read_bytes())
        self.assertEqual(self.state()["active_verifier"], previous)

    def test_current_dispatch_report_write_failure_clears_prior_verdict(self):
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO
        from types import SimpleNamespace

        from neumann_factory import evidence, run as delivery

        self.start()
        previous = self.report()["report_id"]
        self.fixture_executable("claude")
        stdout = StringIO()
        with (patch.dict(os.environ, self.worker_env()),
              patch.object(evidence, "atomic", side_effect=OSError("Fixture report write failed.")),
              redirect_stdout(stdout), redirect_stderr(StringIO())):
            status = delivery.dispatch_session(self.root.resolve(), SimpleNamespace(role=None, brief_path=None))
        self.assertEqual(status, 2)
        self.assertIn("Fixture report write failed", json.loads(stdout.getvalue())["return_problem"])
        state = self.state()
        self.assertIsNone(state["active_verifier"])
        self.assertEqual([report["id"] for report in state["reports"]], [previous])
        self.assertEqual(state["sessions"][-1]["return_problem"], "Fixture report write failed.")

    def hold_checkout_lock_on_return(self, executable):
        text = executable.read_text()
        # Keep the checkout lock held briefly after the worker exits, so capture succeeds
        # but automatic reconciliation cannot write. All activity is in the fixture.
        executable.write_text(text.replace("sys.exit(int(os.environ", r"""if os.environ.get("FACTORY_HOLD_LOCK"):
    import subprocess
    code = (
        "import fcntl, sys, time; lock=open(sys.argv[1], 'a'); "
        "fcntl.flock(lock, fcntl.LOCK_EX); print('locked', flush=True); time.sleep(1)"
    )
    locker = subprocess.Popen([sys.executable, "-c", code, ".agent/runs/.coordinator.lock"],
                              stdout=subprocess.PIPE)
    assert locker.stdout.readline() == b"locked\n"
sys.exit(int(os.environ"""))

    def wait_for_fixture_lock(self):
        deadline = time.monotonic() + 5
        with (self.runs / ".coordinator.lock").open("a") as lock:
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return
                except BlockingIOError:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.05)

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
        self.assertIn("neumann_factory/role.py", self.call("roles", expected=2).stderr)
        self.assertIn("neumann_factory/role.py", self.call("resume")["mismatches"][0])
        self.assertIn("neumann_factory/role.py", self.call("integrate", expected=2).stderr)
        self.assertIn("neumann_factory/role.py", self.call("integrate", expected=2).stderr)
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"]}):
            self.fixture_executable("claude")
            dispatch = self.dispatch(expected=2)
        self.assertIn("neumann_factory/role.py", dispatch.stderr)
        self.assertFalse(list(self.directory.glob("artifacts/claude-*")))
        self.assertEqual(self.state(), original)

        path.write_bytes(pinned)
        self.assertFalse(self.call("resume")["mismatches"])
        self.assertTrue(self.state()["checks"][-1]["eligible"])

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
                self.assertEqual(self.call("roles", name)["framework_revision"], main)
        for name in STANDALONE_ROLES:
            self.assertEqual(self.call("roles", name, root=target)["framework_revision"], main)
        self.assertFalse((target / ".agent").exists())
        selection = self.call("roles", "coordinator")
        self.start()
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
        self.assertEqual(self.call("roles")["framework_revision"], self.config["framework_ref"])
        self.assertEqual(self.call("roles", root=target)["framework_revision"], head)

    def test_start_uses_current_latest_revision_and_requires_matching_helper(self):
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        git(self.framework, "config", "--local", VERSION_POLICY_KEY, "latest")
        overrides = self.start_settings({"builder": {"effort": "low"}})
        earlier = self.call("roles", "coordinator", *overrides)
        previous = self.area / "earlier-factory"
        git(self.framework, "worktree", "add", "--detach", previous, earlier["framework_revision"])
        with (self.framework / "neumann-factory").open("a") as helper:
            helper.write("\n# Revised helper\n")
        commit(self.framework)
        current = git(self.framework, "rev-parse", "HEAD")
        self.assertNotEqual(current, earlier["framework_revision"])
        with patch.object(self, "framework", previous):
            refused = self.call(*self.start_args(), *overrides, expected=2)
            self.assertIn("Helper differs from selected Factory revision", refused.stderr)
            self.assertEqual(list(self.runs.glob("*/")), [])
        self.start(*overrides)
        self.assertEqual(self.state()["framework_revision"], current)
        self.assertEqual(self.state()["role_settings"]["builder"]["effort"], "low")

    def test_latest_policy_rejects_ambiguity_missing_main_and_mismatched_helper(self):
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        begin = self.start_args()
        lookups = (("roles", "designer"), begin)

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
            self.assertEqual(self.call("roles")["framework_revision"], self.config["framework_ref"])
        self.start()
        git(self.framework, "config", "--local", VERSION_POLICY_KEY, "latest")
        self.assertNotEqual(self.call("roles")["framework_revision"], self.config["framework_ref"])
        resumed = self.call("resume")
        self.assertEqual(resumed["framework_revision"], self.config["framework_ref"])
        self.assertFalse(resumed["mismatches"])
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
        launch = self.call("resume")
        self.assertEqual(launch["framework_revision"], original)
        self.assertEqual(launch["role_settings"], saved["role_settings"])
        mismatches = launch["mismatches"]
        self.assertIn(f"Helper differs from selected Factory revision {original}", mismatches[0])
        self.assertIn("git worktree add --detach", mismatches[0])
        self.assertIn(original, self.call("integrate", expected=2).stderr)
        self.assertIn(original, self.call("complete", expected=2).stderr)
        self.assertEqual(self.state(), saved)

        previous = self.area / "factory-at-b"
        git(self.framework, "worktree", "add", "--detach", previous, original)
        self.framework = previous
        self.assertFalse(self.call("resume")["mismatches"])
        self.assertTrue(self.state()["checks"][-1]["eligible"])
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
        self.assertIn(drift, self.call("integrate", expected=2).stderr)
        git(self.root, "switch", "--detach", saved["candidate"]["commit"])

        state = self.state()
        for field in ("framework_revision", "role_settings", "config", "accepted_input_fingerprint", "inputs"):
            self.assertEqual(state[field], saved[field])
        self.assertTrue(self.state()["checks"][-1]["eligible"])
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_standalone_overrides_are_independent_of_each_other_and_delivery(self):
        self.role_file({
            "designer": {"runtime": "codex", "model": "gpt-6-luna", "effort": "low"},
            "explorer": {"runtime": "codex", "effort": "xhigh"},
            "architect": {"runtime": "codex", "effort": "low"},
        }, self.user_defaults)
        designer = self.call("roles", "designer")
        for role, other, effort in (("explorer", "architect", "xhigh"), ("architect", "explorer", "low")):
            with self.subTest(role=role):
                lookup = ("roles", role)
                self.assertEqual(self.call(*lookup)["role_settings"][role]["model"], "gpt-6.2-sol")
                self.project_roles({role: {"runtime": "codex", "model": "gpt-6.2-astra"}})
                launch = self.call(*lookup)
                self.assertEqual(launch["role_settings"][role]["effort"], effort)
                peer = self.call("roles", other)
                override = self.role_file({role: {"effort": "medium"}})
                choice = self.call(*lookup, "--overrides", override)
                self.assertEqual(choice["role_settings"][role], {
                    "runtime": "codex", "model": "gpt-6.2-astra", "effort": "medium",
                    "sources": {"runtime": "project", "model": "project", "effort": "caller"},
                })
                self.assertEqual(choice["argv"], ["--model", "gpt-6.2-astra", "-c", 'model_reasoning_effort="medium"'])
                self.assertEqual(self.call("roles", other, "--overrides", override), peer)
                self.assertEqual(self.call("roles", "designer", "--overrides", override), designer)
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
                    refused = self.call("roles", role, "--overrides", override, expected=2)
                    self.assertIn(role, refused.stderr)
                    self.assertIn(message, refused.stderr)
        for role in STANDALONE_ROLES:
            self.project_roles({role: {"effort": "high"}})
            refused = self.call("roles", role, expected=2)
            self.assertIn(f".{role}.runtime is required", refused.stderr)

    def test_standalone_roles_stay_out_of_preflight_snapshots_dispatch_and_resume(self):
        roles = {"designer", "coordinator", "builder", "verifier", "observer"}
        self.project_roles({role: {"runtime": "codex", "effort": "low"} for role in STANDALONE_ROLES})
        selection = self.call("roles", "coordinator")
        self.assertEqual(set(selection["role_settings"]), roles)
        self.assertEqual(self.call("roles")["role_settings"], selection["role_settings"])
        self.start()
        state = self.state()
        self.assertEqual(state["role_settings"], selection["role_settings"])
        self.assertEqual({item["source"] for item in state["inputs"] if item["source"].startswith("roles/")},
                         {f"roles/{role}.md" for role in roles})
        for role in STANDALONE_ROLES:
            with self.subTest(role=role):
                self.assertIn("invalid choice", self.call("report", role, str(self.assignment), expected=2).stderr)
                self.assertIn("invalid choice", self.dispatch("--role", role, expected=2).stderr)
                self.assertEqual(self.call("roles", role)["role_settings"][role]["effort"], "low")
        self.assertEqual(self.state(), state)
        for role in STANDALONE_ROLES:
            refused = self.call("roles", role, "--run", self.run_id, expected=2)
            self.assertIn("unrecognized arguments: --run", refused.stderr)
        resumed = self.call("resume")
        self.assertEqual(resumed["role_settings"], selection["role_settings"])
        self.assertFalse(resumed["mismatches"])
        self.assertEqual(self.state(), state)

        previous = dict(state)
        del previous["role_settings"]
        (self.directory / "run.json").write_text(json.dumps(previous))
        resumed = self.call("resume")
        self.assertIsNone(resumed["role_settings"])
        self.assertFalse(resumed["mismatches"])
        self.assertEqual(self.state(), previous)

    def test_roles_lookup_rejects_obsolete_invalid_and_conflicting_inputs(self):
        self.start()
        state = self.state()
        handoff = self.directory / "handoff.md"
        handoff.write_text("Unchanged by lookup")
        cli = [sys.executable, str(self.framework / "neumann-factory")]
        self.assertNotIn("role-settings", subprocess.check_output([*cli, "--help"], text=True))
        lookup = subprocess.check_output([*cli, "roles", "--help"], text=True)
        self.assertNotIn("--role", lookup)
        self.assertNotIn("--run", lookup)
        for args in (("role-settings",), ("roles", "--role", "builder"), ("roles", "unknown"),
                     ("roles", "builder", "verifier"), ("roles", "--run", self.run_id),
                     ("roles", "verifier", "--run", self.run_id),
                     ("roles", "verifier", "--run", self.run_id, "--overrides", "choices.json")):
            with self.subTest(args=args):
                self.assertIn("usage:", self.call(*args, expected=2).stderr)
        self.assertEqual(self.state(), state)
        self.assertEqual(handoff.read_text(), "Unchanged by lookup")

    def test_cli_rejects_removed_coordinator_options(self):
        start = self.start_args()
        for args in ((*start, "--coordinator-open"), (*start, "--coordinator-confirmed", "settings.json"),
                     (*start, "--role-overrides", "settings.json"), (*start, "--coordinator-selection", "settings.json"),
                     ("roles", "--coordinator-open"), ("roles", "coordinator", "--runtime", "codex"),
                     ("roles", "coordinator", "--model", "gpt-6-luna"), ("roles", "coordinator", "--effort", "medium")):
            with self.subTest(args=args):
                self.assertIn("unrecognized arguments", self.call(*args, expected=2).stderr)
        self.assertFalse((self.root / ".agent/runs").exists())

    def test_start_and_lookup_share_raw_override_validation(self):
        path = self.area / "overrides.json"
        resolved = self.call("roles", "coordinator")
        for value, diagnostic in (
                ("{", "Cannot load caller overrides"),
                (json.dumps(resolved), "must contain a roles object"),
                ('{"roles":{"builder":{"effort":"unknown"}}}', "explicit reasoning effort"),
                ('{"roles":{"builder":{"runtime":"claude-code"}}}', "requires a concrete model"),
                ('{"roles":{"builder":{"runtime":"claude-code","model":"claude-opus-5-5"}}}',
                 "supply an explicit effort"),
                ('{"roles":{"builder":{"sources":{}}}}', "supports runtime, model and effort"),
                ('{"roles":{"worker":{"effort":"low"}}}', "unknown role"),
        ):
            with self.subTest(value=value):
                path.write_text(value)
                for command in (self.start_args(), ("roles", "coordinator")):
                    refused = self.call(*command, "--overrides", str(path), expected=2)
                    self.assertIn(diagnostic, refused.stderr)
                self.assertEqual(list(self.runs.glob("*/")), [])
        path.write_text(json.dumps(resolved))
        self.call(*self.start_args(), "--role-settings", str(path), expected=2)
        path.unlink()
        self.call(*self.start_args(), "--overrides", str(path), expected=2)
        self.assertEqual(list(self.runs.glob("*/")), [])

    def test_start_uses_current_sources_even_when_values_match(self):
        before = self.call("roles", "coordinator")
        self.project_roles({"builder": {"runtime": "codex", "effort": "high"}})
        self.create_run()
        self.assertEqual(self.state()["role_settings"]["builder"], before["role_settings"]["builder"] | {
            "sources": {"runtime": "project", "model": "shipped", "effort": "project"},
        })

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

    def test_coordinator_threads_share_a_root_session_with_independent_ownership(self):
        root_session = "00000000-0000-4000-8000-000000000001"
        first = "00000000-0000-4000-8000-000000000002"
        second = "00000000-0000-4000-8000-000000000003"
        with patch.dict(os.environ, {"CODEX_SESSION_ID": root_session, "CODEX_THREAD_ID": first}):
            self.start()
            original, = self.state()["sessions"]
            self.assertEqual((original["session_id"], original["thread_id"]), (root_session, first))
            with patch.dict(os.environ, {"CODEX_THREAD_ID": second}):
                self.assertIn("different Coordinator", self.call("integrate", expected=2).stderr)
                self.call("resume", "--takeover")
                resumed = self.state()["sessions"][-1]
                self.assertEqual((resumed["session_id"], resumed["thread_id"]), (root_session, second))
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
                    for command in (("dispatch",), ("report", "builder", str(self.assignment)),
                                    ("cancel", "Delayed cancellation"),
                                    ("integrate",), ("repair",),
                                    ("complete",)):
                        refused = self.call(*command, expected=2)
                        self.assertIn("different Coordinator", refused.stderr)
                        self.assertIn("resume --takeover", refused.stderr)
                    self.assertEqual(state_file.read_bytes(), before)
                    self.assertFalse(list(self.directory.glob("artifacts/claude-*")))
                    resumed = self.call("resume")
                    self.assertEqual(resumed["run_id"], self.run_id)
                    self.assertIn("resume --takeover", resumed["next_action"])
                    self.assertEqual(state_file.read_bytes(), before)
                    self.call("resume", "--takeover")
                    session = self.state()["sessions"][-1]
                    field = "thread_id" if identity == "CODEX_THREAD_ID" else "session_id"
                    self.assertEqual(session[field], first)
                with patch.dict(os.environ, common | {identity: second}):
                    self.assertIn("different Coordinator", self.call("integrate", expected=2).stderr)
                self.call("cancel")

    def test_returning_coordinator_can_take_over_to_repair_a_changed_checkout(self):
        with patch.dict(os.environ, {"CODEX_THREAD_ID": str(uuid.uuid4())}):
            self.start()
            self.call("repair")
            self.call("integrate")
            self.report()
        before = self.state()
        (self.root / "code.py").write_text("# uncommitted repair\n")
        with patch.dict(os.environ, {"CODEX_THREAD_ID": str(uuid.uuid4())}):
            resumed = self.call("resume")
            self.assertIn("resume --takeover", resumed["next_action"])
            self.assertTrue(resumed["mismatches"])
            self.assertIn("different Coordinator", self.call("repair", expected=2).stderr)
            self.call("resume", "--takeover")
            for key in ("phase", "candidate", "run_repairs", "checks", "active_verifier"):
                self.assertEqual(self.state()[key], before[key])
            self.assertIn("Pinned candidate", self.call("integrate", expected=2).stderr)
            self.call("repair")
            self.assertIsNone(self.state()["candidate"])
            self.assertIsNone(self.state()["active_verifier"])
            self.assertEqual(self.state()["run_repairs"], 2)

    def test_mismatched_helper_cannot_take_over_the_active_run(self):
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        original, replacement = (str(uuid.uuid4()) for _ in range(2))
        with patch.dict(os.environ, {"CODEX_THREAD_ID": original}):
            self.start()
        state = self.state()
        record, handoff = (self.directory / name for name in ("run.json", "handoff.md"))
        before = record.read_bytes(), handoff.read_bytes()
        module = self.framework / "neumann_factory/role.py"
        module.write_bytes(module.read_bytes() + b"\n# Mismatched helper.\n")
        with patch.dict(os.environ, {"CODEX_THREAD_ID": replacement}):
            refused = self.call("resume", "--takeover", expected=2)
            self.assertIn("Helper differs from selected Factory revision " + state["framework_revision"], refused.stderr)
            self.assertEqual((record.read_bytes(), handoff.read_bytes()), before)
            inspected = self.call("resume")
            self.assertEqual(inspected["run_id"], self.run_id)
            self.assertEqual(inspected["framework_revision"], state["framework_revision"])
            self.assertEqual(inspected["role_settings"], state["role_settings"])
            self.assertIn("Helper differs", inspected["mismatches"][0])
            self.assertEqual(record.read_bytes(), before[0])
        with patch.dict(os.environ, {"CODEX_THREAD_ID": original}):
            self.call("cancel")
        self.assertIn("No active run", self.call("resume", expected=2).stderr)

    def test_deleted_configured_guide_allows_repair_and_new_assignment_then_reintegration(self):
        guide = self.root / "readme.md"
        guide.write_text("Project guide.\n")
        self.config_path.write_text(json.dumps(self.config | {"documents": ["requirements.md", guide.name]}))
        commit(self.root)
        self.start()
        assignment = self.area / "replacement.md"
        assignment.write_text("Recover the project guide before verification.")
        for recovery in (("repair",), ("repair", "--assignment", str(assignment))):
            with self.subTest(recovery=recovery[0]):
                self.report()
                pinned = self.state()
                guide.unlink()
                resumed = self.call("resume")
                missing = "Missing configured project guide: readme.md"
                self.assertIn(missing, resumed["mismatches"])
                self.assertIn("repair", resumed["next_action"])
                self.assertIn("repair --assignment FILE", resumed["next_action"])
                self.assertIn(missing, self.call("integrate", expected=2).stderr)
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
                                        result=recovered)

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
                self.assert_next_action("Obtain a fresh Verifier review", result=integrated)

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
            ("symlink", ("repair", "--assignment", str(assignment))),
        ):
            with self.subTest(replacement=replacement):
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
                self.assertIn("repair", resumed["next_action"])
                self.assertIn("repair --assignment FILE", resumed["next_action"])
                self.assertIn(problem, self.call("integrate", expected=2).stderr)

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
        defaults = self.call("roles")["role_settings"]
        self.start()
        self.assertEqual(self.state()["role_settings"], defaults)
        self.assertFalse(self.call("resume")["mismatches"])
        self.call("resume", "--takeover")
        initial, resumed = self.state()["sessions"]
        self.assertEqual((initial["session_id"], resumed["session_id"]), ("unknown", "unknown"))
        for session in (initial, resumed):
            self.assertEqual(session["role"], "coordinator")
            self.assertEqual(session["observed"], dict.fromkeys(("runtime", "model", "effort"), "unknown"))
            self.assertFalse(session["mismatches"])
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_interactive_coordinator_differences_do_not_change_choices_or_block_delivery(self):
        override = self.role_file({"builder": {"effort": "low"}})
        selection = self.call("roles", "coordinator", "--overrides", override)
        session_id = "00000000-0000-4000-8000-000000000010"
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": session_id}):
            self.start("--overrides", override)
        Path(override).unlink()
        initial, = self.state()["sessions"]
        self.assertEqual(initial["session_id"], session_id)
        self.assertEqual(initial["requested"], {"runtime": "codex", "model": "gpt-6.2-sol", "effort": "high"})
        self.assertEqual(initial["observed"], {"runtime": "claude-code", "model": "unknown", "effort": "unknown"})
        self.assertEqual(initial["mismatches"], ["runtime: requested codex, observed claude-code"])
        self.assertNotIn("user_confirmed", initial)
        self.assertFalse(self.call("resume")["mismatches"])
        with patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": session_id}):
            self.call("resume", "--takeover")
        self.assertEqual(self.state()["role_settings"], selection["role_settings"])
        self.report(session_id="verified")
        self.assertEqual(self.call("complete")["phase"], "complete")
        self.assertEqual(self.state()["role_settings"], selection["role_settings"])

    def test_dispatched_coordinator_capture_still_requires_saved_settings(self):
        settings = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
        self.start(*self.start_settings({"coordinator": settings}))
        self.fixture_executable("claude")
        env = dict(os.environ, PATH=str(self.area) + os.pathsep + os.environ["PATH"],
                   FACTORY_FIXTURE_EXIT="0", FACTORY_OBSERVED_EFFORT="low")
        launch = self.dispatch("--role", "coordinator", env=env, expected=2)
        self.assertIn("effort: requested high, observed low", json.loads(launch.stdout)["return_problem"])
        self.assertIn("settings mismatch", self.call("integrate", expected=2).stderr)
        self.call("resume", "--takeover")
        self.assertEqual(self.call("integrate")["checks"], [])

    def test_start_resolves_current_defaults_and_saves_repair_choices(self):
        override = self.role_file({"coordinator": {"effort": "medium"}, "builder": {"model": "gpt-6-luna"}})
        args = ("--overrides", override)
        earlier = self.call("roles", "coordinator", *args)
        begin = self.start_args()
        self.project_roles({"coordinator": {"runtime": "codex", "model": "gpt-6.2-astra"}})
        with patch.dict(os.environ, {"CODEX_THREAD_ID": "00000000-0000-4000-8000-000000000010"}):
            self.create_run(*args)
        saved = self.state()["role_settings"]
        self.assertNotEqual(saved, earlier["role_settings"])
        self.assertEqual(saved["coordinator"]["model"], "gpt-6.2-astra")
        self.assertEqual(saved["coordinator"]["sources"]["model"], "project")
        self.assertEqual(saved["coordinator"]["sources"]["effort"], "caller")
        Path(override).unlink()
        self.assertEqual(self.state()["sessions"][0]["observed"], {
            "runtime": "codex", "model": "unknown", "effort": "unknown",
        })
        self.project_roles({"coordinator": {"runtime": "codex", "model": "gpt-6.2-sol"},
                            "builder": {"runtime": "codex", "model": "gpt-6.2-astra"}})
        self.assertFalse(self.call("resume")["mismatches"])
        self.user_defaults.parent.mkdir(parents=True)
        self.role_file({"builder": {"runtime": "codex", "model": "gpt-6.2-astra"}}, self.user_defaults)
        self.assertFalse(self.call("resume")["mismatches"])
        self.call("integrate")
        self.call("repair")
        resumed = self.call("resume")
        self.assertEqual(resumed["role_settings"]["builder"]["model"], "gpt-6-luna")
        self.assertEqual(resumed["role_settings"], saved)
        self.call("cancel", "Builder exit confirmed")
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
        self.assertIn(candidate_drift, self.call("integrate", expected=2).stderr)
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
        self.assertFalse(any(check["eligible"] for check in self.state()["checks"]))
        self.assertIn("clean committed candidate", self.call("integrate", expected=2).stderr)
        commit(self.root)
        self.call("integrate")
        integrated = self.state()
        for field in ("config", "inputs", "accepted_input_fingerprint", "role_settings"):
            self.assertEqual(integrated[field], initial[field])
        self.assertTrue(integrated["checks"][-1]["eligible"])
        self.assertFalse(self.call("resume")["mismatches"])
        with patch.dict(os.environ, env):
            launch = self.call("dispatch", "--role", "verifier")
        self.assertEqual(self.state()["active_verifier"], launch["report_id"])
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

    def test_dispatch_uses_saved_settings_and_registers_the_report(self):
        settings = {"runtime": "claude-code", "model": "claude-sonnet-5", "effort": "medium"}
        self.start(*self.start_settings({"verifier": settings}))
        before = self.state()
        self.fixture_executable("claude")
        env = {"PATH": str(self.area) + os.pathsep + os.environ["PATH"], "FACTORY_FIXTURE_EXIT": "0",
               "FACTORY_EXPECTED_MODEL": settings["model"], "FACTORY_EXPECTED_EFFORT": settings["effort"]}
        with patch.dict(os.environ, env):
            record = json.loads(self.dispatch(expected=0).stdout)
        self.assertEqual(record["worker_role"], "verifier")
        self.assertEqual(record["requested"], settings)
        state = self.state()
        self.assertEqual(state["checks"], before["checks"])
        self.assertEqual(state["active_verifier"], record["report_id"])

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
        self.assertIsNotNone(record["report_id"])
        source.write_text("print('committed')\n")
        git(self.root, "add", "code.py")
        self.call("integrate")
        with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"],
                                     "FACTORY_FIXTURE_EXIT": "0"}):
            record = self.call("dispatch", "--role", "observer")
        capture = Path(record["capture_directory"])
        diff = (capture / "review.diff").read_text()
        self.assertIn(f"from run start {base} to pinned candidate {head}", diff)
        self.assertIn("+print('committed')", diff)
        self.assertNotIn("Tracked working-tree changes", diff)
        self.assertIn(f"Pinned candidate: {head}\n", (capture / "prompt.md").read_text())
        self.assertFalse((self.area / "diff-called").exists())

        source.write_text("print('drift after integration')\n")
        pinned = self.state()
        refused = self.dispatch(expected=2)
        self.assertIn("Pinned candidate HEAD or working-tree contents changed.", refused.stderr)
        self.assertEqual(self.state(), pinned)

    def test_review_dispatch_revalidates_after_subscription_preflight(self):
        self.start()
        executable = self.fixture_executable("claude")
        shebang, fixture = executable.read_text().split("\n", 1)
        original = (self.root / "code.py").read_bytes()
        for action, message in (
            ("Path('code.py').write_text('changed during preflight')", "Pinned candidate"),
            ("subprocess.run(['git', 'commit', '--allow-empty', '-qm', 'moved'], check=True)", "Pinned candidate"),
        ):
            with self.subTest(action=action):
                executable.write_text(shebang + "\n" + dedent(f"""\
                    from pathlib import Path
                    import subprocess
                    import sys
                    if sys.argv[1:3] == ['auth', 'status']:
                        {action}
                    """) + fixture)
                before = self.state()
                self.assertIn(message, self.dispatch(env=self.worker_env(), expected=2).stderr)
                self.assertEqual(self.state(), before)
                self.assertFalse(list(self.directory.glob("artifacts/claude-*")))
                (self.root / "code.py").write_bytes(original)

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
        self.assertEqual(self.state()["checks"], before["checks"])
        self.assertIn("Pinned candidate", self.state()["sessions"][-1]["return_problem"])

    def test_review_dispatch_preserves_drift_detected_on_worker_return(self):
        self.start()
        executable = self.fixture_executable("claude")
        shebang, fixture = executable.read_text().split("\n", 1)
        source = self.root / "code.py"
        original = source.read_bytes()
        executable.write_text(shebang + "\n" + dedent("""\
            from pathlib import Path
            import sys
            if sys.argv[1] == '-p':
                Path('code.py').write_text('dirty on return')
            """) + fixture)
        refused = self.dispatch(env=self.worker_env(), expected=2)
        source.write_bytes(original)
        result = json.loads(refused.stdout)
        self.assertIn("Pinned candidate", result["review_problem"])
        self.assertEqual(result["exit_status"], 0)
        capture = Path(result["capture_directory"])
        outcome = json.loads((capture / "events.jsonl").read_text().splitlines()[-1])
        self.assertIn("Pinned candidate", outcome["review_problem"])
        self.assertIn("review became invalid", self.report(session_id=result["claude_session_id"],
                      review_id=result["dispatch_id"], expected=2).stderr)
        self.assertIsNone(self.state()["active_verifier"])

    def test_building_verifier_cannot_be_reused_after_integration(self):
        self.create_run()
        self.fixture_executable("claude")
        result = self.dispatch("--role", "verifier", env=self.worker_env(), expected=2)
        captured = json.loads(result.stdout)
        self.assertIsNone(captured["report_id"])
        self.assertIsNone(self.state()["active_verifier"])
        self.call("integrate")
        self.assertIn("current integrated candidate", self.report(session_id=captured["claude_session_id"],
                      review_id=captured["dispatch_id"], expected=2).stderr)
        fresh = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.assertEqual(self.state()["active_verifier"], fresh["report_id"])
        self.call("complete")

    def test_native_verifier_reuses_conversation_with_fresh_evidence_after_repair(self):
        self.start()
        self.report(session_id="native-first", verdict="fail")
        original = self.state()["reports"][-1]
        first = self.state()["checks"][0]["id"]
        self.call("repair")
        self.call("integrate")
        self.assertIn("latest result", self.call("report", "verifier", str(self.directory / original["path"]),
                      "--session-id", "native-first", expected=2).stderr)
        self.assertIn("latest result", self.report(expected=2, evidence_ids=[first]).stderr)
        self.assertIn("inputs are stale", self.report(expected=2, accepted_input_fingerprint="0" * 64).stderr)
        self.report(session_id="native-first")
        first, second = self.state()["reports"]
        self.assertNotEqual(first["session_index"], second["session_index"])
        self.call("complete")

    def test_native_review_id_orders_returns_on_the_same_candidate_and_checks(self):
        self.start()
        self.fixture_executable("claude")
        self.dispatch(env=self.worker_env(), expected=0)
        stale = self.area / "stale-native.json"
        stale.write_bytes(self.verifier_file().read_bytes())
        self.dispatch(env=self.worker_env(), expected=0)
        self.assertIn("review ID is stale", self.call("report", "verifier", str(stale), expected=2).stderr)

        token = self.call("resume")["verifier_review_id"]
        failing = self.report(review_id=token, verdict="fail", session_id="native-review")
        snapshot = self.state()
        self.assertIn("Conflicting report session IDs",
                      self.report(review_id=token, verdict="fail", session_id="other-review", expected=2).stderr)
        self.assertIn("differ from the producer", self.report(review_id=token, session_id="native-review",
                                                             expected=2).stderr)
        self.assertEqual(snapshot, self.state())
        passing = self.report(session_id="native-review")
        old = self.directory / snapshot["reports"][-1]["path"]
        retry = self.call("report", "verifier", str(old), "--session-id", "native-review")
        self.assertEqual(retry["report_id"], failing["report_id"])
        self.assertEqual(self.state()["active_verifier"], passing["report_id"])
        self.assertEqual(len(self.state()["reports"]), 4)
        self.call("complete")

    def test_claude_verifier_continues_after_repair_and_revised_assignment(self):
        self.start()
        self.fixture_executable("claude")
        first = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_VERDICT="fail"), expected=0).stdout)
        self.call("complete", expected=2)
        first_path = Path(first["capture_directory"])
        original = {path: path.read_bytes() for path in first_path.iterdir()}
        earlier_report = self.directory / self.state()["reports"][-1]["path"]
        self.call("repair")
        (self.root / "code.py").write_text("print('repaired')\n")
        commit(self.root)
        self.call("integrate")
        second = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_VERDICT="fail"), expected=0).stdout)
        self.assignment.write_text("Revised assignment under the original agreement.")
        self.call("repair", "--assignment", str(self.assignment))
        self.call("integrate")
        third = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.assertEqual({item["claude_session_id"] for item in (first, second, third)}, {first["claude_session_id"]})
        self.assertEqual(len({item["dispatch_id"] for item in (first, second, third)}), 3)
        self.assertEqual(len({item["capture_directory"] for item in (first, second, third)}), 3)
        self.assertEqual(len({item["report_id"] for item in (first, second, third)}), 3)
        self.assertEqual((second["assignment_id"], second["attempt"]), (1, 2))
        self.assertEqual((third["assignment_id"], third["attempt"]), (2, 1))
        self.assertEqual({path: path.read_bytes() for path in original}, original)
        self.assertIn(str(earlier_report), (Path(second["capture_directory"]) / "prompt.md").read_text())
        self.call("report", "verifier", str(earlier_report), "--session-id", first["claude_session_id"], expected=2)
        self.assertEqual(self.call("complete")["verifier_report"], third["report_id"])

    def test_claude_verifier_rejects_old_report_from_the_right_conversation(self):
        self.start()
        self.fixture_executable("claude")
        first = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        previous = (self.directory / self.state()["reports"][-1]["path"]).read_text()
        replay = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_RESULT=previous), expected=2).stdout)
        self.assertEqual(replay["claude_session_id"], first["claude_session_id"])
        self.assertIn("review ID does not match", replay["return_problem"])
        self.call("complete", expected=2)
        fresh = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.assertNotEqual(fresh["claude_session_id"], first["claude_session_id"])
        self.call("complete")

    def test_claude_verifier_missing_conversation_falls_back_and_explicit_role_starts_fresh(self):
        self.start()
        self.fixture_executable("claude")
        first = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        fallback = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_UNAVAILABLE="1"),
                                            expected=0).stdout)
        failed = self.directory / "artifacts" / ("claude-" + fallback["fallback_from"])
        failure = json.loads((failed / "invocation.json").read_bytes())
        self.assertTrue(failure["resume_unavailable"])
        self.assertEqual(first["claude_session_id"], failure["claude_session_id"])
        self.assertNotEqual(first["claude_session_id"], fallback["claude_session_id"])
        self.assertEqual(first["requested"], fallback["requested"])
        self.assertEqual(len(self.state()["reports"]), 2)
        self.assertEqual(self.state()["active_verifier"], fallback["report_id"])
        explicit = json.loads(self.dispatch("--role", "verifier", env=self.worker_env(), expected=0).stdout)
        self.assertFalse(explicit["resumed"])
        self.assertNotEqual(explicit["claude_session_id"], fallback["claude_session_id"])
        self.call("complete")

    def test_claude_verifier_interruption_and_unknown_outcome_do_not_resume(self):
        self.start()
        self.fixture_executable("claude")
        initial = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        interrupted = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_INTERRUPT="1"),
                                               expected=130).stdout)
        self.assertTrue(interrupted["interrupted"])
        self.assertEqual(interrupted["claude_session_id"], initial["claude_session_id"])
        fresh = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.assertNotEqual(fresh["claude_session_id"], initial["claude_session_id"])
        self.hold_checkout_lock_on_return(self.area / "claude")
        unknown = json.loads(self.dispatch(env=self.worker_env(FACTORY_HOLD_LOCK="1"), expected=2).stdout)
        self.assertTrue(unknown["recoverable_capture"])
        self.assertEqual(unknown["claude_session_id"], fresh["claude_session_id"])
        self.wait_for_fixture_lock()
        self.assertEqual(self.state()["active_verifier"], fresh["report_id"])
        self.assertIn("awaiting a valid return", self.call("complete", expected=2).stderr)
        next_review = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.assertNotEqual(next_review["claude_session_id"], fresh["claude_session_id"])
        self.call("complete")

    def test_claude_verifier_concurrent_review_reservations_order_returns(self):
        self.start()
        worker = self.fixture_executable("claude")
        initial = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        hook = dedent("""\
            if label := os.environ.get("FACTORY_REVIEW_GATE"):
                import time
                gate = Path(__file__).with_name(label)
                gate.touch()
                deadline = time.monotonic() + 20
                while not gate.with_suffix(".release").exists() and time.monotonic() < deadline:
                    time.sleep(0.02)
                assert gate.with_suffix(".release").exists()
            """)
        worker.write_text(worker.read_text().replace("result = os.environ.get", hook + "result = os.environ.get", 1))
        command = [sys.executable, str(self.framework / "neumann-factory"), "--project", str(self.root), "dispatch"]

        def start_review(label):
            process = subprocess.Popen(command, env=self.worker_env(FACTORY_REVIEW_GATE=label),
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.addCleanup(process.communicate, timeout=25)
            gate = self.area / label
            self.addCleanup(gate.with_suffix(".release").touch, exist_ok=True)
            deadline = time.monotonic() + 10
            while not gate.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(gate.exists())
            return process

        earlier = start_review("earlier")
        later = start_review("later")
        (self.area / "earlier.release").touch()
        out, err = earlier.communicate(timeout=10)
        self.assertEqual(earlier.returncode, 2, err.decode())
        earlier_capture = json.loads(out)
        self.assertTrue(earlier_capture["resumed"])
        self.assertIn("Capture is stale", earlier_capture["return_problem"])
        self.assertEqual(self.state()["active_verifier"], initial["report_id"])
        self.assertIn("awaiting a valid return", self.call("complete", expected=2).stderr)
        (self.area / "later.release").touch()
        out, err = later.communicate(timeout=10)
        self.assertEqual(later.returncode, 0, err.decode())
        later_capture = json.loads(out)
        self.assertFalse(later_capture["resumed"])
        self.assertEqual(self.call("complete")["verifier_report"], later_capture["report_id"])

    def test_claude_verifier_isolates_conversations_by_run_checkout_and_role(self):
        selection = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
        self.project_roles({"builder": selection, "observer": selection})
        self.create_run()
        self.fixture_executable("claude")
        builder = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.call("integrate")
        self.assertIn("different role", self.report(session_id=builder["claude_session_id"], expected=2).stderr)
        first = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        observer = json.loads(self.dispatch("--role", "observer", env=self.worker_env(), expected=0).stdout)
        second = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        self.assertEqual(first["claude_session_id"], second["claude_session_id"])
        self.call("cancel")
        self.start()
        self.assertIn("another run", self.report(session_id=first["claude_session_id"], expected=2).stderr)
        replacement = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)

        other = self.area / "other"
        git(self.root, "clone", "--local", str(self.root), str(other))
        self.call(*self.start_args(), root=other)
        self.call("integrate", root=other)
        with patch.dict(os.environ, self.worker_env()):
            separate = self.call("dispatch", root=other)
        identities = {item["claude_session_id"] for item in (builder, observer, first, replacement, separate)}
        self.assertEqual(len(identities), 5)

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
        self.assertFalse(list(self.directory.glob("artifacts/claude-*")))

    def test_dispatch_return_stays_on_original_run_after_replacement(self):
        self.start()
        old = self.directory
        executable = self.fixture_executable("claude")
        shebang, fixture = executable.read_text().split("\n", 1)
        cancel = (sys.executable, str(self.framework / "neumann-factory"), "cancel")
        start = (sys.executable, str(self.framework / "neumann-factory"), *self.start_args())
        executable.write_text(shebang + "\n" + dedent(f"""\
            import subprocess
            import sys
            if sys.argv[1] == '-p':
                subprocess.run({cancel!r}, check=True, capture_output=True)
                subprocess.run({start!r}, check=True, capture_output=True)
            """) + fixture)
        result = json.loads(self.dispatch(env=self.worker_env(), expected=2).stdout)
        self.assertIn("no longer active", result["return_problem"])
        original = json.loads((old / "run.json").read_bytes())
        self.assertEqual(original["phase"], "cancelled")
        self.assertEqual(original["reports"], [])
        self.assertEqual(original["sessions"][-1]["session_id"], result["claude_session_id"])
        self.assertEqual(original["sessions"][-1]["attempt"], 1)
        active = self.call("resume")
        replacement = json.loads((self.runs / active["run_id"] / "run.json").read_bytes())
        self.assertEqual(replacement["reports"], [])
        self.assertEqual(len(replacement["sessions"]), 1)

    def test_dispatch_refuses_removed_inputs_and_wrong_runtime_before_calling_claude(self):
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
            self.assertFalse(marker.exists())
            self.assertFalse(list(self.directory.glob("artifacts/claude-*")))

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
        binding_snapshot.unlink()
        self.assertIn("Snapshot/assignment altered or missing", " ".join(self.call("resume")["mismatches"]))
        binding_snapshot.write_bytes(binding.read_bytes())
        self.assertFalse(self.call("resume")["mismatches"])
        self.call("integrate")
        self.fixture_executable("claude")
        with patch.dict(os.environ, env | {"FACTORY_FIXTURE_EXIT": "0"}):
            self.dispatch("--role", "verifier", expected=0)
        binding_snapshot, = [item for item in self.state()["inputs"] if item["role"] == "binding"]
        (self.directory / binding_snapshot["path"]).unlink()
        self.assertEqual(self.call("cancel")["phase"], "cancelled")

    def test_default_verifier_refuses_binding_snapshot_damage_and_head_drift(self):
        self.start("--accepted-revision", "HEAD", changes=("requirements.md", "AGENTS.md"))
        state = self.state()
        self.assertTrue(state["checks"][0]["eligible"])
        binding, = [item for item in state["inputs"] if item["role"] == "binding"]
        snapshot = self.directory / binding["path"]
        original = snapshot.read_bytes()
        record = self.directory / "run.json"
        before = record.read_bytes()
        marker = self.area / "called"
        claude = self.area / "claude"
        claude.write_text(f"#!{sys.executable}\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\n")
        claude.chmod(0o700)
        env = self.worker_env()
        snapshot.unlink()
        for damage in ("absent", "altered"):
            with self.subTest(snapshot=damage):
                if damage == "altered":
                    snapshot.write_bytes(original + b"Altered\n")
                refused = self.dispatch(env=env, expected=2)
                self.assertIn("Snapshot/assignment altered or missing: " + binding["path"], refused.stderr)
                self.assertEqual(record.read_bytes(), before)
                self.assertFalse(marker.exists())
                self.assertFalse(list(self.directory.glob("artifacts/claude-*")))
        snapshot.write_bytes(original)
        git(self.root, "commit", "--allow-empty", "-qm", "Move HEAD without changing files")
        self.assertEqual(git(self.root, "status", "--porcelain"), "")
        refused = self.dispatch(env=env, expected=2)
        self.assertIn("Pinned candidate HEAD or working-tree contents changed.", refused.stderr)
        self.assertEqual(record.read_bytes(), before)
        self.assertFalse(marker.exists())
        self.assertFalse(list(self.directory.glob("artifacts/claude-*")))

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
            self.assertIn("reported a settings mismatch", first["return_problem"])
            self.assertEqual(self.state()["sessions"][-1]["requested"], first["requested"])
            self.assertEqual(self.state()["sessions"][-1]["observed"], first["observed"])
            self.assertIn("reported a settings mismatch", self.report(expected=2).stderr)
            self.assertIsNone(self.state()["active_verifier"])
            with patch.dict(os.environ, {"FACTORY_OBSERVED_EFFORT": "high"}):
                matched = json.loads(self.dispatch(*launch, expected=0).stdout)
            self.assertEqual(matched["observed"], matched["requested"])
            second = json.loads(self.dispatch(*launch, expected=0).stdout)
            self.assertEqual(second["observed"], second["requested"] | {"effort": "unknown"})
            self.assertNotEqual(second["claude_session_id"], first["claude_session_id"])
            self.assertEqual(self.state()["active_verifier"], second["report_id"])
            self.assertEqual(self.call("complete")["phase"], "complete")

    def test_native_verifier_conflicts_and_failed_capture_cannot_be_submitted(self):
        self.start()
        self.fixture_executable("claude")
        failed = json.loads(self.dispatch(env=self.worker_env(FACTORY_FIXTURE_DUPLICATE_RESULT="1"),
                                          expected=2).stdout)
        identity = failed["claude_session_id"]
        self.assertIn("single final result", failed["return_problem"])
        self.assertIn("Conflicting report session IDs",
                      self.report(session_id="native-retry", session={"session_id": identity}, expected=2).stderr)
        self.assertIn("single final result",
                      self.report(session_id=identity, review_id=failed["dispatch_id"], expected=2).stderr)
        self.assertIn("concrete identity", self.report(expected=2).stderr)
        capture = Path(failed["capture_directory"])
        capture.rename(capture.with_name("displaced-capture"))
        self.assertIn("original captured Verifier review", self.report(session_id=identity, expected=2).stderr)
        self.assertEqual(self.state()["reports"], [])
        self.report(session_id="native-retry")
        self.assertEqual(self.state()["sessions"][-1]["observed"]["model"], "unknown")
        self.call("complete")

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
        supplied = dict(self.config, roles={"builder": {"runtime": "codex", "effort": "low"}})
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
        self.assertEqual(self.call("roles")["framework_revision"], git(self.framework, "rev-parse", "HEAD"))

        del supplied["project_id"]
        supplied["framework_ref"] = self.config["framework_ref"]
        self.config_path.write_text(json.dumps(supplied))
        self.call("init")
        self.assertEqual(json.loads(self.config_path.read_bytes()), supplied | {"project_id": "project"})
        commit(self.root)
        self.start()
        state = self.state()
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
        self.assertEqual(state["config"], json.loads(raw))
        project_files = [entry["source"] for entry in state["inputs"] if entry["role"] != "framework"]
        self.assertCountEqual(project_files, [".agent/project.json", "AGENTS.md", "docs/policy.md", "requirements.md"])
        snapshot = next(entry for entry in state["inputs"] if entry["role"] == "configuration")
        self.assertEqual((self.directory / snapshot["path"]).read_bytes(), raw)
        for identity, cwd, timeout in (("unit", ".", 300), ("local", "docs", 7)):
            evidence = next(check for check in state["checks"] if check["check_id"] == identity)
            self.assertTrue(evidence["eligible"])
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
            {"project_id": ""}, {"framework_ref": "HEAD"}, {"roles": []},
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

    def test_attachment_and_start_reject_obsolete_repair_limit(self):
        project = self.area / "unattached"
        make_repo(project)
        target = project / ".agent/project.json"
        target.parent.mkdir()
        (project / "requirements.md").write_text("Authoritative requirements.\n")
        message = "Remove the obsolete repair_limit setting from .agent/project.json."
        for value in (0, 2, 10, None, True):
            with self.subTest(value=value):
                unattached = json.dumps({"documents": self.config["documents"],
                                         "checks": self.config["checks"], "repair_limit": value}).encode()
                target.write_bytes(unattached)
                self.assertIn(message, self.call("init", root=project, expected=2).stderr)
                self.assertEqual(target.read_bytes(), unattached)
                self.assertFalse((project / ".gitignore").exists())
                self.assertFalse((project / ".agent/runs").exists())

                attached = json.dumps(dict(self.config, repair_limit=value)).encode()
                self.config_path.write_bytes(attached)
                self.assertIn(message, self.call(*self.start_args(), expected=2).stderr)
                self.assertEqual(self.config_path.read_bytes(), attached)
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
        self.assertEqual(self.call("resume")["mismatches"], [])
        commit(self.root)
        self.call("integrate")
        self.assertEqual(state["accepted_input_fingerprint"], self.state()["accepted_input_fingerprint"])
        self.assertEqual(self.state()["accepted_revision"], accepted)
        self.assertIn("accepted canonical inputs", self.report(requirement_references=["tasks.md"], expected=2).stderr)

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

    def test_revised_agreement_requires_linked_run_and_fresh_evidence(self):
        scenario = self.root / "scenario.md"
        scenario.write_text("Agreed scenario.")
        commit(self.root)
        original = git(self.root, "rev-parse", "HEAD")
        self.start("--accepted-revision", original, changes=("requirements.md", scenario.name))
        self.report(requirement_references=[scenario.name])
        before = self.state()
        old = self.directory
        scenario.write_text("Explicitly approved revised scenario.")
        commit(self.root)
        revised = git(self.root, "rev-parse", "HEAD")
        self.assertIn(scenario.name, self.call("complete", expected=2).stderr)
        self.assertIn("--accepted-revision", self.call("integrate", "--accepted-revision", revised, expected=2).stderr)
        self.assertEqual(self.state(), before)
        self.call("cancel", "Revised scenario")
        self.assignment.write_text(f"Replaces {self.run_id} for revised scenario.")
        self.start("--accepted-revision", revised, changes=("requirements.md", scenario.name))
        state = self.state()
        self.assertNotEqual(state["accepted_input_fingerprint"], before["accepted_input_fingerprint"])
        self.assertNotEqual(state["checks"][0]["id"], before["checks"][0]["id"])
        self.assertEqual(state["reports"], [])
        prior = json.loads((old / "run.json").read_bytes())
        self.assertEqual(prior["checks"], before["checks"])
        self.assertEqual(prior["inputs"], before["inputs"])
        self.assertEqual(prior["reports"], before["reports"])
        self.report(requirement_references=[scenario.name])
        self.call("complete")

    def test_resume_is_read_only_and_reconstructs_after_restart(self):
        self.start()
        state_path = self.directory / "run.json"
        # A saved instruction is never used to derive current guidance.
        state_path.write_text(json.dumps(self.state() | {"next_action": "Dispatch again from stale guidance"}))
        before = (self.directory / "run.json").read_bytes()
        (self.directory / "handoff.md").unlink()
        result = self.call("resume")
        self.assertEqual(before, (self.directory / "run.json").read_bytes())
        text = (self.directory / "handoff.md").read_text()
        for expected in ("Implement R1", "unit passed", result["next_action"], "requirements.md"):
            self.assertIn(expected, text)
        self.assertIn("Obtain a fresh Verifier review", result["next_action"])
        self.assertNotIn("Dispatch again", text)
        self.assertFalse(result["mismatches"])
        requirements = self.root / "requirements.md"
        original = requirements.read_bytes()
        requirements.write_text("Changed requirements.")
        drift = self.call("resume")
        self.assertTrue(drift["mismatches"])
        self.assertIn("Restore protected inputs", drift["next_action"])
        self.assertEqual(before, (self.directory / "run.json").read_bytes())
        old_paths = [x["path"] for x in self.state()["inputs"]]
        self.assertIn("Accepted agreement changed", self.call("integrate", expected=2).stderr)
        requirements.write_bytes(original)
        restored = self.call("resume")
        self.assertTrue(all((self.directory / p).exists() for p in old_paths))
        self.assertFalse(restored["mismatches"])
        self.assertIn("Obtain a fresh Verifier review", restored["next_action"])

    def test_resume_refuses_run_record_copied_from_another_checkout(self):
        self.start()
        second = self.area / "other"
        git(self.root, "worktree", "add", "--detach", str(second), "HEAD")
        copied = second / self.directory.relative_to(self.root)
        shutil.copytree(self.directory, copied)

        refusal = self.call("resume", root=second, expected=2)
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
                resumed = self.call("resume")
                self.assertEqual(resumed["phase"], "building")
                self.assertIsNone(resumed["candidate"])
                self.assertTrue(resumed["checkout"]["status"])
                self.assertIn("Snapshot/assignment altered or missing: assignments/001.md", resumed["mismatches"])
                self.assertNotIn("Dispatch the Builder directly", resumed["next_action"])
                self.assertEqual(self.state(), before)
        self.assertIn("Snapshot/assignment altered or missing", self.call("integrate", expected=2).stderr)
        saved.write_bytes(original)
        self.call("resume")
        resumed = self.call("resume")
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
        resumed = self.call("resume")
        self.assertEqual(resumed["phase"], "building")
        self.assertIn(delta.name, " ".join(resumed["mismatches"]))
        self.assertNotIn("Dispatch the Builder directly", resumed["next_action"])
        self.assertIn(delta.name, self.call("integrate", expected=2).stderr)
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

    def test_missing_directory_during_verification_and_repair(self):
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
        self.assertIn("original configured check paths", repaired["next_action"])

        before = (self.directory / "run.json").read_bytes()
        self.assertIn(problem, self.call("integrate", expected=2).stderr)
        cwd.write_text("This is a file.")
        self.assertIn(problem, self.call("integrate", expected=2).stderr)
        cwd.unlink()
        cwd.symlink_to(self.area)
        refusal = self.call("integrate", expected=2)
        self.assertIn("Symlink is not a managed path", refusal.stderr)
        self.assertFalse((self.area / "ran").exists())
        self.assertFalse((self.root / "ran").exists())
        self.assertEqual((self.directory / "run.json").read_bytes(), before)
        self.assertEqual(self.call("resume")["unfinished_check_ids"], [])
        cwd.unlink()
        cwd.mkdir()
        integrated = self.call("integrate")
        self.assertEqual(len(integrated["checks"]), 2)
        self.assertTrue((cwd / "ran").is_file())
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_unavailable_check_cwd_allows_new_assignment_with_original_check_definitions(self):
        cwd = self.root / "src"
        cwd.mkdir()
        source = cwd / "code.py"
        source.write_text("# implementation\n")
        self.config["checks"][0]["cwd"] = cwd.name
        original = json.dumps(self.config)
        self.config_path.write_text(original)
        commit(self.root)
        self.start()
        self.assertIn("`repair --assignment FILE`", self.report(verdict="fail")["next_action"])
        pinned = self.state()
        source.unlink()
        cwd.rmdir()

        resumed = self.call("resume")
        guidance = resumed["next_action"]
        self.assertIn("Restore the pinned candidate", guidance)
        self.assertIn(guidance, Path(resumed["handoff"]).read_text())
        self.assertIn("`repair --assignment FILE`", guidance)
        self.assertIn("`repair`", guidance)
        self.assignment.write_text("Restore src as part of a materially revised assignment.")
        recovery = ("repair", "--assignment", str(self.assignment))
        self.config["checks"][0]["cwd"] = "different-missing-directory"
        self.config_path.write_text(json.dumps(self.config))
        self.assertIn("Required checks differ", self.call(*recovery, expected=2).stderr)
        self.config_path.write_text(original)
        self.assertEqual(self.state(), pinned)

        revised = self.call(*recovery)
        state = self.state()
        self.assertEqual(revised["phase"], "building")
        self.assertIsNone(state["candidate"])
        self.assertEqual(state["inputs"], pinned["inputs"])
        self.assertEqual(state["reports"], pinned["reports"])
        self.assertEqual(state["run_repairs"], 1)
        self.assertEqual(state["assignments"][-1]["attempt"], 1)
        self.assertIn("original configured check paths", revised["next_action"])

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

    def test_malformed_check_status_blocks_selection_dispatch_and_replacement(self):
        self.start()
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
                self.assertIn("invalid saved status", self.call("cancel", expected=2).stderr)
                self.assertEqual(record.read_bytes(), before)
                self.assertEqual(handoff.read_bytes(), original_handoff)
        malformed = state | {"phase": "cancelled", "checks": [dict(check, outcome=None)]}
        before = json.dumps(malformed).encode()
        record.write_bytes(before)
        self.assertIn("invalid saved status", self.call(*self.start_args(), expected=2).stderr)
        self.assertEqual(record.read_bytes(), before)
        self.assertEqual(list(self.runs.glob("*/")), [self.directory])
        self.assertFalse(list(self.directory.glob("artifacts/claude-*")))
        self.assertIn("invalid saved status", self.call("resume", expected=2).stderr)
        record.write_text(json.dumps(state | {"phase": "cancelled"}))
        for args in (("resume",), self.start_args()):
            error = self.call(*args, expected=2).stderr
            self.assertIn("unfinished checks", error)
            self.assertIn(self.run_id, error)
        self.assertEqual(handoff.read_bytes(), original_handoff)
        record.write_text(json.dumps(state))
        self.assertIn("unfinished", self.call("resume")["next_action"].lower())
        self.call("cancel")
        self.assertEqual(self.state()["checks"][-1]["outcome"], "interrupted")

    def test_active_selection_refuses_malformed_saved_check_candidates(self):
        self.start()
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
            diagnostic = "invalid saved before observation for " + check["id"]
            with patch.dict(os.environ, {"PATH": str(self.area) + os.pathsep + os.environ["PATH"]}):
                self.assertIn(diagnostic, self.dispatch("--role", "verifier", expected=2).stderr)
            self.assertIn(diagnostic, self.call("resume", expected=2).stderr)
            self.assertIn(diagnostic, self.call("cancel", expected=2).stderr)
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

    def test_native_builder_aliases_do_not_cross_attempts(self):
        self.create_run()
        builder = self.builder_file("Builder claim.")
        first = str(uuid.uuid4())
        self.call("report", "builder", str(builder), "--session-id", first)
        self.call("integrate")
        self.call("repair")
        for attempt in (2, 3):
            before = self.state()
            for operation in (("report", "builder", str(builder)), ("integrate", "--report", str(builder))):
                self.call(*operation, "--session-id", first.upper(), expected=2)
                self.call(*operation, "--session-id", uuid.UUID(first).hex, expected=2)
                self.assertEqual(before, self.state())
            self.builder_file(f"Builder claim for attempt {attempt}.")
            self.call("integrate", "--report", str(builder), "--session-id", first.upper())
            self.assertEqual(self.state()["sessions"][-1]["session_id"], first.upper())
            if attempt == 2:
                self.assignment.write_text("Rebuild the fixture within the revised implementation boundary.")
                self.call("repair", "--assignment", str(self.assignment))
        self.assertEqual(len(self.state()["reports"]), 3)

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
        self.assertIn("Run `dispatch`", handoff)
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
            self.call("repair", "--assignment", str(next_assignment))
            fresh = prompt("builder")
            explicit = prompt("builder", "--role", "builder")
            self.assertNotEqual(fresh, explicit)
            self.assertTrue(explicit.endswith(next_assignment.read_bytes()))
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
        self.assertFalse(list(self.directory.glob("artifacts/claude-*")))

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
                self.assertFalse(list(self.directory.glob("artifacts/claude-*")))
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
            self.call("resume", "--takeover")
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
        dispatch_ids, span_ids, conversations = set(), set(), set()
        for exit_status, chat in ((0, resumed_chat), (0, ""), (17, "")):
            with self.subTest(exit_status=exit_status, coordinator=chat):
                env = dict(os.environ, PATH=str(self.area) + os.pathsep + os.environ["PATH"],
                           FACTORY_FIXTURE_EXIT=str(exit_status), CODEX_THREAD_ID=chat, CODEX_HOME=str(home),
                           CLAUDE_CODE_SAFE_MODE="1", FACTORY_EXPECTED_SAFE_MODE="1",
                           LANGSMITH_API_KEY="fixture-key", LANGSMITH_ENDPOINT="https://api.smith.langchain.com")
                with patch.dict(os.environ, env):
                    self.assertFalse(self.call("resume")["mismatches"])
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
                conversations.add(dispatch["claude_session_id"])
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
                    self.assertEqual(root["extra"]["metadata"].get("coordinator_chat_id"), chat or None)
                    self.assertEqual(root["extra"]["metadata"].get("coordinator_turn_id"), turn if chat else None)
                    self.assertTrue(root["outputs"]["output"].startswith("Succeeded · "))
                    self.assertEqual(root["outputs"]["exit_status"], 0)
                    self.assertEqual(root["events"][1]["name"], "worker_outcome")
                    self.assertEqual(worker["id"], str(uuid.uuid5(uuid.UUID(dispatch["dispatch_id"]),
                                                                 "claude-invocation")))
                    self.assertEqual(worker["parent_run_id"], root["id"])
                    for span in (root, worker, model, tool):
                        self.assertEqual(span["extra"]["metadata"]["thread_id"], dispatch["claude_session_id"])
                        self.assertNotIn(span["id"], span_ids)
                        span_ids.add(span["id"])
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
                    uploaded_path.unlink()
                else:
                    self.assertNotIn("langsmith", summary)
                    self.assertFalse((directory / "langsmith.json").exists())
        self.assertEqual(len(dispatch_ids), 3)
        self.assertEqual(len(conversations), 1)
        self.assertEqual(self.state()["checks"], json.loads(before)["checks"])
        self.assertEqual(len(self.state()["sessions"]), len(json.loads(before)["sessions"]) + 3)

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
            self.assertTrue(json.loads(replacement)["checks"][0]["eligible"])
            artifacts = self.directory / "artifacts"
            replacement_artifacts = {path.relative_to(artifacts): path.read_bytes()
                                     for path in artifacts.rglob("*") if path.is_file()}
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
        self.assertEqual({path.relative_to(artifacts): path.read_bytes()
                          for path in artifacts.rglob("*") if path.is_file()}, replacement_artifacts)
        self.assertEqual([path.resolve() for path in self.runs.glob("*/artifacts/claude-*")], [directory])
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
            with patch.dict(os.environ, {"TRACE_FIXTURE_TIMEOUT": "worker_outcome"}):
                timeout = self.dispatch(expected=17)
            self.assertIn("timed out", timeout.stderr)
            self.assertEqual(json.loads(timeout.stdout)["exit_status"], 17)
            with patch.dict(os.environ, {"TRACE_FIXTURE_FAIL": "worker_dispatched"}):
                failure = self.dispatch(expected=17)
            self.assertIn("exit status 23", failure.stderr)
            with patch.dict(os.environ, {"TRACE_FIXTURE_FAIL": "run_checkpoint"}):
                self.report(session_id="separate-review")
            self.assertEqual(self.state()["sessions"][-1]["session_id"], "separate-review")

            self.assertTrue(self.state()["checks"][-1]["eligible"])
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
            self.call("resume", "--takeover")
            result = self.dispatch(expected=17)
            self.assertIn("verifier Claude Code with model claude-opus-5-5 and effort high", result.stderr)
            self.assertNotIn("Tracing", result.stderr)
            self.assertFalse(self.call("resume")["mismatches"])
            self.assertTrue(self.state()["checks"][-1]["eligible"])
            self.report(session_id="native-review")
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
        state = self.state()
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
        self.assertEqual(self.state()["checks"], state["checks"])
        self.assertEqual(self.state()["reports"], state["reports"])
        failures = self.state()["sessions"][len(state["sessions"]):]
        self.assertEqual(len(failures), 2)
        self.assertTrue(all("exit status 17" in item["return_problem"] for item in failures))

    def test_one_active_run_cancellation_and_no_fake_complete_transition(self):
        self.start()
        refused = self.call(*self.start_args(), expected=2)
        self.assertIn("Another run is active: " + self.run_id, refused.stderr)
        self.assertEqual(self.call("integrate")["checks"], [])
        self.assertIn("unrecognized arguments: --phase", self.call("cancel", "--phase", "complete", expected=2).stderr)
        before = self.state()
        (self.root / "requirements.md").write_text("Unrelated drift before cancellation.")
        cancelled = self.call("cancel")
        self.assertEqual(cancelled["constraints"], [])
        for field in ("candidate", "accepted_input_fingerprint", "checks", "reports", "sessions"):
            self.assertEqual(self.state()[field], before[field], field)
        self.assertIn("Cancelled the run.", self.state()["history"][-1]["reason"])
        self.assert_next_action("Run cancelled", result=cancelled)
        self.call("integrate", expected=2)
        (self.root / "requirements.md").write_text("Changed after cancellation.")
        handoff = self.directory / "handoff.md"
        saved = handoff.read_bytes()
        self.assertIn("No active run", self.call("resume", expected=2).stderr)
        self.assertEqual(handoff.read_bytes(), saved)
        self.assertIn(cancelled["next_action"], saved.decode())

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

    def start_toggleable_evidence_check(self):
        self.change_command("from pathlib import Path; run, = Path('.agent/runs').glob('*/run.json'); "
                            "raise SystemExit(7 if run.with_name('fail-unit').exists() else 0)")
        config = json.loads(self.config_path.read_bytes())
        config["checks"].append({"id": "second", "argv": [sys.executable, "-c", "print('sibling pass')"]})
        self.config_path.write_text(json.dumps(config))
        commit(self.root)
        self.create_run()
        failure = self.directory / "fail-unit"
        failure.touch()
        return failure

    def test_next_action_follows_builder_return_checks_and_current_review(self):
        failure = self.start_toggleable_evidence_check()
        builder = self.builder_file("Reviewed R1 changes.")
        returned = self.call("report", "builder", str(builder), "--session-id", "build-1")
        self.assert_next_action("Review and integrate the current Builder return", result=returned)
        first = json.loads(self.call("integrate", expected=1).stdout)
        self.assert_next_action("retry with integrate", result=first)
        self.assertIsNone(self.state()["active_verifier"])
        failure.unlink()
        integrated = self.call("integrate")
        self.assert_next_action("Obtain a fresh Verifier review", result=integrated)
        failing = self.report(verdict="fail", session_id="review-failed")
        self.assert_next_action("Inspect the current Verifier report", result=failing)
        reviewed = self.report(session_id="review-fresh")
        self.assert_next_action("Run `complete`", result=reviewed)
        completed = self.call("complete")
        self.assert_next_action("Accepted result verified", result=completed)

    def test_evidence_validation_retries_only_failed_checks_and_noops_after_pass(self):
        failure = self.start_toggleable_evidence_check()
        self.call("integrate", expected=1)
        self.call("repair")
        first = json.loads(self.call("integrate", expected=1).stdout)
        checks = {check["check_id"]: check for check in first["checks"]}
        self.assertEqual(set(checks), {"unit", "second"})
        self.assertTrue(checks["second"]["eligible"])
        self.assertEqual(checks["unit"]["outcome"], "failed")
        initial = self.state()
        self.report(verdict="fail", session_id="first-review")
        failure.unlink()
        retried = self.call("integrate")
        retry_ids = {check["check_id"] for check in retried["checks"]}
        self.assertEqual(retry_ids, {name for name, result in checks.items() if not result["eligible"]})
        self.assertIsNone(self.state()["active_verifier"])
        self.assertEqual(self.state()["run_repairs"], 1)
        self.assert_evidence_context_unchanged(initial)
        retried_event, = [item for item in self.state()["history"] if item["event"] == "integrate-retry"]
        self.assertIn("Retried outstanding checks", retried_event["reason"])
        self.report(session_id="fresh-review")
        before = self.state()
        self.assertEqual(self.call("integrate")["checks"], [])
        self.assertEqual(self.state(), before)
        self.call("complete")

    def test_evidence_validation_refuses_superseded_citation_at_return(self):
        failure = self.start_toggleable_evidence_check()
        self.call("integrate", expected=1)
        stale = self.verifier_file(verdict="fail").read_bytes()
        failure.unlink()
        self.call("integrate")
        path = self.area / "stale.json"
        path.write_bytes(stale)
        before = self.state()
        self.assertIn("latest result", self.call("report", "verifier", str(path), expected=2).stderr)
        self.assertEqual(self.state(), before)
        self.report()
        self.call("complete")

    def test_evidence_validation_reports_check_output_and_report_tampering(self):
        self.start()
        self.report()
        state = self.state()
        output = self.directory / state["checks"][0]["outputs"][0]["path"]
        active = self.directory / state["reports"][0]["path"]
        evidence = [output.read_bytes(), active.read_bytes()]
        output.write_text("altered output")
        active.write_text("altered report")
        problems = self.call("resume")["mismatches"]
        self.assertIn("Check output altered", problems[0])
        self.assertIn("Verifier report altered", problems[1])
        self.assertIn("Check output altered", self.call("complete", expected=2).stderr)
        self.assertEqual(self.state(), state)
        for path, data in zip((output, active), evidence):
            path.write_bytes(data)
        self.call("complete")

    def test_completion_gate_uses_the_same_verifier_bytes_for_hash_and_verdict(self):
        from neumann_factory.common import Refused
        from neumann_factory.evidence import Evidence

        self.start()
        self.report(verdict="fail")
        state = self.state()
        report, = state["reports"]
        active = self.directory / report["path"]
        failing = active.read_bytes()
        passing = self.verifier_file().read_bytes()
        read_bytes = Path.read_bytes

        def replace_after_read(path):
            data = read_bytes(path)
            if path == active and data == failing:
                path.write_bytes(passing)
            return data

        evidence = Evidence(self.directory, state)
        with patch.object(Path, "read_bytes", replace_after_read):
            with self.assertRaisesRegex(Refused, "Verifier is fail, not pass"):
                evidence.validate_for_completion()
        self.assertEqual(active.read_bytes(), passing)
        with self.assertRaisesRegex(Refused, "Verifier report hash mismatch"):
            evidence.validate_for_completion()

    def test_completion_revalidates_candidate_inputs_and_evidence_after_preparing_save(self):
        from neumann_factory import run as delivery

        self.start()
        self.fixture_executable("claude")
        result = json.loads(self.dispatch(env=self.worker_env(), expected=0).stdout)
        state = self.state()
        check, = state["checks"]
        report, = state["reports"]
        record, handoff = (self.directory / name for name in ("run.json", "handoff.md"))
        before = record.read_bytes(), handoff.read_bytes()
        render = delivery.Run._render_handoff
        root = self.root.resolve()
        for path, diagnostic in (
            (self.root / "code.py", delivery.CANDIDATE_DRIFT),
            (self.root / "requirements.md", "Accepted agreement changed"),
            (self.directory / check["outputs"][0]["path"], "Check output altered"),
            (self.directory / report["path"], "Verifier report altered"),
            *((Path(result["capture_directory"]) / name, "capture was altered")
              for name in ("stdout.jsonl", "stderr.log", "prompt.md", "events.jsonl", "review.diff")),
        ):
            with self.subTest(path=path.name):
                original = path.read_bytes()

                def change_after_render(instance, status):
                    data = render(instance, status)
                    path.write_bytes(original + b"\nchanged during completion\n")
                    return data

                try:
                    with (delivery.lock_checkout(root),
                          patch.object(delivery.Run, "_render_handoff", change_after_render)):
                        instance = delivery.Run.open(root, self.framework)
                        with self.assertRaises(delivery.Refused) as refused:
                            instance.complete_if_verified()
                    self.assertIn(diagnostic, str(refused.exception))
                    self.assertEqual((record.read_bytes(), handoff.read_bytes()), before)
                finally:
                    path.write_bytes(original)
        completed = self.call("complete")
        self.assertEqual((completed["phase"], completed["verifier_report"]), ("complete", report["id"]))
        self.assertEqual(completed["mismatches"], [])
        saved = self.state()
        for key in ("checks", "reports", "sessions", "inputs"):
            self.assertEqual(saved[key], state[key])
        self.assertEqual(saved["history"][:-1], state["history"])

    def test_completion_refuses_failed_checkout_observation_after_first_validation(self):
        from neumann_factory import run as delivery

        self.start()
        self.report()
        record, handoff = (self.directory / name for name in ("run.json", "handoff.md"))
        before = record.read_bytes(), handoff.read_bytes()
        root = self.root.resolve()
        with delivery.lock_checkout(root):
            instance = delivery.Run.open(root, self.framework)
            with patch.object(delivery, "read_candidate", side_effect=[
                self.state()["candidate"], OSError("Fixture checkout observation failed."),
            ]):
                with self.assertRaisesRegex(OSError, "Fixture checkout observation failed"):
                    instance.complete_if_verified()
        self.assertEqual((record.read_bytes(), handoff.read_bytes()), before)
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_pass_gate_and_ignored_test_byproducts(self):
        self.change_command("from pathlib import Path; p=Path('__pycache__'); p.mkdir(exist_ok=True); (p/'result').write_text('ignored'); print('pass')")
        self.start()
        # Single-file records predate the optional handoff fields.
        self.assertNotIn("accepted_revision", self.state())
        self.assertNotIn("binding_files", self.state())
        self.assertTrue(self.state()["checks"][-1]["eligible"])
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_delivery_uses_records_without_format_markers(self):
        attached = json.loads((self.root / ".agent/project.json").read_text())
        self.assertNotIn("format_version", attached)
        self.start("--accepted-revision", git(self.root, "rev-parse", "HEAD"))
        self.assertEqual(self.state()["change"], "requirements.md")
        self.assertEqual(self.state()["binding_files"], [])
        self.assertNotIn("format_version", self.state())
        self.assertFalse(self.call("resume")["mismatches"])
        self.assertTrue(self.state()["checks"][-1]["eligible"])
        self.report()
        saved = self.state()
        review, = saved["reports"]
        self.assertNotIn("format_version", json.loads((self.directory / review["path"]).read_text()))
        self.assertEqual(self.call("complete")["phase"], "complete")
        self.assertNotIn("format_version", self.state())

    def test_unignored_byproducts_stop_remaining_checks_until_pin_is_restored(self):
        self.change_command("from pathlib import Path; run, = Path('.agent/runs').glob('*/run.json'); "
                            "Path('visible').touch() if run.with_name('create-byproduct').exists() else None")
        config = json.loads(self.config_path.read_bytes())
        config["checks"].append({"id": "z-later", "argv": [sys.executable, "-c", "print('later')"]})
        self.config_path.write_text(json.dumps(config))
        commit(self.root)
        self.create_run()
        marker = self.directory / "create-byproduct"
        marker.touch()
        capture = json.loads(self.call("integrate", expected=1).stdout)
        only, = capture["checks"]
        self.assertEqual(only["outcome"], "passed")
        self.assertFalse(only["eligible"])
        self.assertIn("Pinned candidate", capture["check_problem"])
        self.assertIn("visible", self.state()["checks"][0]["after"]["status"])
        self.assertIn("Pinned candidate", self.call("integrate", expected=2).stderr)
        self.assertIn("Pinned candidate", self.call("complete", expected=2).stderr)
        marker.unlink()
        (self.root / "visible").unlink()
        self.assertEqual([check["check_id"] for check in self.call("integrate")["checks"]], ["unit", "z-later"])
        self.report()
        self.call("complete")

    def test_failed_inconclusive_and_blocking_omissions_deny_completion(self):
        self.start()
        self.assertIn("Missing current verifier report", self.call("complete", expected=2).stderr)
        for fields, diagnostic in (
            ({"verdict": "fail"}, "Verifier is fail"),
            ({"verdict": "inconclusive"}, "Verifier is inconclusive"),
            ({"omissions": [{"description": "missing access", "blocking": True}]}, "acceptance-blocking omission"),
        ):
            self.report(**fields)
            self.assertIn(diagnostic, self.call("complete", expected=2).stderr)
        self.report()
        self.call("complete")

    def test_new_candidate_requires_new_checks_and_report(self):
        self.start()
        self.report(session_id="review-first")
        before = self.state()
        stale = self.verifier_file().read_bytes()
        (self.root / "code.py").write_text("# new candidate")
        commit(self.root)
        self.assertIn("Pinned candidate", self.call("integrate", expected=2).stderr)
        self.assertIn("Pinned candidate", self.call("complete", expected=2).stderr)
        self.assertEqual(self.state(), before)
        self.call("repair")
        self.assertIsNone(self.state()["candidate"])
        self.assertFalse(self.state()["checks"][0]["eligible"])
        candidate = self.call("integrate")
        self.assertNotEqual(candidate["candidate_commit"], before["candidate"]["commit"])
        old_report = self.area / "old.json"
        old_report.write_bytes(stale)
        self.assertIn("candidate is stale", self.call("report", "verifier", str(old_report), expected=2).stderr)
        self.report(session_id="review-second")
        self.call("complete")

    def test_input_configuration_output_and_report_tampering(self):
        self.start()
        self.report()
        for relative in ("requirements.md", ".agent/project.json"):
            path = self.root / relative
            data = path.read_bytes()
            path.write_bytes(data + b"\n")
            self.assertTrue(self.call("resume")["mismatches"])
            self.call("complete", expected=2)
            path.write_bytes(data)

        state = self.state()
        for artifact in (state["checks"][-1]["outputs"][0], state["reports"][-1], state["inputs"][0]):
            path = self.directory / artifact["path"]
            data = path.read_bytes()
            path.write_bytes(data + b"tampered")
            self.call("complete", expected=2)
            path.write_bytes(data)

    def test_development_diagnostics_cannot_substitute_for_captured_checks(self):
        self.add_second_check()
        self.create_run()
        subprocess.run([sys.executable, "-c", "print('manual development diagnostic')"],
                       cwd=self.root, check=True, capture_output=True)
        self.assertEqual(self.state()["checks"], [])
        self.call("integrate")
        state = self.state()
        self.assertEqual(len(state["checks"]), 2)
        self.assertIn("required-check set differs", self.report(expected=2, required_check_ids=["unit"]).stderr)
        self.assertIn("latest result", self.report(expected=2, evidence_ids=[state["checks"][0]["id"]]).stderr)
        self.report()
        self.call("complete")

    def test_changed_check_definitions_require_restore_or_a_new_run(self):
        self.start()
        before = self.state()
        saved = self.config_path.read_bytes()
        config = json.loads(saved)
        config["checks"][0]["argv"] = [sys.executable, "-c", "raise SystemExit(2)"]
        self.config_path.write_text(json.dumps(config))
        self.assertTrue(any("Required checks differ" in item for item in self.call("resume")["mismatches"]))
        self.assertIn("Required checks differ", self.call("repair", expected=2).stderr)
        self.assertEqual(self.state(), before)
        self.config_path.write_bytes(saved)
        self.assertEqual(self.call("integrate")["checks"], [])
        self.report()
        self.call("complete")

    def test_shared_target_move_does_not_change_feature_pin(self):
        primary = self.root
        feature = self.area / "feature"
        git(primary, "worktree", "add", "-b", "feature", feature)
        self.root, self.runs = feature, feature / ".agent/runs"
        self.start("--accepted-revision", git(primary, "rev-parse", "HEAD"))
        state = self.state()
        (primary / "separate").write_text("parallel change")
        commit(primary)
        self.assertEqual(self.call("integrate")["checks"], [])
        self.assertEqual(self.state(), state)
        self.report()
        self.call("complete")

    def test_single_file_agreement_stays_immutable_without_explicit_revision(self):
        self.create_run()
        state = self.state()
        requirements = self.root / "requirements.md"
        original = requirements.read_bytes()
        requirements.write_text("Changed agreement.")
        commit(self.root)
        self.assertIn("Accepted agreement changed", self.call("integrate", expected=2).stderr)
        self.assertIn("Accepted agreement changed", self.call("report", "builder", str(self.assignment), expected=2).stderr)
        self.assertEqual(self.state(), state)
        requirements.write_bytes(original)
        commit(self.root)
        self.call("integrate")
        self.report()
        self.call("complete")

    def test_timeout_and_unavailable_command_never_pass(self):
        child = "import time; from pathlib import Path; time.sleep(2); Path('escaped').touch()"
        self.change_command("import subprocess, sys, time; "
                            f"subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(5)", timeout=1)
        config = json.loads(self.config_path.read_bytes())
        config["checks"].append({"id": "missing", "argv": [str(self.area / "missing-command")]})
        self.config_path.write_text(json.dumps(config))
        commit(self.root)
        self.create_run()
        checks = json.loads(self.call("integrate", expected=1).stdout)["checks"]
        self.assertEqual({check["check_id"]: check["outcome"] for check in checks},
                         {"missing": "unavailable", "unit": "timeout"})
        self.assertTrue(all(not check["eligible"] for check in checks))
        self.assertIn("ineligible", self.report(expected=2).stderr)
        time.sleep(1.1)
        self.assertFalse((self.root / "escaped").exists())

    def test_real_interruption_is_inspectable_and_deliberate_retry_preserves_pass(self):
        self.change_command("from pathlib import Path; import time; "
                            "run, = Path('.agent/runs').glob('*/run.json'); side = run.with_name('side-effect'); "
                            "exists = side.exists(); side.write_text('twice' if exists else 'once'); "
                            "time.sleep(0 if exists else 30)", timeout=45)
        config = json.loads(self.config_path.read_bytes())
        config["checks"].append({"id": "first", "argv": [sys.executable, "-c", "print('early pass')"]})
        self.config_path.write_text(json.dumps(config))
        commit(self.root)
        self.create_run()
        worker = subprocess.Popen([sys.executable, str(self.framework / "neumann-factory"), "--project",
                                   str(self.root), "integrate"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        child = None
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                checks = self.state()["checks"]
                if len(checks) == 2 and checks[-1]["pid"] and (self.directory / "side-effect").exists():
                    child = checks[-1]["pid"]
                    break
                time.sleep(0.02)
            self.assertIsNotNone(child)
            self.assertIn("Another helper is active", self.call("resume", expected=2).stderr)
            worker.kill()
            worker.communicate(timeout=3)
            before = self.state()
            result = self.call("resume")
            self.assertEqual(result["unfinished_checks"][0]["pid"], child)
            self.assertIn("Unfinished checks need investigation", result["next_action"])
            self.assertEqual(self.state(), before)
            self.assertIn("Unfinished checks", self.call("repair", expected=2).stderr)
            self.assertIn("Unfinished checks", self.call("complete", expected=2).stderr)
            self.assertIn("Unfinished checks", self.dispatch(expected=2).stderr)
            os.killpg(child, signal.SIGKILL)
            child = None
            implementation = self.root / "code.py"
            original = implementation.read_bytes()
            implementation.write_text("# Changed after interruption")
            self.assertIn("Pinned candidate", self.call("integrate", expected=2).stderr)
            self.assertEqual(self.state(), before)
            implementation.write_bytes(original)
            self.assertEqual((self.directory / "side-effect").read_text(), "once")
            retry = self.call("integrate")
            self.assertEqual([check["check_id"] for check in retry["checks"]], ["unit"])
            state = self.state()
            self.assertEqual(state["candidate"], before["candidate"])
            self.assertEqual(state["checks"][0], before["checks"][0])
            self.assertEqual(state["checks"][1]["outcome"], "interrupted")
            self.assertEqual((self.directory / "side-effect").read_text(), "twice")
            self.report()
            self.call("complete")
        finally:
            if child:
                try:
                    os.killpg(child, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if worker.poll() is None:
                worker.kill()
            worker.communicate()

    def test_cancel_accounts_for_interrupted_checks_and_preserves_evidence(self):
        self.start()
        state = self.state()
        check, = state["checks"]
        check.update(outcome="running", eligible=False, exit_status=None, finished_at=None, outputs=[])
        record = self.directory / "run.json"
        record.write_text(json.dumps(state))
        self.assertIn("or cancel", self.call("resume")["next_action"])
        self.assertEqual(self.state(), state)
        cancelled = self.call("cancel", "Confirmed worker stopped")
        self.assertEqual(cancelled["phase"], "cancelled")
        after = self.state()
        self.assertEqual(after["candidate"], state["candidate"])
        self.assertEqual(after["checks"][0]["outcome"], "interrupted")
        self.assertEqual(len(after["checks"][0]["outputs"]), 2)
        self.assertFalse(after["checks"][0]["eligible"])
        self.assertIn("Confirmed worker stopped", after["history"][-1]["reason"])
        self.assertEqual(cancelled["unfinished_check_ids"], [])
        self.assertIn("No active run", self.call("resume", expected=2).stderr)
        self.create_run()

    def test_repair_allowance_spans_assignments_and_final_attempt_can_complete(self):
        self.create_run()
        initial = self.state()
        self.assertIn("Repair requires verification", self.call("repair", expected=2).stderr)
        self.assertEqual(initial, self.state())
        self.call("integrate")
        for used in range(1, 4):
            repaired = self.call("repair")
            self.assertIn("Dispatch the Builder directly", repaired["next_action"])
            state = self.state()
            assignment, = state["assignments"]
            self.assertEqual((state["run_repairs"], assignment["id"], assignment["attempt"]), (used, 1, used + 1))
            self.assertIn("Obtain a fresh Verifier review", self.call("integrate")["next_action"])
        self.report(session_id="previous-verifier")
        previous = self.state()
        stale_evidence = previous["checks"][-1]["id"]
        handoff = self.directory / "handoff.md"
        self.assertIn("Repairs used: 3/10", handoff.read_text())

        original_brief = self.assignment.read_text()
        revise = ("repair", "--assignment", str(self.assignment))
        self.assignment.unlink()
        self.assertIn("No such file", self.call(*revise, expected=2).stderr)
        self.assignment.write_text("  " + original_brief)
        self.assertIn("materially differ", self.call(*revise, expected=2).stderr)
        self.assertEqual(self.state(), previous)
        self.assignment.write_text("Materially revised assignment for same requirement.")
        revised = self.call(*revise)
        self.assertIsNone(revised["candidate"])
        state = self.state()
        self.assertEqual(state["run_repairs"], 4)
        first, second = state["assignments"]
        self.assertEqual(first, previous["assignments"][0])
        self.assertEqual((second["id"], second["attempt"]), (2, 1))
        self.assertIn("Repairs used: 4/10", handoff.read_text())
        self.assertEqual(state["reports"], previous["reports"])
        self.assertIsNone(state["active_verifier"])
        self.assertTrue(all(not entry["eligible"] and entry["invalidated_reason"] for entry in state["checks"]))
        self.assertIn(stale_evidence, handoff.read_text())
        self.assertIn(previous["reports"][-1]["path"], handoff.read_text())
        self.assignment.write_text(original_brief)
        self.assertIn("materially differ", self.call(*revise, expected=2).stderr)
        self.assertEqual(self.state(), state)
        self.call("integrate")
        integrated = self.state()
        prior = previous["reports"][-1]
        review_id = previous["sessions"][prior["session_index"]]["review_id"]
        self.assertIn("previous assignment", self.report(
            session_id="previous-verifier", review_id=review_id, expected=2,
        ).stderr)
        self.assertIn("latest result", self.report(evidence_ids=[stale_evidence], expected=2).stderr)
        self.assertEqual(self.state(), integrated)
        fresh = self.report(session_id="previous-verifier")
        self.assertNotEqual(fresh["report_id"], prior["id"])
        self.assertEqual(self.state()["active_verifier"], fresh["report_id"])

        for used in range(5, 11):
            self.call("repair")
            self.assertEqual(self.state()["run_repairs"], used)
            if used < 10:
                self.call("integrate")
        final_attempt = self.state()
        self.assertEqual(final_attempt["assignments"][-1]["attempt"], 7)
        self.assertIn("Repairs used: 10/10", handoff.read_text())
        self.assignment.write_text("Another materially revised assignment for the same requirement.")
        limit = "Seek a human scope decision before replacement work."
        for command in (("repair",), revise):
            self.assertIn(limit, self.call(*command, expected=2).stderr)
            self.assertEqual(self.state(), final_attempt)
        resumed = self.call("resume")
        self.assertTrue(any(limit in item for item in resumed["constraints"]))
        self.assertEqual(self.state(), final_attempt)

        self.call("integrate")
        self.assertIn("Missing current verifier report", self.call("complete", expected=2).stderr)
        self.report(verdict="fail")
        pinned = self.state()
        for command in (("repair",), revise):
            self.assertIn(limit, self.call(*command, expected=2).stderr)
        self.assertEqual(self.state(), pinned)
        source = self.root / "code.py"
        pinned_source = source.read_bytes()
        source.write_text("# Drift on the final attempt.\n")
        drift = self.call("resume")["next_action"]
        self.assertIn("Restore the pinned candidate", drift)
        self.assertIn(limit, drift)
        self.assertNotIn("`repair --assignment FILE`", drift)
        self.assertNotIn("`repair`", drift)
        self.assertIn(drift, handoff.read_text())
        self.assertEqual(self.state(), pinned)
        source.write_bytes(pinned_source)
        self.report(session_id="final-verifier")
        self.assertEqual(self.call("complete")["phase"], "complete")
        self.assertEqual(self.state()["run_repairs"], 10)

    def test_run_can_cancel_after_ten_revised_assignments(self):
        self.create_run()
        for used in range(1, 11):
            self.assignment.write_text(f"Revised brief {used} for R1.")
            self.call("repair", "--assignment", str(self.assignment))
        before = self.state()
        self.assertEqual(before["run_repairs"], 10)
        self.assertEqual([(item["id"], item["attempt"]) for item in before["assignments"]],
                         [(number, 1) for number in range(1, 12)])
        self.assertEqual(self.call("cancel", "Exhausted repair allowance")["phase"], "cancelled")
        self.assertEqual(self.state()["run_repairs"], 10)
        self.assertEqual(self.state()["assignments"], before["assignments"])

    def test_legacy_repair_records_require_their_pinned_helper(self):
        self.create_run()
        legacy = self.state()
        legacy["repair_limit"] = 2
        legacy["assignments"][0]["repairs"] = 0
        record, handoff = (self.directory / name for name in ("run.json", "handoff.md"))
        before = json.dumps(legacy).encode()
        record.write_bytes(before)
        original_handoff = handoff.read_bytes()
        for command in (("resume",), ("repair",), ("cancel",)):
            self.assertIn("Use the pinned Factory helper at revision " + legacy["framework_revision"],
                          self.call(*command, expected=2).stderr)
            self.assertEqual((record.read_bytes(), handoff.read_bytes()), (before, original_handoff))
        self.assertIn("Another run is active", self.call(*self.start_args(), expected=2).stderr)

        terminal = json.dumps(dict(legacy, phase="cancelled")).encode()
        record.write_bytes(terminal)
        self.create_run()
        self.assertEqual(self.state()["run_repairs"], 0)
        self.assertEqual((record.read_bytes(), handoff.read_bytes()), (terminal, original_handoff))

    def test_repair_from_failed_builder_clears_the_attempt_constraint(self):
        self.project_roles({"builder": {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}})
        self.create_run()
        self.fixture_executable("claude")
        self.dispatch(env=self.worker_env(FACTORY_FIXTURE_EXIT="17"), expected=17)
        self.assertTrue(any("exit status 17" in item for item in self.call("resume")["constraints"]))
        result = self.call("repair")
        self.assertEqual(result["phase"], "building")
        self.assertEqual(result["constraints"], [])
        self.assertEqual(self.state()["run_repairs"], 1)
        self.assertEqual(self.state()["assignments"][-1]["attempt"], 2)
        self.dispatch(env=self.worker_env(), expected=0)
        self.call("integrate")

    def test_missing_report_fields_paths_and_dirty_framework_are_rejected(self):
        self.start()
        path = self.area / "bad-report.json"
        path.write_text('{"verdict":"pass"}')
        self.call("report", "verifier", str(path), expected=2)
        self.call("resume", "--run", "../escape", expected=2)
        helper = self.framework / "neumann-factory"
        original = helper.read_bytes()
        try:
            helper.write_bytes(original + b"\n# uncommitted change\n")
            self.assertTrue(self.call("resume")["mismatches"])
            self.call("integrate", expected=2)
        finally:
            helper.write_bytes(original)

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
            self.create_run(changes=("openspec/changes/example/proposal.md",))
            instructions = feature / "roles/explorer.md"
            instructions.write_text(instructions.read_text() + "\nLink the verified entry point.\n")
            commit(feature)
            self.call("integrate")
            self.report(session_id="00000000-0000-4000-8000-000000000002")
            completed = self.call("complete")
            self.assertEqual(completed["phase"], "complete")
            self.call("feedback", "outcome", "landing", "--run", self.run_id, "--handoff", token, expected=2)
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
                                  "codex/feedback-fixture", "--base", receipt["base"], "--run", self.run_id)
            attempt = Path(next(line.removeprefix("Attempt: ") for line in prepared.splitlines()
                                if line.startswith("Attempt: ")))
            candidate = json.loads(attempt.read_bytes())["candidate"]["head"]
            self.assertNotEqual(candidate, completed["candidate_commit"])
            self.assertEqual(git(target, "rev-parse", "HEAD"), expected_tip)
            review = self.area / "review.md"
            review.write_text(f"Candidate {candidate}\nCompared combined fixture changes and archival.\n")
            supervise("land", str(attempt), "--review", str(review), "--feedback-handoff", token)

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
        self.assertEqual(recorded["landing"]["verified"], completed["candidate_commit"])
        self.assertNotEqual(recorded["landing"]["replayed"], candidate)
        capture, = recorded["landing"]["check_captures"]
        captured = json.loads((archived / "artifacts" / capture).read_bytes())
        self.assertEqual(captured["before"]["head"], candidate)
        self.assertEqual(captured["after"]["head"], candidate)
        self.assertEqual(captured["outcome"], "passed")
        with patch.object(hosts, "FACTORY_ROOT", target):
            hosts.reconcile(origin, inbox)
            outcome = inbox.inspect("OBS-1")["proposal"]
            self.assertEqual(outcome["delivery"], "landed")
            self.assertEqual(outcome["landed_revision"], recorded["commit"])
            batch = {"old": {"kind": "turn", "at": fb.now(), "revision": old},
                     "updated": {"kind": "turn", "at": fb.now(), "revision": recorded["commit"]}}
            eligible, _ = hosts.follow_up_brief({"OBS-1": outcome}, batch, set(batch))
            self.assertEqual(eligible, {"OBS-1": ["updated"]})
        self.assertEqual(self.config_path.read_bytes(), original_pin)
        self.assertEqual({path.relative_to(origin_run): path.read_bytes()
                          for path in origin_run.rglob("*") if path.is_file()}, original_evidence)

    def test_verifier_import_refuses_report_without_evidence_ids(self):
        self.start()
        self.assertTrue(self.state()["checks"][-1]["eligible"])
        self.report()
        before = self.state()
        path = self.area / "report.json"
        report = json.loads(path.read_text())
        del report["evidence_ids"]
        path.write_text(json.dumps(report))

        refusal = self.call("report", "verifier", str(path), expected=2)
        self.assertIn("Missing/invalid verifier evidence_ids", refusal.stderr)
        self.assertEqual(self.state(), before)


if __name__ == "__main__":
    unittest.main()
