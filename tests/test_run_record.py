"""The structure of the saved run record."""
import ast
import unittest

from factory_case import SOURCE


class RecordOwnershipTests(unittest.TestCase):
    """Keep each section of run.json, and its private state, inside the owning module."""

    owners = {
        "run.py": {"_state", "run_repairs", "history"},
        "evidence.py": {"_checks", "_reports", "_review", "eligible", "invalidated_reason", "reports"},
        "session.py": {"_coordinators", "_invocations", "_invocation", "coordinators", "invocations", "settlement"},
    }

    def test_only_the_owner_names_saved_fields_and_private_state(self):
        paths = [*(SOURCE / "neumann_factory").glob("*.py"), SOURCE / "neumann-factory",
                 SOURCE / "tools/land.py", SOURCE / "tracing/langsmith.py", SOURCE / "evaluation/runtime_evidence.py"]
        for path in paths:
            tree = ast.parse(path.read_text())
            # The native evaluation route reads results recorded before Factory dispatch existed.
            nodes = [node for item in tree.body if getattr(item, "name", "") != "report_handoff"
                     for node in ast.walk(item)]
            named = {node.value for node in nodes if isinstance(node, ast.Constant) and isinstance(node.value, str)}
            named |= {node.attr for node in nodes if isinstance(node, ast.Attribute) and node.attr.startswith("_")}
            if path.name == "runtime_evidence.py":
                named.discard("settlement")  # A column of the evaluator's own results.
            for owner, fields in self.owners.items():
                if path.name != owner:
                    with self.subTest(path=path.name, owner=owner):
                        self.assertFalse(named & fields)
