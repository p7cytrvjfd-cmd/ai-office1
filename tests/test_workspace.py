import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, Reply
from ai_office.jobs import JobQueue
from ai_office.worker import execute_one
from ai_office.workspace import changeset, execute_workspace, export, record_check, snapshot


class WorkspaceTests(unittest.TestCase):
    def test_approved_changes_and_versioned_export(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "sample.py"
            source.write_bytes(b"x = 1\n")
            company = CompanyOS()
            self.addCleanup(company.close)
            task = company.create_task("owner", "Change a sample constant", "engineer")
            queue = JobQueue(company)
            queue.enqueue(task, snapshot=snapshot(root, ["sample.py"]))
            provider = Mock()
            provider.complete.return_value = Reply("fixture", json.dumps({"summary": "Set sample value to two",
                "edits": [{"path": "sample.py", "before": "x = 1", "after": "x = 2"}]}), 10, 20)
            gateway = Gateway(provider)
            self.assertIsNone(execute_one(queue, gateway, "engineer", "fixture"))
            provider.complete.assert_not_called()
            result = execute_workspace(queue, gateway, "engineer", "fixture")
            self.assertEqual(company.task(task)["state"], "review")
            version = result["submission"]
            dest = export(company, task, version, root)
            self.assertEqual((dest / "sample.py").read_bytes(), b"x = 2\n")
            self.assertEqual(source.read_bytes(), b"x = 1\n")
            self.assertIn("Python syntax parsed", (dest / ".office-manifest.json").read_text())
            record_check(company, task, version, "fixture check", "passed", "Observed fixture")
            self.assertEqual(company.task(task)["state"], "review")
            with self.assertRaises(ValueError):
                record_check(company, task, "another version", "check", "passed", "fixture")

    def test_invalid_edits_are_rejected(self):
        sources = {"a.py": "x = 1\nx = 1\n"}
        for path, before, after in (("../a.py", "x = 1", "x = 2"),
                                    ("a.py", "x = 1", "x = 2"),
                                    ("a.py", "x = 3", "x = 2")):
            with self.subTest(path=path, before=before), self.assertRaises(ValueError):
                changeset(sources, json.dumps({"summary": "test", "edits": [
                    {"path": path, "before": before, "after": after}]}))
        with self.assertRaises(SyntaxError):
            changeset({"a.py": "x = 1"}, json.dumps({"summary": "test", "edits": [
                {"path": "a.py", "before": "x = 1", "after": "x = ("}]}))
