"""Which Factory revision a run uses and how its pinned helper is checked."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from unittest.mock import patch

from factory_case import (
    SOURCE, STANDALONE_ROLES, VERSION_POLICY_KEY, commit, FactoryCase, git, make_repo, plant_stray_modules,
)


class FactoryRevisionTests(FactoryCase):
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
        self.assertFalse(list(self.directory.glob("artifacts/*-*/invocation.json")))
        self.assertEqual(self.state(), original)

        path.write_bytes(pinned)
        self.assertFalse(self.call("resume")["mismatches"])
        self.assertTrue(self.state()["checks"][-1]["eligible"])

    def test_stray_files_in_the_installation_never_replace_a_module(self):
        self.framework = shutil.copytree(self.framework, self.area / "installation")
        plant_stray_modules(self.framework, self.framework / "tracing")
        impostor = self.area / "elsewhere/neumann_factory"
        impostor.mkdir(parents=True)
        (impostor / "__init__.py").write_text("raise SystemExit('Another package was loaded.')\n")
        helper = [str(self.framework / "neumann-factory"), "--project", str(self.root), "roles"]
        # The plugin reads its event after every import and reports that this one is empty.
        plugin = [str(self.framework / "tracing/langsmith.py"), "--prepare"]
        for flags, extra in ((), {}), (("-I",), {}), ((), {"PYTHONPATH": str(impostor.parent)}):
            with self.subTest(flags=flags, extra=extra):
                run = {"env": {**os.environ, **extra}, "input": "", "capture_output": True, "text": True}
                result = subprocess.run([sys.executable, *flags, *helper], **run)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout)["framework_revision"], self.config["framework_ref"])
                result = subprocess.run([sys.executable, *flags, *plugin], **run)
                self.assertTrue(result.stderr.startswith("LangSmith tracing failed: Expecting value"), result.stderr)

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
        original_assignment = state["assignments"][0]
        files = [[item["role"], item["source"], item["sha256"]] for item in state["inputs"]]
        files.append(["agreement", original_assignment["path"], original_assignment["sha256"]])
        files.sort()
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
