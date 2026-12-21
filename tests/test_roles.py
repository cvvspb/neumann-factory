"""Role settings, their sources and the standalone roles."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

from factory_case import STANDALONE_ROLES, commit, FactoryCase, git, make_repo, read_run


class RoleSettingsTests(FactoryCase):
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
        self.assertEqual(self.state()["coordinators"][0]["observed"], {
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
        replacement = read_run(directory)
        assignment, = replacement["assignments"]
        self.assertIn(reason, (directory / assignment["path"]).read_text())
        self.assertIn(reason, Path(started["handoff"]).read_text())
        self.assertEqual(replacement["history"][0]["reason"], "Saved the original assignment as the accepted agreement.")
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
        self.assertEqual(self.state()["review"]["report"], launch["report_id"])
        self.assertEqual(self.call("complete")["phase"], "complete")
        self.create_run()
        self.assertEqual(self.state()["role_settings"]["builder"]["model"], "gpt-6.2-astra")
