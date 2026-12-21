"""Attaching a project and validating its configuration."""
import json
import os
import shutil
import sys

from factory_case import SOURCE, VERSION_POLICY_KEY, commit, FactoryCase, git, make_repo, read_run


class AttachmentTests(FactoryCase):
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
        second_run = self.call(*self.start_args(), root=second)
        self.start()
        other = read_run(second / ".agent/runs" / second_run["run_id"])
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
