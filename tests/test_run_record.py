"""The structure of the saved run record, and what happens if it is edited outside the Factory."""
import ast
import json
import unittest

from factory_case import SOURCE, FactoryCase
from neumann_factory.common import Refused
from neumann_factory.run import Run


class RecordOwnershipTests(unittest.TestCase):
    """Keep each section of run.json, and its private state, inside the owning module."""

    owners = {
        "run.py": {"_state", "run_repairs", "history"},
        "evidence.py": {"_checks", "eligible", "ineligible_reason"},
        "session.py": {"_coordinators", "_invocations", "_invocation", "coordinators", "invocations", "settlement"},
    }

    def test_only_the_owner_names_saved_fields_and_private_state(self):
        paths = [*(SOURCE / "neumann_factory").glob("*.py"), SOURCE / "neumann-factory",
                 SOURCE / "tools/land.py", SOURCE / "tracing/langsmith.py", SOURCE / "evaluation/runtime_evidence.py"]
        for path in paths:
            tree = ast.parse(path.read_text())
            nodes = list(ast.walk(tree))
            named = {node.value for node in nodes if isinstance(node, ast.Constant) and isinstance(node.value, str)}
            named |= {node.attr for node in nodes if isinstance(node, ast.Attribute) and node.attr.startswith("_")}
            if path.name == "runtime_evidence.py":
                named.discard("settlement")  # A column of the evaluator's own results.
            for owner, fields in self.owners.items():
                if path.name != owner:
                    with self.subTest(path=path.name, owner=owner):
                        self.assertFalse(named & fields)


def edit_each_field(value):
    """Change and then remove each field in place, at any depth. Yield where, and restore it before the next."""
    for key in list(value) if isinstance(value, dict) else range(len(value)):
        saved = value[key]
        if isinstance(saved, (dict, list)):
            for path in edit_each_field(saved):
                yield key, *path
        value[key] = "edited"
        yield key, "changed"
        if isinstance(value, dict):
            del value[key]
            yield key, "removed"
        value[key] = saved


class EditedRecordTests(FactoryCase):
    def test_an_edit_of_any_saved_field_is_refused(self):
        self.start()
        self.report()
        self.assertIsNotNone(self.counting_review())
        record = self.directory / "run.json"
        original = record.read_bytes()
        saved, root, edits = json.loads(original), self.root.resolve(), 0
        problem = f"The run record was edited outside the Factory: {record.resolve()}."
        for path in edit_each_field(saved):
            edits += 1
            record.write_text(json.dumps(saved))
            with self.subTest(path=path), self.assertRaises(Refused) as refused:
                Run.read(root, self.run_id)
            self.assertEqual(str(refused.exception), problem, path)
        self.assertGreater(edits, 100)
        self.assertEqual(saved, json.loads(original))
        record.write_bytes(original)
        self.assertEqual(self.call("complete")["phase"], "complete")

    def test_an_edited_unfinished_run_can_be_restored_or_cancelled_by_hand(self):
        self.start()
        record = self.directory / "run.json"
        original = record.read_bytes()
        damaged = json.loads(original)
        damaged["run"]["run_repairs"] = 5
        record.write_text(json.dumps(damaged))
        for args in (("resume",), ("resume", "--takeover"), ("cancel",), self.start_args()):
            with self.subTest(args=args):
                refusal = self.call(*args, expected=2).stderr
                self.assertIn(f"edited outside the Factory: {record.resolve()}.", refusal)
                self.assertIn("set the phase of an unfinished run to cancelled and start again", refusal)
        record.write_bytes(original)
        self.assertEqual(self.call("resume")["run_id"], self.run_id)

        damaged["run"]["phase"] = "cancelled"
        record.write_text(json.dumps(damaged))
        cancelled = record.read_bytes()
        self.start()
        self.report()
        self.assertEqual(self.call("complete")["phase"], "complete")
        self.assertEqual(record.read_bytes(), cancelled)
